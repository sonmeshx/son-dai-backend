"""Dashboard Streaming Service

Streams data for ALL tiles in a dashboard via a single SSE connection.
Uses SQL query consolidation to minimize the number of queries.
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Dict, List, Optional

from src.models.sql_dashboards import Dashboard
from src.models.sql_metrics import Metric
from src.models.sql_tile_stream import (
    MetricResultEvent,
    StreamDoneEvent,
    StreamErrorEvent,
    TileInfoEvent,
)
from src.models.sql_tiles import Tile
from src.models.sql_users import AuthenticatedUser
from src.services.service_sql_manager import ConsolidatedQueryGroup, MetricQuerySpec, TableKey
from src.services.service_tile_stream import (
    MetricType,
    QueryError,
    TileDataStatus,
    TileStreamService,
    _is_permission_error,
)
from src.sources.nats import NATSService

logger = logging.getLogger(__name__)


@dataclass
class MetricTask:
    """Tracks a metric query task with its tile association"""
    task: asyncio.Task
    tile_id: int
    is_value_metric: bool = False
    is_consolidated: bool = False
    metric_name: str = ""
    metric_type: str = ""


@dataclass
class QueryLog:
    """Log entry for a query execution"""
    query_type: str  # "CONSOLIDATED" or "INDIVIDUAL"
    table_name: str
    sql: str
    metric_count: int
    exec_time_ms: float = 0
    split_time_ms: float = 0
    row_count: int = 0
    children: List[Dict] = field(default_factory=list)  # For consolidated: child metrics
    status: str = "pending"
    error: Optional[str] = None
    tile_id: Optional[int] = None  # For individual queries
    tile_name: Optional[str] = None  # For individual queries


class DashboardStreamService:
    """Service for streaming all dashboard tiles data via a single SSE connection"""

    def __init__(self, nats_service: NATSService):
        self.nats_service = nats_service
        self.tile_stream_service = TileStreamService(nats_service)

    async def stream_dashboard_data(
        self,
        dashboard: Dashboard,
        tiles: List[Tile],
        user: AuthenticatedUser,
        user_metric_preferences: Optional[Dict[int, Dict[int, int]]] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Stream data for ALL tiles in a dashboard via a single SSE connection.

        Uses SQL consolidation: metrics from the same table are queried once
        with SELECT *, then results are split per metric in Python.

        Args:
            dashboard: The dashboard to stream
            tiles: List of tiles to stream
            user: Authenticated user
            user_metric_preferences: Optional dict mapping tile_id -> (metric_id -> display_order).
                If provided, overrides MetricTile.order for ordering.
        """
        total_metrics = 0
        successful = 0
        failed = 0
        stream_start = time.perf_counter()

        try:
            # 1. Pre-connect NATS once for all queries
            await self.nats_service.nats_client.connect()

            # 2. Emit tile_info for ALL tiles first
            for tile in tiles:
                metrics_count = len([
                    mt for mt in tile.metrics
                    if mt.metric and mt.metric.type and mt.metric.type.upper() != MetricType.CHART.value
                ])
                total_metrics += metrics_count

                yield self._sse(TileInfoEvent(
                    tile_id=tile.id,
                    tile_name=tile.name,
                    description=tile.description,
                    product_name=tile.product_name,
                    product_id=tile.product_id,
                    product_metadata=None,
                    metrics_count=metrics_count,
                    organization_id=tile.organization_id,
                ))

            # 3. Build tile_id -> tile_name mapping
            tile_id_to_name: Dict[int, str] = {tile.id: tile.name for tile in tiles}

            # 4. Check cache and fetch effective_date for tiles that need it
            # Strategy: If cache hit, use cached date. If miss, fire lightweight LAST_DATE_ONLY query.
            tiles_needing_date: List[tuple[int, Metric]] = []  # (tile_id, value_metric) for cache miss
            tile_effective_dates: Dict[int, datetime] = {}  # tile_id -> effective_date

            for tile in tiles:
                cached_last_date = self.tile_stream_service._get_cached_last_date(tile.id)
                if cached_last_date:
                    tile_effective_dates[tile.id] = cached_last_date
                    logger.debug(f"[DASHBOARD {dashboard.id}] Cache HIT for tile {tile.id}: {cached_last_date}")
                else:
                    # Find VALUE metric for this tile to get its table info
                    value_metric = next(
                        (mt.metric for mt in tile.metrics
                         if mt.metric and mt.metric.type and mt.metric.type.upper() == MetricType.VALUE.value),
                        None
                    )
                    if value_metric:
                        tiles_needing_date.append((tile.id, value_metric))
                    else:
                        # No VALUE metric, use today as fallback
                        tile_effective_dates[tile.id] = datetime.now(timezone.utc)

            # 4b. Fetch effective_date for tiles with cache miss using lightweight query
            # Group by table to avoid redundant queries - tiles sharing the same table need only one query
            if tiles_needing_date:
                # Group tiles by table_name to deduplicate queries
                table_to_tiles: Dict[str, List[tuple[int, Metric]]] = {}
                for tile_id, value_metric in tiles_needing_date:
                    if value_metric.parameters:
                        table_name = value_metric.parameters.get("table_name", "")
                        catalog = value_metric.parameters.get("catalog", "iceberg")
                        schema = value_metric.parameters.get("schema", "foundation")
                        full_table_name = f"{catalog}.{schema}.{table_name}"
                    else:
                        full_table_name = "unknown"
                    if full_table_name not in table_to_tiles:
                        table_to_tiles[full_table_name] = []
                    table_to_tiles[full_table_name].append((tile_id, value_metric))

                logger.info(
                    f"[DASHBOARD {dashboard.id}] Cache MISS for {len(tiles_needing_date)} tiles. "
                    f"Fetching effective_date with {len(table_to_tiles)} unique table queries "
                    f"(saved {len(tiles_needing_date) - len(table_to_tiles)} redundant queries)."
                )

                date_query_start = time.perf_counter()
                date_tasks: Dict[asyncio.Task, str] = {}  # task -> table_name

                # Query once per unique table using the first metric as representative
                for full_table_name, tile_metrics in table_to_tiles.items():
                    _, representative_metric = tile_metrics[0]
                    task = asyncio.create_task(
                        self._query_last_date_only(representative_metric, user)
                    )
                    date_tasks[task] = full_table_name

                # Wait for all date queries with timeout (10 seconds - these are fast)
                date_query_timeout = 10  # seconds
                pending_date_tasks = set(date_tasks.keys())

                done, pending_date_tasks = await asyncio.wait(
                    pending_date_tasks,
                    timeout=date_query_timeout
                )

                for task in done:
                    try:
                        last_date = task.result()
                        full_table_name = date_tasks[task]
                        # Apply result to ALL tiles using this table
                        for tile_id, _ in table_to_tiles[full_table_name]:
                            if last_date:
                                tile_effective_dates[tile_id] = last_date
                                self.tile_stream_service._cache_last_date(tile_id, last_date)
                                logger.debug(
                                    f"[DASHBOARD {dashboard.id}] Got last_date for tile {tile_id}: {last_date}"
                                )
                            else:
                                tile_effective_dates[tile_id] = datetime.now(timezone.utc)
                    except Exception as e:
                        full_table_name = date_tasks[task]
                        logger.warning(
                            f"[DASHBOARD {dashboard.id}] Failed to get last_date for table {full_table_name}: {e}"
                        )
                        for tile_id, _ in table_to_tiles[full_table_name]:
                            tile_effective_dates[tile_id] = datetime.now(timezone.utc)

                # Handle tasks that didn't complete within timeout
                if pending_date_tasks:
                    logger.warning(
                        f"[DASHBOARD {dashboard.id}] {len(pending_date_tasks)} date queries timed out"
                    )
                    for task in pending_date_tasks:
                        task.cancel()
                        full_table_name = date_tasks[task]
                        for tile_id, _ in table_to_tiles[full_table_name]:
                            tile_effective_dates[tile_id] = datetime.now(timezone.utc)

                logger.info(
                    f"[DASHBOARD {dashboard.id}] Effective date fetch complete in "
                    f"{time.perf_counter() - date_query_start:.2f}s"
                )

            # 5. Collect ALL metrics (including VALUE) with correct effective_date
            # Now that we have effective_dates, VALUE metrics can be consolidated with others
            # Also build metric_id -> order mapping for all metrics
            # Use user preferences if provided, otherwise fall back to MetricTile.order
            all_metrics_with_tiles: List[tuple[Metric, int, datetime]] = []
            metric_to_order: Dict[int, int] = {}  # metric_id -> display order

            for tile in tiles:
                effective_date = tile_effective_dates.get(tile.id, datetime.now(timezone.utc))
                # Get user preferences for this tile (if any)
                tile_prefs = user_metric_preferences.get(tile.id, {}) if user_metric_preferences else {}

                for mt in tile.metrics:
                    if not mt.metric or not mt.metric.type:
                        continue
                    metric_type = mt.metric.type.upper()
                    # Skip CHART (not consolidatable)
                    if metric_type == MetricType.CHART.value:
                        continue
                    all_metrics_with_tiles.append((mt.metric, tile.id, effective_date))
                    # User preference takes priority over default MetricTile.order
                    if mt.metric.id in tile_prefs:
                        metric_to_order[mt.metric.id] = tile_prefs[mt.metric.id]
                    else:
                        metric_to_order[mt.metric.id] = mt.order

            # 6. Separate metrics by type for consolidation
            # VALUE, REFERENCE & PREDICTION metrics can be consolidated by table
            # PREDICTION metrics use prediction_table_name and query next day (handled in SQLManager)
            consolidatable_types = [
                MetricType.VALUE.value,
                MetricType.REFERENCE.value,
                MetricType.PREDICTION.value,
            ]

            consolidatable_metrics = [
                (m, tid, ed) for m, tid, ed in all_metrics_with_tiles
                if m.type and m.type.upper() in consolidatable_types
            ]

            # Build metric_id -> tile_id mapping for all consolidatable metrics
            # Also build metric_id -> effective_date mapping to preserve per-tile dates
            metric_to_tile_all: Dict[int, int] = {}
            metric_to_effective_date: Dict[int, datetime] = {}
            for m, tid, ed in consolidatable_metrics:
                metric_to_tile_all[m.id] = tid
                metric_to_effective_date[m.id] = ed

            # Group all metrics together by table
            # Pass metric_to_effective_date so each metric uses its tile's effective_date
            groups = self.tile_stream_service.sql_manager.group_metrics_by_table(
                [m for m, _, _ in consolidatable_metrics],
                datetime.now(timezone.utc),  # fallback only, per-metric dates used via mapping
                allowed_types=consolidatable_types,
                metric_effective_dates=metric_to_effective_date,
            )
            consolidatable_groups = self.tile_stream_service.sql_manager.get_consolidatable_groups(groups)
            non_consolidatable = self.tile_stream_service.sql_manager.get_non_consolidatable_metrics(
                [m for m, _, _ in consolidatable_metrics], groups
            )

            # Calculate stats
            consolidated_count = sum(len(g.metrics) for g in consolidatable_groups)
            individual_count = len(non_consolidatable)
            date_queries_count = len(tiles_needing_date)  # Lightweight date queries for cache miss
            cache_hit_count = len(tiles) - date_queries_count
            total_queries_without = len(consolidatable_metrics)  # Individual queries for all metrics
            total_queries_with = len(consolidatable_groups) + individual_count + date_queries_count
            queries_saved = total_queries_without - total_queries_with

            # Log summary header
            logger.info(
                f"\n{'='*80}\n"
                f"[DASHBOARD {dashboard.id}] Query Plan\n"
                f"{'='*80}\n"
                f"Total metrics: {total_metrics} | Tiles: {len(tiles)}\n"
                f"Queries: {total_queries_with} (saved {queries_saved} from {total_queries_without})\n"
                f"  - Consolidated groups: {len(consolidatable_groups)} ({consolidated_count} metrics incl. VALUE/PREDICTION)\n"
                f"  - Individual: {individual_count}\n"
                f"  - Date queries (cache miss): {date_queries_count}\n"
                f"  - Cache hits: {cache_hit_count}\n"
                f"{'─'*80}"
            )

            # 7. Create tasks and log query tree
            all_tasks: List[MetricTask] = []
            query_logs: List[QueryLog] = []

            # Consolidated REFERENCE + PREDICTION tasks
            for i, group in enumerate(consolidatable_groups):
                sql = self.tile_stream_service.sql_manager.generate_consolidated_query(group)

                # Build children info with tile_id and tile_name
                children = []
                for spec in group.metrics:
                    child_tile_id = metric_to_tile_all.get(spec.metric_id)
                    # Generate individual SQL for this child metric
                    child_sql = self._build_child_metric_sql(spec, group.table_key)
                    children.append({
                        "metric_id": spec.metric_id,
                        "name": spec.metric.name,
                        "column": spec.value_column,
                        "aggregation": spec.aggregation,
                        "date_range": f"{spec.date_range[0]} → {spec.date_range[1]}",
                        "tile_id": child_tile_id,
                        "tile_name": tile_id_to_name.get(child_tile_id) if child_tile_id else None,
                        "metric_type": spec.metric.type.upper() if spec.metric.type else "UNKNOWN",
                        "sql": child_sql,
                    })

                query_log = QueryLog(
                    query_type="CONSOLIDATED",
                    table_name=group.table_key.table_name,
                    sql=sql or "",
                    metric_count=len(group.metrics),
                    children=children,
                )
                query_logs.append(query_log)

                # Log tree structure
                logger.info(
                    f"├── [CONSOLIDATED] {group.table_key.table_name} ({len(group.metrics)} metrics)\n"
                    f"│   SQL: {sql}"
                )
                for j, child in enumerate(children):
                    prefix = "│   └──" if j == len(children) - 1 else "│   ├──"
                    logger.info(
                        f"{prefix} [{child['metric_type']}] {child['name']}: {child['aggregation']}({child['column']}) "
                        f"[{child['date_range']}]"
                    )

                task = asyncio.create_task(
                    self._query_consolidated_group(group, metric_to_tile_all, user, query_log)
                )
                all_tasks.append(MetricTask(
                    task=task,
                    tile_id=0,
                    is_consolidated=True,
                    metric_name=group.table_key.table_name,
                    metric_type="CONSOLIDATED",
                ))

            # Non-consolidated REFERENCE tasks
            for metric in non_consolidatable:
                tile_id = metric_to_tile_all.get(metric.id, 0)
                effective_date = next((ed for m, _, ed in consolidatable_metrics if m.id == metric.id), None)
                metric_type = metric.type.upper() if metric.type else "UNKNOWN"

                sql = self._build_individual_sql(metric)
                query_log = QueryLog(
                    query_type=metric_type,
                    table_name=metric.parameters.get("table_name", "unknown") if metric.parameters else "unknown",
                    sql=sql,
                    metric_count=1,
                    tile_id=tile_id,
                    tile_name=tile_id_to_name.get(tile_id),
                )
                query_logs.append(query_log)

                logger.info(
                    f"├── [{metric_type}] {metric.name}\n"
                    f"│   SQL: {sql}"
                )

                task = asyncio.create_task(
                    self._query_individual_metric(metric, user, effective_date, query_log)
                )
                all_tasks.append(MetricTask(
                    task=task,
                    tile_id=tile_id,
                    metric_name=metric.name,
                    metric_type=metric_type,
                    is_value_metric=metric_type == MetricType.VALUE.value,
                ))

            logger.info(f"{'─'*80}")

            if not all_tasks:
                # No consolidatable metrics found
                yield self._sse(StreamDoneEvent(
                    total_metrics=total_metrics,
                    successful_metrics=successful,
                    failed_metrics=failed,
                ))
                return

            # 8. Process results as they complete
            task_to_info = {mt.task: mt for mt in all_tasks}
            pending = set(mt.task for mt in all_tasks)

            try:
                while pending:
                    done, pending = await asyncio.wait(
                        pending, return_when=asyncio.FIRST_COMPLETED
                    )

                    for task in done:
                        task_info = task_to_info.get(task)
                        tile_id = task_info.tile_id if task_info else None

                        try:
                            result = task.result()

                            if isinstance(result, list):
                                for metric_result in result:
                                    # Set order from mapping
                                    metric_result.order = metric_to_order.get(metric_result.metric_id)
                                    yield self._sse(metric_result)
                                    if metric_result.status == "success":
                                        successful += 1
                                    else:
                                        failed += 1
                            else:
                                if tile_id:
                                    result.tile_id = tile_id
                                # Set order from mapping
                                result.order = metric_to_order.get(result.metric_id)

                                if (task_info and task_info.is_value_metric and
                                    result.status == "success" and result.last_date):
                                    try:
                                        new_last_date = datetime.fromisoformat(
                                            result.last_date.replace('Z', '+00:00')
                                        )
                                        self.tile_stream_service._cache_last_date(tile_id, new_last_date)
                                    except (ValueError, TypeError):
                                        pass

                                yield self._sse(result)
                                if result.status == "success":
                                    successful += 1
                                else:
                                    failed += 1

                        except asyncio.CancelledError:
                            raise
                        except Exception as e:
                            logger.error(f"Query error: {e}")
                            failed += 1
                            yield self._sse(StreamErrorEvent(
                                message=str(e),
                                details=None,
                            ))

            except (GeneratorExit, asyncio.CancelledError):
                for mt in all_tasks:
                    if not mt.task.done():
                        mt.task.cancel()
                raise

            # 9. Final summary
            total_time_ms = (time.perf_counter() - stream_start) * 1000
            self._log_final_summary(dashboard.id, query_logs, total_time_ms, successful, failed, total_metrics)

            yield self._sse(StreamDoneEvent(
                total_metrics=total_metrics,
                successful_metrics=successful,
                failed_metrics=failed,
            ))

        except (GeneratorExit, asyncio.CancelledError):
            raise
        except Exception as e:
            logger.error(f"Dashboard stream error: {e}", exc_info=True)
            yield self._sse(StreamErrorEvent(
                message=str(e),
                details=None,
            ))

    def _build_individual_sql(self, metric: Metric) -> str:
        """Build SQL for an individual metric (for logging only)"""
        params = metric.parameters or {}
        catalog = params.get("catalog", "iceberg")
        schema = params.get("schema", "foundation")
        table = params.get("table_name", "?")
        value_col = params.get("value_column", "?")
        date_col = params.get("date_column", "?")
        agg = params.get("aggregation", "SUM")
        where = params.get("where_clause", "")

        where_part = f" AND ({where})" if where else ""
        return f"SELECT {agg}({value_col}) FROM {catalog}.{schema}.{table} WHERE CAST({date_col} AS DATE) BETWEEN ? AND ?{where_part}"

    def _build_child_metric_sql(self, spec: MetricQuerySpec, table_key: TableKey) -> str:
        """Build SQL for a child metric within a consolidated group (for logging only)"""
        start_date, end_date = spec.date_range
        start_str = start_date.strftime("%Y-%m-%d") if hasattr(start_date, 'strftime') else str(start_date)[:10]
        end_str = end_date.strftime("%Y-%m-%d") if hasattr(end_date, 'strftime') else str(end_date)[:10]

        where_part = f" AND ({spec.where_clause})" if spec.where_clause else ""
        return (
            f"SELECT {spec.aggregation}({spec.value_column}) "
            f"FROM {table_key.full_name} "
            f"WHERE CAST({spec.date_column} AS DATE) BETWEEN '{start_str}' AND '{end_str}'{where_part}"
        )

    async def _query_last_date_only(
        self,
        metric: Metric,
        user: AuthenticatedUser,
    ) -> Optional[datetime]:
        """
        Execute a lightweight query to get only the last_date from a metric's table.

        This is much faster than a full DATA_HEALTH_CHECK query since it only
        fetches MAX(date_column) without aggregating values.

        Args:
            metric: The metric (typically VALUE) to get the date from
            user: Authenticated user

        Returns:
            The last_date as datetime, or None if query fails
        """
        if not metric.parameters:
            return None

        try:
            sql = self.tile_stream_service.sql_generator.generate_query(
                template_type="LAST_DATE_ONLY",
                parameters=metric.parameters,
            )

            logger.info(f"[SQL-DATE] Lightweight date query: {sql}")
            result = await self.tile_stream_service._execute_query_direct(sql, user, timeout=10)

            if not result:
                return None

            # Extract the date from result
            rows = result.get("rows", [])
            if rows and rows[0] and rows[0][0]:
                date_str = str(rows[0][0])
                # Parse the date string
                if 'T' in date_str or ' ' in date_str:
                    # datetime format
                    date_str = date_str.replace('Z', '+00:00')
                    return datetime.fromisoformat(date_str)
                else:
                    # date-only format
                    from datetime import date as date_type
                    parsed_date = date_type.fromisoformat(date_str[:10])
                    return datetime.combine(parsed_date, datetime.min.time(), tzinfo=timezone.utc)

            return None

        except Exception as e:
            logger.warning(f"[SQL-DATE] Failed to get last_date: {e}")
            return None

    async def _query_consolidated_group(
        self,
        group: ConsolidatedQueryGroup,
        metric_to_tile: dict,
        user: AuthenticatedUser,
        query_log: QueryLog,
    ) -> List[MetricResultEvent]:
        """Execute a consolidated query and split results per metric."""
        results: List[MetricResultEvent] = []
        exec_start = time.perf_counter()

        try:
            sql = self.tile_stream_service.sql_manager.generate_consolidated_query(group)

            if not sql:
                query_log.status = "error"
                query_log.error = "Failed to generate query"
                for spec in group.metrics:
                    actual_type = spec.metric.type.upper() if spec.metric.type else MetricType.REFERENCE.value
                    results.append(MetricResultEvent(
                        metric_id=spec.metric_id,
                        metric_type=actual_type,
                        metric_name=spec.metric.name,
                        status="error",
                        value=None,
                        error="Failed to generate consolidated query",
                        parameters=spec.metric.parameters,
                        tile_id=metric_to_tile.get(spec.metric_id),
                    ))
                return results

            # Execute query
            query_result = await self.tile_stream_service._execute_query_direct(sql, user)
            query_log.exec_time_ms = (time.perf_counter() - exec_start) * 1000

            if not query_result:
                query_log.status = "empty"
                query_log.row_count = 0
                for spec in group.metrics:
                    actual_type = spec.metric.type.upper() if spec.metric.type else MetricType.REFERENCE.value
                    results.append(MetricResultEvent(
                        metric_id=spec.metric_id,
                        metric_type=actual_type,
                        metric_name=spec.metric.name,
                        status="success",
                        value=None,
                        error=None,
                        parameters=spec.metric.parameters,
                        tile_id=metric_to_tile.get(spec.metric_id),
                    ))
                return results

            # Parse and split results
            split_start = time.perf_counter()
            parsed_data = self.tile_stream_service.sql_manager.parse_consolidated_response(query_result)
            split_values = self.tile_stream_service.sql_manager.split_consolidated_results(group, parsed_data)
            query_log.split_time_ms = (time.perf_counter() - split_start) * 1000
            query_log.row_count = len(parsed_data)
            query_log.status = "success"

            # Update children with extracted values
            for i, spec in enumerate(group.metrics):
                split_result = split_values.get(spec.metric_id)
                value = split_result.value if split_result else None
                last_date = split_result.last_date if split_result else None

                if i < len(query_log.children):
                    query_log.children[i]["value"] = value

                actual_type = spec.metric.type.upper() if spec.metric.type else MetricType.REFERENCE.value

                # For VALUE metrics, determine health status and cache the date
                data_status = None
                if spec.is_value_metric:
                    data_status = self.tile_stream_service._determine_health_status(value, last_date)
                    # Update cache with fresh last_date
                    if last_date:
                        tile_id = metric_to_tile.get(spec.metric_id)
                        if tile_id:
                            try:
                                new_last_date = datetime.fromisoformat(last_date.replace('Z', '+00:00'))
                                self.tile_stream_service._cache_last_date(tile_id, new_last_date)
                            except (ValueError, TypeError):
                                pass

                results.append(MetricResultEvent(
                    metric_id=spec.metric_id,
                    metric_type=actual_type,
                    metric_name=spec.metric.name,
                    status="success",
                    value=value,
                    error=None,
                    parameters=spec.metric.parameters,
                    tile_id=metric_to_tile.get(spec.metric_id),
                    data_status=data_status,
                    last_date=last_date,
                ))

        except QueryError as e:
            # QueryError preserves error details from NATS including permission status
            query_log.exec_time_ms = (time.perf_counter() - exec_start) * 1000
            query_log.status = "error"
            query_log.error = e.message
            for spec in group.metrics:
                actual_type = spec.metric.type.upper() if spec.metric.type else MetricType.REFERENCE.value
                # Determine data_status based on error type and metric type
                if e.is_permission_error:
                    data_status = TileDataStatus.NO_PERMISSION.value
                elif spec.is_value_metric:
                    data_status = TileDataStatus.ERROR.value
                else:
                    data_status = None
                results.append(MetricResultEvent(
                    metric_id=spec.metric_id,
                    metric_type=actual_type,
                    metric_name=spec.metric.name,
                    status="error",
                    value=None,
                    error=e.message,
                    parameters=spec.metric.parameters,
                    tile_id=metric_to_tile.get(spec.metric_id),
                    data_status=data_status,
                ))
        except Exception as e:
            query_log.exec_time_ms = (time.perf_counter() - exec_start) * 1000
            query_log.status = "error"
            error_msg = str(e)
            query_log.error = error_msg
            is_perm_error = _is_permission_error(error_msg)
            for spec in group.metrics:
                actual_type = spec.metric.type.upper() if spec.metric.type else MetricType.REFERENCE.value
                # Determine data_status based on error type and metric type
                if is_perm_error:
                    data_status = TileDataStatus.NO_PERMISSION.value
                elif spec.is_value_metric:
                    data_status = TileDataStatus.ERROR.value
                else:
                    data_status = None
                results.append(MetricResultEvent(
                    metric_id=spec.metric_id,
                    metric_type=actual_type,
                    metric_name=spec.metric.name,
                    status="error",
                    value=None,
                    error=error_msg,
                    parameters=spec.metric.parameters,
                    tile_id=metric_to_tile.get(spec.metric_id),
                    data_status=data_status,
                ))

        return results

    async def _query_individual_metric(
        self,
        metric: Metric,
        user: AuthenticatedUser,
        effective_date: Optional[datetime],
        query_log: QueryLog,
    ) -> MetricResultEvent:
        """Execute an individual metric query."""
        exec_start = time.perf_counter()

        try:
            result = await self.tile_stream_service._query_metric(metric, user, effective_date=effective_date)
            query_log.exec_time_ms = (time.perf_counter() - exec_start) * 1000
            query_log.status = "success" if result.status == "success" else "error"
            query_log.error = result.error
            return result
        except Exception as e:
            query_log.exec_time_ms = (time.perf_counter() - exec_start) * 1000
            query_log.status = "error"
            query_log.error = str(e)
            raise

    def _log_final_summary(
        self,
        dashboard_id: int,
        query_logs: List[QueryLog],
        total_time_ms: float,
        successful: int,
        failed: int,
        total_metrics: int,
    ):
        """Log final execution summary with tree format"""
        lines = [
            f"\n{'='*80}",
            f"[DASHBOARD {dashboard_id}] Execution Summary",
            f"{'='*80}",
            f"Total time: {total_time_ms:.0f}ms | Success: {successful}/{total_metrics} | Failed: {failed}",
            f"{'─'*80}",
        ]

        for i, log in enumerate(query_logs):
            is_last = i == len(query_logs) - 1
            prefix = "└──" if is_last else "├──"
            child_prefix = "    " if is_last else "│   "

            status_icon = "✓" if log.status == "success" else "✗" if log.status == "error" else "○"

            if log.query_type == "CONSOLIDATED":
                lines.append(
                    f"{prefix} {status_icon} [CONSOLIDATED] {log.table_name} "
                    f"({log.metric_count} metrics, {log.row_count} rows)"
                )
                lines.append(
                    f"{child_prefix}   Exec: {log.exec_time_ms:.0f}ms | Split: {log.split_time_ms:.0f}ms"
                )
                # Show SQL query
                lines.append(f"{child_prefix}   SQL: {log.sql}")

                # Show child metrics with extracted values, tile_id, tile_name, metric_type, and SQL
                for j, child in enumerate(log.children):
                    is_last_child = j == len(log.children) - 1
                    child_line_prefix = f"{child_prefix}   └──" if is_last_child else f"{child_prefix}   ├──"
                    child_sql_prefix = f"{child_prefix}       " if is_last_child else f"{child_prefix}   │   "
                    value = child.get("value", "N/A")
                    if isinstance(value, float):
                        value = f"{value:,.2f}"
                    tile_id = child.get("tile_id", "?")
                    tile_name = child.get("tile_name", "Unknown")
                    metric_type = child.get("metric_type", "?")
                    child_sql = child.get("sql", "N/A")
                    lines.append(
                        f"{child_line_prefix} [{metric_type}] {child['name']}: {value} (tile: {tile_name} #{tile_id})"
                    )
                    lines.append(f"{child_sql_prefix}SQL: {child_sql}")
            else:
                # Individual queries (VALUE, PREDICTION, REFERENCE)
                tile_info = f"(tile: {log.tile_name} #{log.tile_id})" if log.tile_id and log.tile_name else ""
                lines.append(
                    f"{prefix} {status_icon} [{log.query_type}] {log.table_name} "
                    f"({log.exec_time_ms:.0f}ms) {tile_info}"
                )
                # Show SQL query
                lines.append(f"{child_prefix}   SQL: {log.sql}")
                if log.error:
                    lines.append(f"{child_prefix}   Error: {log.error}")

        lines.append(f"{'='*80}\n")
        logger.debug("\n".join(lines))

    def _sse(self, event: Any) -> str:
        """Format event as SSE message"""
        return f"data: {event.model_dump_json()}\n\n"
