"""Tile Data Capability - Executes tile queries to get current values from Foundation."""

import logging
from typing import Any, Dict, List, Optional

from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.sql_tiles import Tile
from src.models.sql_metrics_tile import MetricTile
from src.models.sql_users import AuthenticatedUser
from src.services.service_tile_stream import TileStreamService
from src.sources.nats import NATSService
from src.ttyd.capabilities.base import (
    Capability,
    CapabilityResult,
    IntentType,
)
from src.ttyd.context.models import TTYDContext
from src.config import config

logger = logging.getLogger(__name__)


class TileDataCapability(Capability):
    """
    Handles TILE_DATA intent by executing tile metric queries.

    This capability:
    1. Loads the tile from the context
    2. Executes tile metric queries via Foundation/NATS (fresh data, no cache)
    3. Formats the results as a natural language answer

    Intent handled:
    - TILE_DATA: "What's the current value?", "What number is showing?"
    """

    ANSWER_PROMPT = """You are a helpful data analyst explaining business metrics to a user.

The user asked about a tile showing these metrics:

{metric_values}

Your task:
1. **Explain what the data is telling us** - interpret the numbers in business context
2. **Highlight key insights** - what's important or noteworthy about these values?
3. **Compare related metrics** - if there are averages/trends, explain how the current value compares
4. **Use natural, conversational language** - avoid robotic listing
5. **Be concise but meaningful** - 2-3 sentences maximum

Examples of good responses:
- "The passenger weight is currently 819kg, which is significantly higher than recent averages (7-day: 222kg, 30-day: 239kg). This suggests an unusually high load today."
- "Revenue is tracking at $1.2M, running 15% above our monthly average - a strong performance so far."

Bad response: "metric1: 100, metric2: 200, metric3: 300"
"""

    def __init__(
        self,
        session: AsyncSession,
        nats_service: NATSService,
        openai_client: AsyncOpenAI,
    ):
        self.session = session
        self.nats_service = nats_service
        self.openai = openai_client

    @property
    def name(self) -> str:
        return "tile_data"

    @property
    def supported_intents(self) -> List[IntentType]:
        return [IntentType.TILE_DATA]

    async def can_handle(
        self,
        context: TTYDContext,
        intent: IntentType,
        question: str,
    ) -> bool:
        """Can handle TILE_DATA if we have tile context."""
        if intent != IntentType.TILE_DATA:
            return False

        # Need tile context to fetch data
        if not context.tile or not context.tile.tile_id:
            logger.warning("TILE_DATA intent but no tile context available")
            return False

        return True

    async def execute(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """
        Execute tile queries and return current values.

        1. Load tile with metrics from database
        2. Execute metric queries via tile stream service
        3. Format results as natural language answer
        """
        logger.info(f"TileDataCapability executing for tile_id={context.tile.tile_id}")

        try:
            # Load tile with metrics
            tile = await self._load_tile(context.tile.tile_id)
            if not tile:
                return CapabilityResult(
                    success=False,
                    intent=intent,
                    error=f"Tile {context.tile.tile_id} not found",
                )

            # Get user from context
            if not context.user:
                return CapabilityResult(
                    success=False,
                    intent=intent,
                    error="Authenticated user not available in context",
                )

            # Execute metric queries
            metric_values = await self._get_tile_values(tile, context.user)

            # Format answer
            answer = await self._format_answer(question, tile, metric_values)

            return CapabilityResult(
                success=True,
                intent=intent,
                answer=answer,
                data={"metric_values": metric_values},
                metadata={
                    "tile_id": tile.id,
                    "tile_name": tile.name,
                    "metrics_count": len(metric_values),
                },
            )

        except Exception as e:
            logger.error(f"Error in TileDataCapability: {e}", exc_info=True)
            return CapabilityResult(
                success=False,
                intent=intent,
                error=str(e),
            )

    async def _load_tile(self, tile_id: int) -> Optional[Tile]:
        """Load tile with its metrics from database."""
        stmt = (
            select(Tile)
            .where(Tile.id == tile_id)
            .options(
                selectinload(Tile.metrics).selectinload(MetricTile.metric)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _get_tile_values(
        self, tile: Tile, user: AuthenticatedUser
    ) -> List[Dict[str, Any]]:
        """
        Get current values for all tile metrics.

        Uses the tile stream service to execute queries but collects
        all results instead of streaming them.
        """
        tile_stream_service = TileStreamService(self.nats_service)
        metric_values = []

        try:
            # Collect all metric results from the stream
            async for event_str in tile_stream_service.stream_tile_data(tile, user):
                # Parse SSE event
                if not event_str.startswith("data:"):
                    continue

                event_data = event_str.replace("data: ", "").strip()
                if not event_data:
                    continue

                try:
                    import json
                    event = json.loads(event_data)

                    # Collect metric_result events
                    if event.get("type") == "metric_result":
                        metric_values.append({
                            "metric_id": event.get("metric_id"),
                            "metric_name": event.get("metric_name"),
                            "metric_type": event.get("metric_type"),
                            "value": event.get("value"),
                            "status": event.get("status"),
                            "data_status": event.get("data_status"),
                            "last_date": event.get("last_date"),
                            "error": event.get("error"),
                        })
                except json.JSONDecodeError:
                    continue

        except Exception as e:
            logger.error(f"Error getting tile values: {e}", exc_info=True)
            # Return partial results if any
            if not metric_values:
                raise

        return metric_values

    async def _format_answer(
        self,
        question: str,
        tile: Tile,
        metric_values: List[Dict[str, Any]],
    ) -> str:
        """Format metric values as natural language answer."""

        # Build metric values summary
        value_lines = []
        for mv in metric_values:
            name = mv.get("metric_name", "Unknown")
            value = mv.get("value")
            status = mv.get("data_status", "unknown")
            metric_type = mv.get("metric_type", "")

            if status == "healthy" and value is not None:
                # Format value nicely
                if isinstance(value, float):
                    if abs(value) >= 1_000_000:
                        formatted = f"{value/1_000_000:.2f}M"
                    elif abs(value) >= 1_000:
                        formatted = f"{value/1_000:.2f}K"
                    else:
                        formatted = f"{value:.2f}"
                else:
                    formatted = str(value)
                value_lines.append(f"- **{name}** ({metric_type}): {formatted}")
            elif status == "masked":
                value_lines.append(f"- **{name}**: Data is masked/hidden")
            elif status == "empty":
                value_lines.append(f"- **{name}**: No data available")
            elif status == "outdated":
                value_lines.append(f"- **{name}**: {value} (outdated)")
            elif status == "error":
                value_lines.append(f"- **{name}**: Error retrieving data")
            elif status == "no_permission":
                value_lines.append(f"- **{name}**: No permission to access")
            else:
                value_lines.append(f"- **{name}**: {value if value is not None else 'N/A'}")

        if not value_lines:
            return f"The tile **{tile.name}** doesn't have any metric values available right now."

        metric_summary = f"**Tile: {tile.name}**\n\n" + "\n".join(value_lines)

        # Use LLM to generate a natural answer
        model_name = config.azure_openai_deployment_name or config.openai_model
        prompt = self.ANSWER_PROMPT.format(metric_values=metric_summary)

        try:
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "user", "content": f"{prompt}\n\nUser question: {question}"},
                ],
                temperature=0.3,  # Slightly higher for more natural language
                max_tokens=200,   # Shorter, more concise insights
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.warning(f"LLM failed to format answer: {e}, returning raw summary")
            return metric_summary
