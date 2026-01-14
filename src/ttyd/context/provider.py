"""TTYD Context Provider - Enriches context with dashboard/tile data."""

import logging
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.sql_dashboards import Dashboard
from src.models.sql_dashboards_tiles import DashboardTile
from src.models.sql_tiles import Tile
from src.models.sql_metrics_tile import MetricTile
from src.ttyd.context.models import (
    ConversationContext,
    DashboardContext,
    MetricInfo,
    ProductContext,
    TileContext,
    TTYDContext,
    TTYDScope,
)
from src.ttyd.database.repository import TTYDRepository

logger = logging.getLogger(__name__)


class ContextProvider:
    """
    Provides and enriches TTYD context from the database.

    The ContextProvider is responsible for:
    1. Looking up tile/dashboard data from IDs
    2. Extracting product IDs for schema boosting
    3. Loading conversation history
    4. Building the complete TTYDContext for downstream use
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = TTYDRepository(session)

    async def build_context(
        self,
        user_id: int,
        organization: str,
        dashboard_id: Optional[int] = None,
        tile_id: Optional[int] = None,
        thread_id: Optional[int] = None,
        scope: Optional[TTYDScope] = None,
        request_id: Optional[str] = None,
    ) -> TTYDContext:
        """
        Build a complete TTYDContext from request parameters.

        Args:
            user_id: The user making the request
            organization: The organization context
            dashboard_id: Optional dashboard ID for context
            tile_id: Optional tile ID for context
            thread_id: Optional conversation thread ID
            scope: Optional scope override
            request_id: Optional request tracking ID

        Returns:
            Enriched TTYDContext with all relevant data
        """
        # Start with base context
        context = TTYDContext(
            user_id=user_id,
            organization=organization,
            request_id=request_id,
        )

        # Enrich with tile context if provided
        if tile_id:
            tile_context = await self._get_tile_context(tile_id)
            if tile_context:
                context.tile = tile_context
                context.scope = scope or TTYDScope.TILE

                # Add tile's product as highly relevant
                context.relevant_products.append(
                    ProductContext(
                        product_id=tile_context.product_id,
                        product_name=tile_context.product_name,
                        relevance_score=1.0,
                        source="tile",
                    )
                )

        # Enrich with dashboard context if provided
        if dashboard_id:
            dashboard_context = await self._get_dashboard_context(dashboard_id)
            if dashboard_context:
                context.dashboard = dashboard_context

                # If no tile specified, use dashboard scope
                if not tile_id:
                    context.scope = scope or TTYDScope.DASHBOARD

                # Add dashboard products with lower relevance than tile
                for tile in dashboard_context.tiles:
                    # Skip if already added from tile context
                    existing_ids = [p.product_id for p in context.relevant_products]
                    if tile.product_id not in existing_ids:
                        context.relevant_products.append(
                            ProductContext(
                                product_id=tile.product_id,
                                product_name=tile.product_name,
                                relevance_score=0.8,  # Slightly lower than direct tile
                                source="dashboard",
                            )
                        )

        # Enrich with conversation context if thread provided
        if thread_id:
            conversation_context = await self._get_conversation_context(thread_id)
            context.conversation = conversation_context

        # Default scope if not set
        if context.scope is None:
            context.scope = scope or TTYDScope.ORGANIZATION

        return context

    async def _get_tile_context(self, tile_id: int) -> Optional[TileContext]:
        """Load tile context from database."""
        try:
            # Query tile with metrics - eagerly load the nested metric relationship
            stmt = (
                select(Tile)
                .where(Tile.id == tile_id)
                .options(
                    selectinload(Tile.metrics).selectinload(MetricTile.metric)
                )
            )
            result = await self.session.execute(stmt)
            tile = result.scalar_one_or_none()

            if not tile:
                logger.warning(f"Tile {tile_id} not found")
                return None

            # Get metric names and detailed info from the tile
            metric_names = []
            metric_info_list = []
            logger.info(f"Loading tile {tile_id}: name={tile.name}, metrics_count={len(tile.metrics) if tile.metrics else 0}")
            if tile.metrics:
                for metric_tile in tile.metrics:
                    if metric_tile.metric:
                        metric = metric_tile.metric
                        metric_names.append(metric.name)

                        # Extract table/column info from metric parameters
                        metric_info = self._extract_metric_info(metric)
                        if metric_info:
                            metric_info_list.append(metric_info)
                            logger.info(f"  Metric '{metric.name}' -> table={metric_info.table_name}")
                        else:
                            logger.warning(f"  Metric '{metric.name}' has no table info (params={metric.parameters})")

            return TileContext(
                tile_id=tile.id,
                tile_name=tile.name,
                product_id=tile.product_id,
                product_name=tile.product_name,
                metrics=metric_names,
                metric_info=metric_info_list,
                tags=tile.tags or [],
            )
        except Exception as e:
            logger.error(f"Error loading tile context for {tile_id}: {e}")
            return None

    def _extract_metric_info(self, metric) -> Optional[MetricInfo]:
        """
        Extract table/column info from metric parameters.

        The metric.parameters field contains the data source configuration:
        {
            "table_name": "manpower_statistics_fs70nx",
            "value_column": "total_headcount",
            "date_column": "date",
            "catalog": "iceberg",
            "db_schema": "foundation"  # Note: uses db_schema, not schema
        }
        """
        if not metric or not metric.parameters:
            return None

        params = metric.parameters
        table_name = params.get("table_name")

        if not table_name:
            return None

        # Build fully qualified table name if catalog/schema available
        # Note: parameters use "db_schema" not "schema"
        catalog = params.get("catalog")
        schema = params.get("db_schema") or params.get("schema")
        if catalog and schema:
            full_table_name = f"{catalog}.{schema}.{table_name}"
        else:
            full_table_name = table_name

        logger.debug(
            f"Extracted metric info: {metric.name} -> table={full_table_name}, "
            f"value_col={params.get('value_column')}, date_col={params.get('date_column')}"
        )

        return MetricInfo(
            metric_name=metric.name,
            table_name=full_table_name,
            value_column=params.get("value_column"),
            date_column=params.get("date_column"),
        )

    async def _get_dashboard_context(
        self, dashboard_id: int
    ) -> Optional[DashboardContext]:
        """Load dashboard context with all tiles and their metrics."""
        try:
            # Query dashboard with tiles AND their metrics (for table lookup)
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
            dashboard = result.scalar_one_or_none()

            if not dashboard:
                logger.warning(f"Dashboard {dashboard_id} not found")
                return None

            # Build tile contexts with metric info
            tiles = []
            for dashboard_tile in dashboard.tiles:
                tile = dashboard_tile.tile
                if tile:
                    # Extract metric info for this tile
                    metric_names = []
                    metric_info_list = []
                    if tile.metrics:
                        for metric_tile in tile.metrics:
                            if metric_tile.metric:
                                metric = metric_tile.metric
                                metric_names.append(metric.name)
                                metric_info = self._extract_metric_info(metric)
                                if metric_info:
                                    metric_info_list.append(metric_info)

                    tiles.append(
                        TileContext(
                            tile_id=tile.id,
                            tile_name=tile.name,
                            product_id=tile.product_id,
                            product_name=tile.product_name,
                            metrics=metric_names,
                            metric_info=metric_info_list,
                            tags=tile.tags or [],
                        )
                    )

            logger.info(
                f"Loaded dashboard {dashboard_id} with {len(tiles)} tiles, "
                f"total tables: {sum(len(t.table_names) for t in tiles)}"
            )

            return DashboardContext(
                dashboard_id=dashboard.id,
                dashboard_name=dashboard.name,
                tiles=tiles,
            )
        except Exception as e:
            logger.error(f"Error loading dashboard context for {dashboard_id}: {e}")
            return None

    async def _get_conversation_context(
        self, thread_id: int
    ) -> ConversationContext:
        """Load conversation history from thread."""
        try:
            # Get recent messages from thread
            messages = await self.repository.get_thread_messages(
                thread_id, limit=10
            )
            logger.info(f"Loaded {len(messages)} messages for thread {thread_id}")

            # Extract last successful SQL and tables
            last_sql = None
            last_tables = []

            for msg in reversed(messages):
                logger.debug(f"  Message: role={msg.role}, has_sql={bool(msg.sql)}, tables={msg.retrieved_tables}")
                if msg.sql and not last_sql:
                    last_sql = msg.sql
                if msg.retrieved_tables and not last_tables:
                    last_tables = msg.retrieved_tables or []
                if last_sql and last_tables:
                    break

            logger.info(f"Conversation context: last_sql={bool(last_sql)}, last_tables={last_tables}")

            # Format messages for conversation history
            # Include result_summary for follow-up context (e.g., "what are the reasons behind?")
            formatted_messages = []
            for msg in messages:
                msg_data = {
                    "role": msg.role,
                    "question": msg.question,
                    "sql": msg.sql,
                }
                # Include result_summary if available for rich follow-up context
                if msg.result_summary:
                    msg_data["result_summary"] = msg.result_summary
                elif msg.answer_content:
                    # Fallback to answer_content if no result_summary
                    msg_data["result_summary"] = msg.answer_content
                formatted_messages.append(msg_data)

            return ConversationContext(
                thread_id=thread_id,
                messages=formatted_messages,
                last_sql=last_sql,
                last_tables=last_tables,
            )
        except Exception as e:
            logger.error(f"Error loading conversation context for {thread_id}: {e}")
            return ConversationContext(thread_id=thread_id)

    async def get_products_for_scope(
        self,
        context: TTYDContext,
    ) -> List[str]:
        """
        Get product IDs based on the context scope.

        This is used by SchemaRetriever to filter or boost products.

        Returns:
            List of product IDs relevant to the scope
        """
        if context.scope == TTYDScope.TILE and context.tile:
            return [context.tile.product_id]

        if context.scope == TTYDScope.DASHBOARD and context.dashboard:
            return context.dashboard.product_ids

        # ORGANIZATION or GLOBAL scope - return all relevant products
        # (empty list means no filtering, just boosting)
        return context.relevant_product_ids
