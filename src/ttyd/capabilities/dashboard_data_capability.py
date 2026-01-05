"""Dashboard Data Capability - Get data from all tiles in a dashboard"""
import json
import logging
from typing import Any, Dict, List

from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.sql_dashboards import Dashboard
from src.models.sql_dashboards_tiles import DashboardTile
from src.models.sql_metrics_tile import MetricTile
from src.models.sql_tiles import Tile
from src.models.sql_users import AuthenticatedUser
from src.services.service_dashboard_stream import DashboardStreamService
from src.sources.nats import NATSService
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

            # Extract Tile objects from DashboardTile relationships
            tiles = [dt.tile for dt in dashboard.tiles if dt.tile]

            # Get values for all tiles using consolidated queries
            all_tile_data = await self._get_all_tile_values(
                dashboard, tiles, context.user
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
        self, dashboard: Dashboard, tiles: List[Tile], user: AuthenticatedUser
    ) -> List[Dict[str, Any]]:
        """
        Get current values for all tiles using DashboardStreamService.

        Uses consolidated SQL queries for better performance (same as frontend).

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
        dashboard_stream = DashboardStreamService(self.nats_service)

        # Build tile_id -> tile info mapping
        tile_info: Dict[int, Dict[str, Any]] = {
            tile.id: {
                "tile_id": tile.id,
                "tile_name": tile.name,
                "product_name": tile.product_name,
                "metrics": [],
            }
            for tile in tiles
        }

        # Stream dashboard data and collect metric results
        async for event_data in dashboard_stream.stream_dashboard_data(
            dashboard=dashboard,
            tiles=tiles,
            user=user,
        ):
            if not event_data:
                continue

            try:
                # SSE format is "data: {...}\n\n" - extract JSON part
                json_str = event_data
                if json_str.startswith("data: "):
                    json_str = json_str[6:]
                json_str = json_str.strip()

                if not json_str:
                    continue

                event = json.loads(json_str)
                event_type = event.get("type")

                if event_type == "metric_result":
                    tile_id = event.get("tile_id")
                    if tile_id and tile_id in tile_info:
                        tile_info[tile_id]["metrics"].append({
                            "metric_id": event.get("metric_id"),
                            "metric_name": event.get("metric_name"),
                            "metric_type": event.get("metric_type"),
                            "value": event.get("value"),
                            "status": event.get("status"),
                            "data_status": event.get("data_status"),
                            "last_date": event.get("last_date"),
                            "error": event.get("error"),
                        })
                        logger.debug(
                            f"Tile {tile_id} metric: {event.get('metric_name')}="
                            f"{event.get('value')} (status={event.get('status')})"
                        )
                elif event_type == "stream_done":
                    logger.info(
                        f"Dashboard stream complete: {event.get('successful_metrics')}/"
                        f"{event.get('total_metrics')} metrics successful"
                    )

            except json.JSONDecodeError:
                continue

        # Convert to list and log summary
        result = list(tile_info.values())
        for tile_data in result:
            logger.info(
                f"Tile {tile_data['tile_id']} ({tile_data['tile_name']}): "
                f"collected {len(tile_data['metrics'])} metrics"
            )

        return result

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
