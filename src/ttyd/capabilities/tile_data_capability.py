"""Tile Data Capability - Executes tile queries to get current values from Foundation."""

import asyncio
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
from src.ttyd.domain import DomainRegistry
from src.ttyd.services.dashboard_tile_retriever import DashboardTileRetriever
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

    ANSWER_PROMPT_BASE = """You are a friendly domain expert talking to a business colleague.

{domain_context}

### TILE DATA ###
{tile_data}

### USER QUESTION ###
{question}

### HOW TO RESPOND ###
Write a natural, conversational response like you're talking to a colleague. Include ALL the metrics from the data above, but weave them into your explanation naturally.

Style guidelines:
- Be warm and helpful, not robotic
- Use plain language (e.g., "total headcount" becomes "total headcount" in natural speech, not "Total_Headcount")
- Mention the actual numbers - they matter!
- Include 7-day averages, 30-day averages, predictions, and month-to-date values when available
- Compare current values to averages or predictions if they show something interesting
- Keep it concise - 3-5 sentences is usually enough
- End with a brief insight or what to watch for

Example tone: "Right now we're seeing 145 equipment hours, which is slightly above the 7-day average of 138. The 30-day trend shows..."

Respond naturally:"""

    ANSWER_PROMPT_GENERIC = """You are a friendly data analyst talking to a business colleague.

### TILE DATA ###
{tile_data}

### USER QUESTION ###
{question}

### HOW TO RESPOND ###
Write a natural, conversational response like you're talking to a colleague. Include ALL the metrics from the data above, but weave them into your explanation naturally.

Style guidelines:
- Be warm and helpful, not robotic
- Use plain language (e.g., "total headcount" becomes "total headcount" in natural speech)
- Mention the actual numbers - they matter!
- Include 7-day averages, 30-day averages, predictions, and month-to-date values when available
- Compare current values to averages or predictions if they show something interesting
- Keep it concise - 3-5 sentences is usually enough
- End with a brief insight or observation

Example tone: "The current value is 2,450 units, tracking close to the 7-day average of 2,380. Month-to-date we're at..."

Respond naturally:"""

    # Suffixes to strip from metric names when grouping
    METRIC_SUFFIXES = [
        " 7D Avg", " 30D Avg", " 7 Day Avg", " 30 Day Avg",
        " This Month Sum", " Month Sum", " Prediction"
    ]

    def __init__(
        self,
        session: AsyncSession,
        nats_service: NATSService,
        openai_client: AsyncOpenAI,
        dashboard_tile_retriever: Optional[DashboardTileRetriever] = None,
    ):
        self.session = session
        self.nats_service = nats_service
        self.openai = openai_client
        self.dashboard_tile_retriever = dashboard_tile_retriever

    def _group_metrics(
        self, metric_values: List[Dict[str, Any]]
    ) -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Dict[str, Any]]]:
        """Group metrics by type (values, predictions, references)."""
        values = {}
        predictions = {}
        references = {}

        for mv in metric_values:
            name = mv.get("metric_name", "Unknown")
            value = mv.get("value")
            metric_type = mv.get("metric_type", "VALUE")
            status = mv.get("status", "error")

            if status != "success" or value is None:
                continue

            base_name, qualifier = self._extract_base_name(name)

            if metric_type == "VALUE":
                values[base_name] = value
            elif metric_type == "PREDICTION":
                predictions[base_name] = value
            elif metric_type == "REFERENCE":
                if base_name not in references:
                    references[base_name] = {}
                references[base_name][qualifier or "ref"] = value

        return values, predictions, references

    def _extract_base_name(self, name: str) -> tuple[str, Optional[str]]:
        """Extract base metric name and qualifier from full name."""
        for suffix in self.METRIC_SUFFIXES:
            if name.endswith(suffix):
                return name[:-len(suffix)].strip(), suffix.strip()
        return name, None

    def _format_metric_line(
        self,
        base_name: str,
        value: Any,
        predictions: Dict[str, Any],
        references: Dict[str, Dict[str, Any]],
    ) -> str:
        """Format a single metric line with predictions and references."""
        if isinstance(value, (int, float)):
            formatted_value = f"{value:,.2f}"
        else:
            formatted_value = str(value)

        line = f"- **{base_name}**: {formatted_value}"

        if base_name in predictions:
            pred_val = predictions[base_name]
            if isinstance(pred_val, (int, float)):
                line += f" (predicted: {pred_val:,.2f})"

        if base_name in references:
            refs = references[base_name]
            ref_parts = []
            for ref_name, ref_val in refs.items():
                if isinstance(ref_val, (int, float)):
                    ref_parts.append(f"{ref_name}: {ref_val:,.2f}")
            if ref_parts:
                line += f" [{', '.join(ref_parts)}]"

        return line

    def _format_all_metrics(
        self,
        values: Dict[str, Any],
        predictions: Dict[str, Any],
        references: Dict[str, Dict[str, Any]],
    ) -> str:
        """Format all metrics (values, predictions, and standalone references) as lines."""
        lines = []

        # Format VALUE metrics with their predictions and references
        for base_name, value in values.items():
            lines.append(self._format_metric_line(base_name, value, predictions, references))

        # Add predictions without corresponding values
        for base_name, pred_value in predictions.items():
            if base_name not in values:
                if isinstance(pred_value, (int, float)):
                    lines.append(f"- **{base_name} (Predicted)**: {pred_value:,.2f}")

        # Add reference metrics without corresponding values (7D Avg, 30D Avg, This Month, etc.)
        for base_name, ref_values in references.items():
            if base_name not in values:
                for ref_type, ref_value in ref_values.items():
                    if isinstance(ref_value, (int, float)):
                        lines.append(f"- **{base_name} ({ref_type})**: {ref_value:,.2f}")
                    else:
                        lines.append(f"- **{base_name} ({ref_type})**: {ref_value}")

        return "\n".join(lines)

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
        """Can handle TILE_DATA if we have tile context OR can search for related tiles."""
        if intent != IntentType.TILE_DATA:
            return False

        # Can handle if we have explicit tile context
        if context.tile and context.tile.tile_id:
            return True

        # Can also handle if we have a retriever to search for related tiles
        if self.dashboard_tile_retriever:
            return True

        logger.warning("TILE_DATA intent but no tile context and no retriever available")
        return False

    async def execute(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """
        Execute tile queries and return current values.

        If tile context is available:
        1. Load tile with metrics from database
        2. Execute metric queries via tile stream service
        3. Format results as natural language answer

        If no tile context (search mode):
        1. Search for related tiles using the question and conversation context
        2. Load and query each found tile
        3. Format combined results
        """
        # Get user from context first (needed for both paths)
        if not context.user:
            return CapabilityResult(
                success=False,
                intent=intent,
                error="Authenticated user not available in context",
            )

        try:
            # Path 1: Explicit tile context
            if context.tile and context.tile.tile_id:
                logger.info(f"TileDataCapability executing for tile_id={context.tile.tile_id}")
                return await self._execute_for_tile(context, question, intent, context.tile.tile_id)

            # Path 2: Search for related tiles
            logger.info(f"TileDataCapability searching for related tiles: {question[:50]}...")
            return await self._execute_search_mode(context, question, intent)

        except Exception as e:
            logger.error(f"Error in TileDataCapability: {e}", exc_info=True)
            return CapabilityResult(
                success=False,
                intent=intent,
                error=str(e),
            )

    async def _execute_for_tile(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
        tile_id: int,
    ) -> CapabilityResult:
        """Execute for a specific tile by ID."""
        tile = await self._load_tile(tile_id)
        if not tile:
            return CapabilityResult(
                success=False,
                intent=intent,
                error=f"Tile {tile_id} not found",
            )

        metric_values = await self._get_tile_values(tile, context.user)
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

    async def _execute_search_mode(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """Search for related tiles and get their data."""
        if not self.dashboard_tile_retriever:
            return CapabilityResult(
                success=False,
                intent=intent,
                error="Cannot search for tiles without retriever",
            )

        # Build search query from question and conversation context
        search_query = self._build_search_query(question, context)
        logger.info(f"Searching for tiles with query: {search_query[:100]}...")

        # Search for related tiles
        search_result = await self.dashboard_tile_retriever.search(
            query=search_query,
            organization=context.organization,
            search_type="TILE",
            limit=5,
            score_threshold=0.3,
        )

        if not search_result.tiles:
            return CapabilityResult(
                success=False,
                intent=intent,
                error="No related tiles found for your question. Try being more specific about what metrics or data you're looking for.",
            )

        # Load and query each found tile
        all_tile_results = []
        for tile_match in search_result.tiles:
            tile = await self._load_tile(tile_match.tile_id)
            if not tile:
                continue

            metric_values = await self._get_tile_values(tile, context.user)
            all_tile_results.append({
                "tile": tile,
                "tile_match": tile_match,
                "metric_values": metric_values,
            })

        if not all_tile_results:
            return CapabilityResult(
                success=False,
                intent=intent,
                error="Found related tiles but could not load their data.",
            )

        # Format combined answer
        answer = await self._format_multi_tile_answer(question, all_tile_results)

        return CapabilityResult(
            success=True,
            intent=intent,
            answer=answer,
            data={
                "tiles": [
                    {
                        "tile_id": r["tile"].id,
                        "tile_name": r["tile"].name,
                        "dashboard_name": r["tile_match"].dashboard_name,
                        "score": r["tile_match"].score,
                        "metric_values": r["metric_values"],
                    }
                    for r in all_tile_results
                ]
            },
            metadata={
                "mode": "search",
                "tiles_found": len(all_tile_results),
                "search_query": search_query,
            },
        )

    def _build_search_query(self, question: str, context: TTYDContext) -> str:
        """Build search query from question and conversation context."""
        parts = [question]

        # Add context from conversation history (last query topic)
        if context.conversation.last_tables:
            # Extract meaningful terms from table names
            table_terms = []
            for table in context.conversation.last_tables[:3]:
                # Extract table name without catalog.schema prefix
                table_name = table.split(".")[-1] if "." in table else table
                # Convert snake_case to space-separated terms
                terms = table_name.replace("_", " ")
                table_terms.append(terms)
            if table_terms:
                parts.append(f"related to {', '.join(table_terms)}")

        # Add any result summary context
        if context.conversation.messages:
            for msg in reversed(context.conversation.messages[-3:]):
                if msg.get("role") == "assistant" and msg.get("result_summary"):
                    parts.append(f"context: {msg['result_summary'][:200]}")
                    break

        return " ".join(parts)

    async def _format_multi_tile_answer(
        self,
        question: str,
        tile_results: List[Dict[str, Any]],
    ) -> str:
        """Format answer for multiple related tiles."""
        tiles_summary = f"Found {len(tile_results)} related tiles:\n\n"

        for result in tile_results:
            tile = result["tile"]
            tile_match = result["tile_match"]
            metric_values = result["metric_values"]

            tiles_summary += f"### {tile.name}\n"
            tiles_summary += f"Dashboard: {tile_match.dashboard_name}\n"
            if tile.product_name:
                tiles_summary += f"Data Product: {tile.product_name}\n"

            values, predictions, references = self._group_metrics(metric_values)

            metrics_text = self._format_all_metrics(values, predictions, references)
            if metrics_text:
                tiles_summary += metrics_text + "\n"
            else:
                tiles_summary += "- No metric values available\n"

            tiles_summary += "\n"

        # Use LLM to generate insightful answer
        prompt = f"""You are a friendly analyst talking to a colleague about their data.

### RELATED TILES DATA ###
{tiles_summary}

### USER QUESTION ###
{question}

### HOW TO RESPOND ###
Write a natural, conversational response. The user searched for tiles related to their question - help them understand what you found.

Guidelines:
- Mention the key numbers from each tile naturally
- If you found multiple tiles, briefly explain how they connect
- Point out which tile seems most relevant to their question
- Keep it concise and friendly - 3-5 sentences is ideal
- Include averages and predictions when they add context

Respond naturally:"""

        model_name = config.azure_openai_deployment_name or config.openai_model

        try:
            logger.info(f"Generating multi-tile answer with model {model_name}, prompt length: {len(prompt)} chars")
            response = await asyncio.wait_for(
                self.openai.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3,
                    max_tokens=500,
                ),
                timeout=30.0,
            )
            logger.info("LLM response received successfully")
            return response.choices[0].message.content.strip()
        except asyncio.TimeoutError:
            logger.warning("LLM call timed out after 30s, returning raw summary")
            return tiles_summary
        except Exception as e:
            logger.warning(f"LLM failed to format answer: {e}, returning raw summary")
            return tiles_summary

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
        """Format metric values as natural language answer with domain context."""
        values, predictions, references = self._group_metrics(metric_values)

        # Build tile data summary
        tile_summary = f"**Tile: {tile.name}**\n"
        if tile.product_name:
            tile_summary += f"Data Product: {tile.product_name}\n"
        tile_summary += "\n"

        metrics_text = self._format_all_metrics(values, predictions, references)
        if metrics_text:
            tile_summary += metrics_text + "\n"

        if not metrics_text:
            return f"The tile **{tile.name}** doesn't have any metric values available right now."

        # Detect domain from tile name or product name for domain-specific analysis
        domain = DomainRegistry.detect_from_tile(tile.name)
        if not domain and tile.product_name:
            domain = DomainRegistry.detect_from_tile(tile.product_name)

        # Build prompt with or without domain context
        model_name = config.azure_openai_deployment_name or config.openai_model

        if domain:
            logger.info(f"Using domain context: {domain.name} for tile '{tile.name}'")
            domain_context = DomainRegistry.get_prompt_context(domain)
            prompt = self.ANSWER_PROMPT_BASE.format(
                domain_context=domain_context,
                tile_data=tile_summary,
                question=question
            )
        else:
            logger.info(f"No domain detected for tile '{tile.name}', using generic prompt")
            prompt = self.ANSWER_PROMPT_GENERIC.format(
                tile_data=tile_summary,
                question=question
            )

        try:
            logger.info(f"Generating tile answer with model {model_name}, prompt length: {len(prompt)} chars")
            response = await asyncio.wait_for(
                self.openai.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.3,
                    max_tokens=400,
                ),
                timeout=30.0,
            )
            logger.info("LLM response received successfully")
            return response.choices[0].message.content.strip()
        except asyncio.TimeoutError:
            logger.warning("LLM call timed out after 30s, returning raw summary")
            return tile_summary
        except Exception as e:
            logger.warning(f"LLM failed to format answer: {e}, returning raw summary")
            return tile_summary
