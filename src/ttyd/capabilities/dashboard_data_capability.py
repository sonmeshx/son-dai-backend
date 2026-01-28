"""Dashboard Data Capability - Get data from all tiles in a dashboard"""
import asyncio
import json
import logging
from typing import Any, Dict, List, Optional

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
from src.ttyd.domain import DomainRegistry, DomainContext
from src.ttyd.services.dashboard_tile_retriever import DashboardTileRetriever, DashboardMatch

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

    ANSWER_PROMPT_BASE = """You are a domain expert analyst providing dashboard insights.

{domain_context}

### DASHBOARD DATA ###
{dashboard_data}

### USER QUESTION ###
{question}

### INSTRUCTIONS ###
Analyze the data using your domain expertise. The data includes:
- Current VALUES with optional comparisons to predictions and historical averages (7D Avg, 30D Avg)
- Use domain knowledge to interpret what metrics mean for operations

Structure your response as:

1. **Summary** (1 sentence): Overall operational status

2. **By Area** (group related metrics):
   - Apply domain-specific thresholds and rules
   - Flag metrics breaching warning/critical levels
   - Explain business impact of anomalies

3. **Actions Required** (2-3 bullets): Prioritized by business impact

Use industry terminology appropriately. Be specific about what needs attention and why.

Provide your analysis:"""

    ANSWER_PROMPT_GENERIC = """You are a data analyst providing dashboard insights.

### DASHBOARD DATA ###
{dashboard_data}

### USER QUESTION ###
{question}

### INSTRUCTIONS ###
Analyze the data and provide insights. The data includes:
- Current VALUES with optional comparisons to predictions and historical averages (7D Avg, 30D Avg)
- Use these comparisons to identify trends and anomalies

Structure your response as:

1. **Summary** (1 sentence): Overall dashboard health/status

2. **By Category** (group related tiles):
   - Highlight significant deviations from predictions or averages
   - Flag concerning metrics (current >> prediction, or current << average)
   - Note positive trends

3. **Key Actions** (2-3 bullets): What needs attention or is going well

Provide your analysis:"""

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
        """Can handle DASHBOARD_DATA if we have dashboard context OR can search for related dashboards."""
        if intent != IntentType.DASHBOARD_DATA:
            return False

        # Can handle if we have explicit dashboard context
        if context.dashboard and context.dashboard.dashboard_id:
            return True

        # Can also handle if we have a retriever to search for related dashboards
        if self.dashboard_tile_retriever:
            return True

        logger.warning("DASHBOARD_DATA intent but no dashboard context and no retriever available")
        return False

    async def execute(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """
        Execute queries for all tiles in dashboard and return aggregated answer.

        If dashboard context is available:
        1. Load dashboard with all tiles from database
        2. Execute metric queries for all tiles in parallel
        3. Format results as natural language overview

        If no dashboard context (search mode):
        1. Search for related dashboards using the question and conversation context
        2. Load and query each found dashboard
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
            # Path 1: Explicit dashboard context
            if context.dashboard and context.dashboard.dashboard_id:
                logger.info(
                    f"DashboardDataCapability executing for dashboard_id={context.dashboard.dashboard_id}"
                )
                return await self._execute_for_dashboard(
                    context, question, intent, context.dashboard.dashboard_id
                )

            # Path 2: Search for related dashboards
            logger.info(f"DashboardDataCapability searching for related dashboards: {question[:50]}...")
            return await self._execute_search_mode(context, question, intent)

        except Exception as e:
            logger.error(f"Error in DashboardDataCapability: {e}", exc_info=True)
            return CapabilityResult(
                success=False,
                intent=intent,
                error=f"Failed to get dashboard data: {str(e)}",
            )

    async def _execute_for_dashboard(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
        dashboard_id: int,
    ) -> CapabilityResult:
        """Execute for a specific dashboard by ID."""
        dashboard = await self._load_dashboard(dashboard_id)
        if not dashboard:
            return CapabilityResult(
                success=False,
                intent=intent,
                error=f"Dashboard {dashboard_id} not found",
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
            metadata={
                "dashboard_id": dashboard.id,
                "dashboard_name": dashboard.name,
                "tiles_count": len(tiles),
            },
        )

    async def _execute_search_mode(
        self,
        context: TTYDContext,
        question: str,
        intent: IntentType,
    ) -> CapabilityResult:
        """Search for related dashboards and get their data."""
        if not self.dashboard_tile_retriever:
            return CapabilityResult(
                success=False,
                intent=intent,
                error="Cannot search for dashboards without retriever",
            )

        # Build search query from question and conversation context
        search_query = self._build_search_query(question, context)
        logger.info(f"Searching for dashboards with query: {search_query[:100]}...")

        # Search for related dashboards
        search_result = await self.dashboard_tile_retriever.search(
            query=search_query,
            organization=context.organization,
            search_type="DASHBOARD",
            limit=3,
            score_threshold=0.3,
        )

        if not search_result.dashboards:
            return CapabilityResult(
                success=False,
                intent=intent,
                error="No related dashboards found for your question. Try being more specific about what data or metrics you're looking for.",
            )

        # Load and query each found dashboard
        all_dashboard_results = []
        for dashboard_match in search_result.dashboards:
            dashboard = await self._load_dashboard(dashboard_match.dashboard_id)
            if not dashboard:
                continue

            tiles = [dt.tile for dt in dashboard.tiles if dt.tile]
            tile_data = await self._get_all_tile_values(dashboard, tiles, context.user)

            all_dashboard_results.append({
                "dashboard": dashboard,
                "dashboard_match": dashboard_match,
                "tile_data": tile_data,
            })

        if not all_dashboard_results:
            return CapabilityResult(
                success=False,
                intent=intent,
                error="Found related dashboards but could not load their data.",
            )

        # Format combined answer
        answer = await self._format_multi_dashboard_answer(question, all_dashboard_results)

        return CapabilityResult(
            success=True,
            intent=intent,
            answer=answer,
            data={
                "dashboards": [
                    {
                        "dashboard_id": r["dashboard"].id,
                        "dashboard_name": r["dashboard"].name,
                        "score": r["dashboard_match"].score,
                        "tiles": r["tile_data"],
                    }
                    for r in all_dashboard_results
                ]
            },
            metadata={
                "mode": "search",
                "dashboards_found": len(all_dashboard_results),
                "search_query": search_query,
            },
        )

    def _build_search_query(self, question: str, context: TTYDContext) -> str:
        """Build search query from question and conversation context."""
        parts = [question]

        # Add context from conversation history (last query topic)
        if context.conversation.last_tables:
            table_terms = []
            for table in context.conversation.last_tables[:3]:
                table_name = table.split(".")[-1] if "." in table else table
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

    async def _format_multi_dashboard_answer(
        self,
        question: str,
        dashboard_results: List[Dict[str, Any]],
    ) -> str:
        """Format answer for multiple related dashboards."""
        from src.config import config

        # Build summary of all dashboards
        dashboards_summary = f"Found {len(dashboard_results)} related dashboards:\n\n"

        for result in dashboard_results:
            dashboard = result["dashboard"]
            dashboard_match = result["dashboard_match"]
            tile_data = result["tile_data"]

            dashboards_summary += f"## {dashboard.name}\n"
            if dashboard_match.products:
                dashboards_summary += f"Products: {', '.join(dashboard_match.products[:5])}\n\n"

            for tile in tile_data:
                tile_name = tile.get("tile_name", "Unknown")
                metrics = tile.get("metrics", [])

                if not metrics:
                    continue

                # Group metrics by type
                values = {}
                for metric in metrics:
                    name = metric.get("metric_name", "Unknown")
                    value = metric.get("value")
                    metric_type = metric.get("metric_type", "VALUE")
                    status = metric.get("status", "error")

                    if status != "success" or value is None:
                        continue

                    if metric_type == "VALUE":
                        base_name = name
                        for suffix in [" 7D Avg", " 30D Avg", " 7 Day Avg", " 30 Day Avg",
                                       " This Month Sum", " Month Sum", " Prediction"]:
                            if name.endswith(suffix):
                                base_name = name[:-len(suffix)].strip()
                                break
                        values[base_name] = value

                if values:
                    dashboards_summary += f"### {tile_name}\n"
                    for name, value in values.items():
                        if isinstance(value, (int, float)):
                            dashboards_summary += f"- **{name}**: {value:,.2f}\n"
                        else:
                            dashboards_summary += f"- **{name}**: {value}\n"
                    dashboards_summary += "\n"

        # Use LLM to generate insightful answer
        prompt = f"""You are a data analyst helping users understand related dashboards and their data.

### RELATED DASHBOARDS DATA ###
{dashboards_summary}

### USER QUESTION ###
{question}

### INSTRUCTIONS ###
The user asked about related dashboards. Provide a helpful response that:

1. **Overview**: Briefly list the related dashboards found and what they cover
2. **Key Metrics**: Highlight the most important values across dashboards
3. **Insights**: Note any patterns or connections between the dashboards
4. **Recommendation**: Suggest which dashboard(s) might be most relevant

Be concise - aim for 5-7 sentences total. Focus on answering what the user asked.

Provide your analysis:"""

        model_name = config.azure_openai_deployment_name or config.openai_model

        try:
            logger.info(f"Generating multi-dashboard answer with model {model_name}, prompt length: {len(prompt)} chars")
            response = await asyncio.wait_for(
                self.openai.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3,
                    max_tokens=600,
                ),
                timeout=30.0,
            )
            logger.info("LLM response received successfully")
            return response.choices[0].message.content.strip()
        except asyncio.TimeoutError:
            logger.warning("LLM call timed out after 30s, returning raw summary")
            return dashboards_summary
        except Exception as e:
            logger.warning(f"LLM failed to format answer: {e}, returning raw summary")
            return dashboards_summary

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
        # Build dashboard data summary with structured metrics
        dashboard_summary = f"Dashboard: {dashboard.name}\n\n"

        for tile_data in all_tile_data:
            tile_name = tile_data.get("tile_name", "Unknown")
            metrics = tile_data.get("metrics", [])

            if tile_data.get("error"):
                dashboard_summary += f"### {tile_name}\n- Error loading data\n\n"
                continue

            if not metrics:
                dashboard_summary += f"### {tile_name}\n- No metrics available\n\n"
                continue

            # Group metrics by type for better context
            values = {}  # metric_base_name -> current value
            predictions = {}  # metric_base_name -> predicted value
            references = {}  # metric_base_name -> {7d_avg, 30d_avg, etc}

            for metric in metrics:
                name = metric.get("metric_name", "Unknown")
                value = metric.get("value")
                metric_type = metric.get("metric_type", "VALUE")
                status = metric.get("status", "error")

                if status != "success" or value is None:
                    continue

                # Extract base name and qualifier (e.g., "Revenue 7D Avg" -> "Revenue", "7D Avg")
                base_name = name
                qualifier = None

                # Common patterns for reference metrics
                for suffix in [" 7D Avg", " 30D Avg", " 7 Day Avg", " 30 Day Avg",
                               " This Month Sum", " Month Sum", " Prediction"]:
                    if name.endswith(suffix):
                        base_name = name[:-len(suffix)].strip()
                        qualifier = suffix.strip()
                        break

                if metric_type == "VALUE":
                    values[base_name] = value
                elif metric_type == "PREDICTION":
                    predictions[base_name] = value
                elif metric_type == "REFERENCE":
                    if base_name not in references:
                        references[base_name] = {}
                    references[base_name][qualifier or "ref"] = value

            # Build tile summary with comparisons
            dashboard_summary += f"### {tile_name}\n"

            for base_name, current_value in values.items():
                # Format the current value
                if isinstance(current_value, (int, float)):
                    formatted_value = f"{current_value:,.0f}"
                else:
                    formatted_value = str(current_value)

                line = f"- **{base_name}**: {formatted_value}"

                # Add prediction comparison if available
                if base_name in predictions:
                    pred_val = predictions[base_name]
                    if isinstance(pred_val, (int, float)) and isinstance(current_value, (int, float)):
                        line += f" (predicted: {pred_val:,.0f})"

                # Add reference comparisons if available
                if base_name in references:
                    refs = references[base_name]
                    ref_parts = []
                    for ref_name, ref_val in refs.items():
                        if isinstance(ref_val, (int, float)):
                            ref_parts.append(f"{ref_name}: {ref_val:,.0f}")
                    if ref_parts:
                        line += f" [{', '.join(ref_parts)}]"

                dashboard_summary += line + "\n"

            # Add any predictions without corresponding values
            for base_name, pred_value in predictions.items():
                if base_name not in values:
                    if isinstance(pred_value, (int, float)):
                        dashboard_summary += f"- **{base_name} (Predicted)**: {pred_value:,.0f}\n"

            dashboard_summary += "\n"

        # Detect domain from dashboard name for domain-specific analysis
        domain = DomainRegistry.detect_from_dashboard(dashboard.name)

        # Use LLM to generate insightful overview
        from src.config import config

        model_name = config.azure_openai_deployment_name or config.openai_model

        # Build prompt with or without domain context
        if domain:
            logger.info(f"Using domain context: {domain.name} for dashboard '{dashboard.name}'")
            domain_context = DomainRegistry.get_prompt_context(domain)
            prompt = self.ANSWER_PROMPT_BASE.format(
                domain_context=domain_context,
                dashboard_data=dashboard_summary,
                question=question
            )
        else:
            logger.info(f"No domain detected for dashboard '{dashboard.name}', using generic prompt")
            prompt = self.ANSWER_PROMPT_GENERIC.format(
                dashboard_data=dashboard_summary,
                question=question
            )

        try:
            logger.info(f"Generating answer with model {model_name}, prompt length: {len(prompt)} chars")
            response = await asyncio.wait_for(
                self.openai.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.3,
                    max_tokens=700,
                ),
                timeout=30.0,  # 30 second timeout for LLM call
            )
            logger.info("LLM response received successfully")
            return response.choices[0].message.content.strip()
        except asyncio.TimeoutError:
            logger.warning("LLM call timed out after 30s, returning raw summary")
            return dashboard_summary
        except Exception as e:
            logger.warning(f"LLM failed to format answer: {e}, returning raw summary")
            return dashboard_summary
