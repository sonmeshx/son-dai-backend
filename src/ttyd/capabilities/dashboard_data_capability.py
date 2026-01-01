"""Dashboard Data Capability - Get data from all tiles in a dashboard"""
import asyncio
import json
import logging
from typing import Any, Dict, List

from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.sql_dashboards import Dashboard
from src.models.sql_dashboards_tiles import DashboardTile
from src.models.sql_tiles import Tile
from src.models.sql_metrics_tile import MetricTile
from src.models.sql_users import AuthenticatedUser
from src.sources.nats import NATSService
from src.services.service_tile_stream import TileStreamService
from src.ttyd.capabilities.base import Capability, CapabilityResult, IntentType
from src.ttyd.context.models import TTYDContext

logger = logging.getLogger(__name__)


class DashboardDataCapability(Capability):
    """
    Get current values from all tiles in a dashboard and provide insights.

    This capability:
    1. Loads all tiles in the dashboard from context
    2. Executes all tile metric queries in parallel via Foundation/NATS
    3. Aggregates results and formats as a comprehensive answer

    Intent handled:
    - DASHBOARD_DATA: "Summarize this dashboard", "What are all the values?", "Show me the overview"
    """

    ANSWER_PROMPT = """You are a helpful data analyst providing a dashboard overview.

The user is viewing a dashboard with the following tiles and their current values:

{dashboard_data}

Your task:
1. **Provide an executive summary** - what's the overall picture across all metrics?
2. **Highlight key insights** - what stands out or needs attention?
3. **Identify patterns** - are there related metrics showing similar trends?
4. **Use clear, business language** - avoid technical jargon
5. **Be comprehensive but concise** - cover all key tiles in 3-5 sentences

User's question: {question}

Provide your analysis:"""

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
        return "dashboard_data"

    @property
    def supported_intents(self) -> List[IntentType]:
        """This capability handles DASHBOARD_DATA intent."""
        return [IntentType.DASHBOARD_DATA]

    async def can_handle(
        self,
        context: TTYDContext,
        intent: IntentType,
        question: str,
    ) -> bool:
        """Can handle DASHBOARD_DATA if we have dashboard context."""
        if intent != IntentType.DASHBOARD_DATA:
            return False

        # Need dashboard context
        if not context.dashboard or not context.dashboard.dashboard_id:
            logger.warning("DASHBOARD_DATA intent but no dashboard context available")
            return False

        return True

    async def execute(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """
        Execute queries for all tiles in dashboard and return aggregated answer.

        1. Load dashboard with all tiles from database
        2. Execute metric queries for all tiles in parallel
        3. Format results as natural language overview
        """
        logger.info(
            f"DashboardDataCapability executing for dashboard_id={context.dashboard.dashboard_id}"
        )

        try:
            # Load dashboard with all tiles
            dashboard = await self._load_dashboard(context.dashboard.dashboard_id)
            if not dashboard:
                return CapabilityResult(
                    success=False,
                    intent=intent,
                    error=f"Dashboard {context.dashboard.dashboard_id} not found",
                )

            # Get user from context
            if not context.user:
                return CapabilityResult(
                    success=False,
                    intent=intent,
                    error="Authenticated user not available in context",
                )

            # Get values for all tiles in parallel
            all_tile_data = await self._get_all_tile_values(
                dashboard.tiles, context.user
            )

            # Format comprehensive answer
            answer = await self._format_dashboard_answer(
                question, dashboard, all_tile_data
            )

            return CapabilityResult(
                success=True,
                intent=intent,
                answer=answer,
                data={"tiles": all_tile_data},
            )

        except Exception as e:
            logger.error(f"Error in DashboardDataCapability: {e}", exc_info=True)
            return CapabilityResult(
                success=False,
                intent=intent,
                error=f"Failed to get dashboard data: {str(e)}",
            )

    async def _load_dashboard(self, dashboard_id: int) -> Dashboard:
        """Load dashboard with all tiles and their metrics."""
        stmt = (
            select(Dashboard)
            .where(Dashboard.id == dashboard_id)
            .options(
                selectinload(Dashboard.tiles)
                .selectinload(DashboardTile.tile)
                .selectinload(Tile.metrics)
                .selectinload(MetricTile.metric)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _get_all_tile_values(
        self, dashboard_tiles: List[DashboardTile], user: AuthenticatedUser
    ) -> List[Dict[str, Any]]:
        """
        Get current values for all tiles in parallel.

        Returns list of tile data with structure:
        [
            {
                "tile_id": 1,
                "tile_name": "Revenue",
                "metrics": [{"name": "Total", "value": 1000, ...}, ...]
            },
            ...
        ]
        """
        # Extract actual Tile objects from DashboardTile relationships
        tiles = [dt.tile for dt in dashboard_tiles if dt.tile]

        # Execute all tile queries in parallel
        tasks = [self._get_single_tile_values(tile, user) for tile in tiles]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Filter out errors and return successful results
        tile_data = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.warning(f"Failed to get values for tile {tiles[i].id}: {result}")
                # Include tile with error status
                tile_data.append(
                    {
                        "tile_id": tiles[i].id,
                        "tile_name": tiles[i].name,
                        "metrics": [],
                        "error": str(result),
                    }
                )
            else:
                tile_data.append(result)

        return tile_data

    async def _get_single_tile_values(
        self, tile: Tile, user: AuthenticatedUser
    ) -> Dict[str, Any]:
        """Get values for a single tile."""
        tile_stream_service = TileStreamService(self.nats_service, self.session)

        metric_values = []

        try:
            # Stream tile data
            async for event_data in tile_stream_service.stream_tile_data(
                tile_id=tile.id,
                user=user,
                organization_id=tile.organization_id,
            ):
                if not event_data:
                    continue

                try:
                    event = json.loads(event_data)

                    # Collect metric_result events
                    if event.get("type") == "metric_result":
                        metric_values.append(
                            {
                                "metric_id": event.get("metric_id"),
                                "metric_name": event.get("metric_name"),
                                "metric_type": event.get("metric_type"),
                                "value": event.get("value"),
                                "status": event.get("status"),
                                "data_status": event.get("data_status"),
                                "last_date": event.get("last_date"),
                                "error": event.get("error"),
                            }
                        )
                except json.JSONDecodeError:
                    continue

        except Exception as e:
            logger.error(f"Error getting values for tile {tile.id}: {e}", exc_info=True)
            # Return partial results
            pass

        return {
            "tile_id": tile.id,
            "tile_name": tile.name,
            "product_name": tile.product_name,
            "metrics": metric_values,
        }

    async def _format_dashboard_answer(
        self, question: str, dashboard: Dashboard, all_tile_data: List[Dict[str, Any]]
    ) -> str:
        """Format all tile data into a comprehensive dashboard overview."""
        # Build dashboard data summary
        dashboard_summary = f"Dashboard: {dashboard.name}\n\n"

        for tile_data in all_tile_data:
            tile_name = tile_data.get("tile_name", "Unknown")
            metrics = tile_data.get("metrics", [])

            if tile_data.get("error"):
                dashboard_summary += f"- {tile_name}: Error loading data\n"
                continue

            if not metrics:
                dashboard_summary += f"- {tile_name}: No metrics available\n"
                continue

            # Format metrics for this tile
            metric_strings = []
            for metric in metrics:
                name = metric.get("metric_name", "Unknown")
                value = metric.get("value")
                status = metric.get("status", "error")

                if status == "success" and value is not None:
                    # Format value nicely
                    if isinstance(value, (int, float)):
                        metric_strings.append(f"{name}: {value:,.0f}")
                    else:
                        metric_strings.append(f"{name}: {value}")
                else:
                    error = metric.get("error", "No data")
                    metric_strings.append(f"{name}: {error}")

            dashboard_summary += f"- {tile_name}: {', '.join(metric_strings)}\n"

        # Use LLM to generate insightful overview
        from src.config import config

        model_name = config.azure_openai_deployment_name or config.openai_model

        prompt = self.ANSWER_PROMPT.format(
            dashboard_data=dashboard_summary, question=question
        )

        try:
            response = await self.openai.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=300,  # Allow more space for comprehensive overview
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.warning(f"LLM failed to format answer: {e}, returning raw summary")
            return dashboard_summary
