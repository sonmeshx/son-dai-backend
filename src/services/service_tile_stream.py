"""Tile Streaming Service

Streams tile data via Server-Sent Events (SSE).
Backend handles all metric queries and returns extracted values directly.
"""

import asyncio
import json
import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, AsyncGenerator, Dict, List, Optional

import jwt
from nats_models import QueryRequest, QueryResponse

from src.config import config
from src.models.sql_metrics import Metric
from src.models.sql_tile_stream import (
    MetricResultEvent,
    StreamDoneEvent,
    StreamErrorEvent,
    TileInfoEvent,
)
from src.models.sql_tiles import Tile
from src.models.sql_users import AuthenticatedUser
from src.services.service_sql_generator import SQLQueryGenerator
from src.services.service_sql_manager import (
    ConsolidatedQueryGroup,
    SQLManager,
)
from src.sources.nats import NATSService

logger = logging.getLogger(__name__)


class MetricType(str, Enum):
    """Metric type constants matching frontend"""
    VALUE = "VALUE"
    REFERENCE = "REFERENCE"
    PREDICTION = "PREDICTION"
    CHART = "CHART"
    PREDICTION_METADATA = "PREDICTION_METADATA"


class TileDataStatus(str, Enum):
    """Data availability/quality status for VALUE metrics"""
    HEALTHY = "healthy"
    MASKED = "masked"
    EMPTY = "empty"
    OUTDATED = "outdated"
    ERROR = "error"
    NO_PERMISSION = "no_permission"  # User lacks access to this data product


class QueryError(Exception):
    """Custom exception to preserve error details from NATS queries"""
    def __init__(self, message: str, is_permission_error: bool = False):
        super().__init__(message)
        self.message = message
        self.is_permission_error = is_permission_error


def _is_permission_error(error_msg: str) -> bool:
    """
    Detect if an error message indicates a permission/access error.

    Matches patterns like:
    - "backend.error.InsufficientPermissionsError: Insufficient permissions"
    - "Permission denied"
    - "Access denied"
    - "Insufficient permissions"

    Note: OPA policy evaluation failures ("Failed to evaluate OPA policy") are NOT
    permission errors - they indicate the policy engine failed to evaluate, which
    is a system error, not a permission denial.
    """
    if not error_msg:
        return False
    error_lower = error_msg.lower()
    permission_patterns = [
        "insufficientpermissions",
        "insufficient permissions",
        "permission denied",
        "access denied",
        "unauthorized",
        "forbidden",
        "not authorized",
    ]
    return any(pattern in error_lower for pattern in permission_patterns)


# Threshold below which values are considered masked/hidden
# This is a sentinel value used by the data platform to indicate masked data
MASKED_VALUE_THRESHOLD = -999999

# Data is considered outdated if older than this many days
OUTDATED_THRESHOLD_DAYS = 1

# Cache expiration time in hours
LAST_DATE_CACHE_HOURS = 6

# In-memory cache for last_date per tile (keyed by tile_id, value is (last_date, cache_date))
# This ensures REFERENCE/PREDICTION metrics use correct date ranges
_last_date_cache: Dict[int, tuple[datetime, datetime]] = {}


class TileStreamService:
    """Service for streaming tile data via SSE"""

    def __init__(
        self,
        nats_service: NATSService,
    ):
        self.nats_service = nats_service
        self.sql_generator = SQLQueryGenerator()
        self.sql_manager = SQLManager()
        # Cached Auth0 subject for this request (avoids repeated JWT decode)
        self._auth0_subject_cache: Dict[str, str] = {}

    def _get_cached_last_date(self, tile_id: int) -> Optional[datetime]:
        """
        Get cached last_date for a tile if it's still valid (within 6 hours).

        Returns None if no cache or cache has expired.
        """
        if tile_id not in _last_date_cache:
            return None

        cached_last_date, cache_date = _last_date_cache[tile_id]
        now = datetime.now(timezone.utc)

        # Cache is valid for LAST_DATE_CACHE_HOURS (6 hours)
        cache_age_hours = (now - cache_date).total_seconds() / 3600
        if cache_age_hours < LAST_DATE_CACHE_HOURS:
            logger.debug(f"Using cached last_date for tile {tile_id}: {cached_last_date} (age: {cache_age_hours:.1f}h)")
            return cached_last_date

        # Cache expired, remove it
        del _last_date_cache[tile_id]
        logger.debug(f"Cache expired for tile {tile_id} (age: {cache_age_hours:.1f}h)")
        return None

    def _cache_last_date(self, tile_id: int, last_date: datetime) -> None:
        """Cache last_date for a tile (expires after 6 hours)."""
        _last_date_cache[tile_id] = (last_date, datetime.now(timezone.utc))
        logger.debug(f"Cached last_date for tile {tile_id}: {last_date}")

    def _get_auth0_subject(self, user: AuthenticatedUser) -> str:
        """
        Get Auth0 subject from user token, with caching.

        Avoids repeated JWT decode for the same token during a stream.
        """
        token = user.access_token
        if token in self._auth0_subject_cache:
            return self._auth0_subject_cache[token]

        try:
            decoded = jwt.decode(token, options={"verify_signature": False})
            auth0_subject = decoded.get('sub', str(user.id))
        except Exception:
            auth0_subject = str(user.id)

        self._auth0_subject_cache[token] = auth0_subject
        return auth0_subject

    async def stream_tile_data(
        self,
        tile: Tile,
        user: AuthenticatedUser,
        user_metric_preferences: Optional[Dict[int, int]] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Stream tile data as SSE events.

        Flow:
        1. Emit tile_info
        2. Check for cached last_date, use it for other metrics if available
        3. Query ALL metrics in parallel (VALUE uses no date filter, others use cached/today date)
        4. Update cache with fresh last_date from VALUE metric
        5. Stream all metric results as they complete
        6. Emit done

        Args:
            tile: The tile to stream
            user: Authenticated user
            user_metric_preferences: Optional dict mapping metric_id to user's preferred
                display_order. If provided, overrides MetricTile.order for ordering.

        Events:
        - tile_info: Tile metadata
        - metric_result: Individual metric results
          - VALUE metrics include data_status (healthy/outdated/empty/masked/error)
          - VALUE metrics include last_date for freshness indication
        - error: Error events
        - done: Stream completion
        """
        successful = 0
        failed = 0

        try:
            # 1. Emit tile info
            yield self._sse(TileInfoEvent(
                tile_id=tile.id,
                tile_name=tile.name,
                description=tile.description,
                product_name=tile.product_name,
                product_id=tile.product_id,
                product_metadata=None,
                metrics_count=len(tile.metrics),
                organization_id=tile.organization_id,
            ))

            # 2. Get metrics (exclude Chart for performance) and build order mapping
            # Use user preferences if provided, otherwise fall back to MetricTile.order
            metrics = []
            metric_order_map: Dict[int, int] = {}  # metric_id -> display order
            for mt in tile.metrics:
                if mt.metric and mt.metric.type and mt.metric.type.upper() != MetricType.CHART.value:
                    metrics.append(mt.metric)
                    # User preference takes priority over default MetricTile.order
                    if user_metric_preferences and mt.metric.id in user_metric_preferences:
                        metric_order_map[mt.metric.id] = user_metric_preferences[mt.metric.id]
                    else:
                        metric_order_map[mt.metric.id] = mt.order

            if not metrics:
                yield self._sse(StreamDoneEvent(
                    total_metrics=0,
                    successful_metrics=0,
                    failed_metrics=0,
                ))
                return

            # 3. Separate VALUE metric from other metrics
            value_metric = next(
                (m for m in metrics if m.type and m.type.upper() == MetricType.VALUE.value),
                None
            )
            other_metrics = [
                m for m in metrics if not m.type or m.type.upper() != MetricType.VALUE.value
            ]

            # 4. Get effective_date for REFERENCE/PREDICTION metrics
            # Priority: cached last_date > lightweight date query > fallback to today
            cached_last_date = self._get_cached_last_date(tile.id)
            if cached_last_date:
                effective_date_for_others = cached_last_date
                logger.debug(f"[TILE {tile.id}] Using cached last_date: {cached_last_date}")
            elif value_metric:
                # No cache - fetch actual last_date from the VALUE metric's table
                effective_date_for_others = await self._query_last_date_only(value_metric, user)
                if effective_date_for_others:
                    logger.info(f"[TILE {tile.id}] Fetched last_date from DB: {effective_date_for_others}")
                    self._cache_last_date(tile.id, effective_date_for_others)
                else:
                    effective_date_for_others = datetime.now(timezone.utc)
                    logger.warning(f"[TILE {tile.id}] Could not fetch last_date, using today as fallback")
            else:
                effective_date_for_others = datetime.now(timezone.utc)
                logger.debug(f"[TILE {tile.id}] No VALUE metric, using today as fallback")

            # 5. Use SQL Manager to group and consolidate REFERENCE metrics
            # This reduces N queries to 1 query per distinct table
            groups = self.sql_manager.group_metrics_by_table(
                other_metrics, effective_date_for_others
            )
            consolidatable_groups = self.sql_manager.get_consolidatable_groups(groups)
            non_consolidatable_metrics = self.sql_manager.get_non_consolidatable_metrics(
                other_metrics, groups
            )

            # Log consolidation stats (debug level to reduce noise)
            consolidated_count = sum(len(g.metrics) for g in consolidatable_groups)
            total_other_metrics = len(other_metrics)
            if consolidated_count > 0:
                logger.debug(
                    f"[SQL-MANAGER] Consolidating {consolidated_count} metrics into "
                    f"{len(consolidatable_groups)} queries (saved {consolidated_count - len(consolidatable_groups)} queries)"
                )
            else:
                if total_other_metrics == 0:
                    logger.debug("[SQL-MANAGER] No non-VALUE metrics to consolidate")
                else:
                    logger.debug(f"[SQL-MANAGER] No consolidation possible for {total_other_metrics} metrics")

            # 6. Pre-connect NATS to avoid lock contention in parallel tasks
            # Each task calls connect() which uses a lock - pre-connecting ensures
            # all tasks can execute truly in parallel
            await self.nats_service.nats_client.connect()

            # 7. Create tasks for ALL metrics
            # VALUE metric uses effective_date=None (DATA_HEALTH_CHECK ignores date)
            # Consolidated groups use single query + result splitting
            # Non-consolidatable metrics use individual queries
            all_tasks: list[tuple[asyncio.Task, Metric, bool]] = []

            if value_metric:
                task = asyncio.create_task(
                    self._query_metric(value_metric, user, effective_date=None)
                )
                all_tasks.append((task, value_metric, True))  # True = is_value_metric

            # Create tasks for consolidated groups (one task per group, returns multiple results)
            consolidated_tasks: list[asyncio.Task] = []
            for group in consolidatable_groups:
                task = asyncio.create_task(
                    self._query_consolidated_group(group, user)
                )
                consolidated_tasks.append(task)

            # Create tasks for non-consolidatable metrics (individual queries)
            for m in non_consolidatable_metrics:
                task = asyncio.create_task(
                    self._query_metric(m, user, effective_date=effective_date_for_others)
                )
                all_tasks.append((task, m, False))

            # 8. Process results as they complete
            # Combine individual metric tasks and consolidated group tasks
            individual_tasks = [t[0] for t in all_tasks]
            all_pending_tasks = individual_tasks + consolidated_tasks

            try:
                for coro in asyncio.as_completed(all_pending_tasks):
                    try:
                        result = await coro

                        # Consolidated group tasks return a list of MetricResultEvents
                        if isinstance(result, list):
                            for metric_result in result:
                                # Set order from mapping
                                metric_result.order = metric_order_map.get(metric_result.metric_id)
                                logger.debug(f"Consolidated metric result: {metric_result.metric_id} status={metric_result.status}")
                                yield self._sse(metric_result)
                                if metric_result.status == "success":
                                    successful += 1
                                else:
                                    failed += 1
                        else:
                            # Individual metric result
                            # Set order from mapping
                            result.order = metric_order_map.get(result.metric_id)
                            logger.debug(f"Metric result: {result.metric_id} status={result.status}")

                            # If this is a VALUE metric result, update the cache
                            if (result.status == "success" and
                                result.metric_type == MetricType.VALUE.value and
                                result.last_date):
                                try:
                                    new_last_date = datetime.fromisoformat(
                                        result.last_date.replace('Z', '+00:00')
                                    )
                                    self._cache_last_date(tile.id, new_last_date)
                                except (ValueError, TypeError):
                                    pass

                            yield self._sse(result)
                            if result.status == "success":
                                successful += 1
                            else:
                                failed += 1
                    except asyncio.CancelledError:
                        logger.debug("Task was cancelled")
                        raise
                    except Exception as e:
                        logger.error(f"Metric query error: {e}")
                        failed += 1
                        yield self._sse(StreamErrorEvent(
                            message=str(e),
                            details=None,
                        ))
            except (GeneratorExit, asyncio.CancelledError):
                # Client disconnected - cancel pending tasks
                logger.debug("Client disconnected, cancelling pending metric queries")
                for task in all_pending_tasks:
                    if not task.done():
                        task.cancel()
                raise

            # 9. Done
            yield self._sse(StreamDoneEvent(
                total_metrics=len(metrics),
                successful_metrics=successful,
                failed_metrics=failed,
            ))

        except (GeneratorExit, asyncio.CancelledError):
            # Client disconnected - propagate without logging as error
            logger.debug("Stream closed by client")
            raise
        except Exception as e:
            logger.error(f"Stream error: {e}", exc_info=True)
            yield self._sse(StreamErrorEvent(
                message=str(e),
                details=None,
            ))

    async def _query_metric(
        self,
        metric: Metric,
        user: AuthenticatedUser,
        effective_date: Optional[datetime] = None,
    ) -> MetricResultEvent:
        """
        Execute a metric query via NATS and determine health status for VALUE metrics.

        Args:
            metric: The metric to query
            user: Authenticated user
            effective_date: Base date for SQL generation.
                - For VALUE metrics: ignored (uses DATA_HEALTH_CHECK with no date filter)
                - For REFERENCE/PREDICTION: uses this as base date for date range calculations
                - If None, defaults to today
        """
        metric_type = metric.type.upper() if metric.type else "UNKNOWN"
        is_value_metric = metric_type == MetricType.VALUE.value

        try:
            if not metric.parameters or not metric.sql_query_template:
                return MetricResultEvent(
                    metric_id=metric.id,
                    metric_type=metric_type,
                    metric_name=metric.name,
                    status="error",
                    value=None,
                    error="Missing parameters or template",
                    parameters=metric.parameters,
                    data_status=TileDataStatus.ERROR.value if is_value_metric else None,
                )

            # For VALUE metrics, use DATA_HEALTH_CHECK to get most recent data
            # This ensures we show "outdated" status instead of "empty" when data exists but is stale
            if is_value_metric:
                template = "DATA_HEALTH_CHECK"
            elif metric_type == MetricType.PREDICTION.value:
                # Force PREDICTION template for PREDICTION metrics
                # The DB may have AGGREGATED_VALUE but we need same-day prediction lookup
                template = "PREDICTION"
            else:
                template = metric.sql_query_template

            # Use effective_date (lastDate from VALUE metric) for REFERENCE/PREDICTION metrics
            # This ensures all metrics use the same base date for consistency
            sql = self.sql_generator.generate_query(
                template_type=template,
                parameters=metric.parameters,
                date=effective_date,  # None for VALUE (DATA_HEALTH_CHECK ignores it)
            )

            # Log the SQL query for debugging
            query_start = datetime.now(timezone.utc)
            table_name = metric.parameters.get('table_name', 'N/A')
            logger.info(
                f"[SQL-INDIVIDUAL] START metric_id={metric.id} type={metric_type} "
                f"table={table_name}"
            )
            logger.info(f"[SQL-INDIVIDUAL] SQL: {sql}")

            result = await self._execute_query_direct(sql, user)
            query_elapsed = (datetime.now(timezone.utc) - query_start).total_seconds()
            logger.info(
                f"[SQL-INDIVIDUAL] DONE metric_id={metric.id} table={table_name} "
                f"time={query_elapsed:.2f}s"
            )

            if not result:
                return MetricResultEvent(
                    metric_id=metric.id,
                    metric_type=metric_type,
                    metric_name=metric.name,
                    status="error",
                    value=None,
                    error="Query returned no result",
                    parameters=metric.parameters,
                    data_status=TileDataStatus.EMPTY.value if is_value_metric else None,
                )

            value = self._extract_value(result)
            last_date = self._extract_last_date(result)

            # Determine health status for VALUE metrics
            health_status = None
            if is_value_metric:
                health_status = self._determine_health_status(value, last_date)

            return MetricResultEvent(
                metric_id=metric.id,
                metric_type=metric_type,
                metric_name=metric.name,
                status="success",
                value=value,
                error=None,
                parameters=metric.parameters,
                data_status=health_status,
                last_date=last_date,
            )

        except QueryError as e:
            # QueryError preserves error details from NATS including permission status
            logger.error(f"Metric query error for {metric.id}: {e.message}")
            data_status = None
            if e.is_permission_error:
                # Permission error - use NO_PERMISSION for all metric types
                data_status = TileDataStatus.NO_PERMISSION.value
            elif is_value_metric:
                data_status = TileDataStatus.ERROR.value

            return MetricResultEvent(
                metric_id=metric.id,
                metric_type=metric_type,
                metric_name=metric.name,
                status="error",
                value=None,
                error=e.message,
                parameters=metric.parameters,
                data_status=data_status,
            )
        except Exception as e:
            logger.error(f"Metric query error for {metric.id}: {e}")
            error_msg = str(e)
            # Check for permission/access errors in generic exceptions
            is_perm_error = _is_permission_error(error_msg)
            data_status = None
            if is_perm_error:
                data_status = TileDataStatus.NO_PERMISSION.value
            elif is_value_metric:
                data_status = TileDataStatus.ERROR.value

            return MetricResultEvent(
                metric_id=metric.id,
                metric_type=metric_type,
                metric_name=metric.name,
                status="error",
                value=None,
                error=error_msg,
                parameters=metric.parameters,
                data_status=data_status,
            )

    async def _query_consolidated_group(
        self,
        group: ConsolidatedQueryGroup,
        user: AuthenticatedUser,
    ) -> List[MetricResultEvent]:
        """
        Execute a consolidated query for a group of metrics and split results.

        This method:
        1. Generates a single SQL query covering all metrics' date ranges
        2. Executes the query via NATS
        3. Splits the results to compute each metric's individual value

        Args:
            group: Consolidated query group with metrics
            user: Authenticated user

        Returns:
            List of MetricResultEvent for each metric in the group
        """
        results: List[MetricResultEvent] = []

        try:
            # Generate consolidated query
            sql = self.sql_manager.generate_consolidated_query(group)

            if not sql:
                # Fallback: query each metric individually if consolidation fails
                logger.warning(
                    f"Failed to generate consolidated query for table {group.table_key.full_name}, "
                    f"falling back to individual queries"
                )
                for spec in group.metrics:
                    result = await self._query_metric(
                        spec.metric, user, effective_date=datetime.now(timezone.utc)
                    )
                    results.append(result)
                return results

            # Log when the query task actually starts executing (for parallel debugging)
            task_start_time = datetime.now(timezone.utc)
            logger.debug(
                f"[SQL-MANAGER] START query for {len(group.metrics)} metrics "
                f"from {group.table_key.table_name} at {task_start_time.strftime('%H:%M:%S.%f')[:-3]}"
            )
            logger.debug(f"[SQL-MANAGER] Consolidated SQL: {sql}")

            # Execute the consolidated query with timing
            query_result = await self._execute_query_direct(sql, user)
            query_elapsed = (datetime.now(timezone.utc) - task_start_time).total_seconds()

            if not query_result:
                logger.warning(
                    f"[SQL-MANAGER] Consolidated query returned no result after {query_elapsed:.2f}s "
                    f"for {group.table_key.full_name}"
                )
                # Return success with null value for all metrics in the group
                # This is consistent with service_dashboard_stream.py behavior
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
                        data_status=None,
                    ))
                return results

            # Parse the consolidated response
            consolidated_data = self.sql_manager.parse_consolidated_response(query_result)

            # Split results for each metric
            split_values = self.sql_manager.split_consolidated_results(group, consolidated_data)

            # Create result events for each metric
            for spec in group.metrics:
                split_result = split_values.get(spec.metric_id)
                value = split_result.value if split_result else None
                last_date = split_result.last_date if split_result else None
                actual_type = spec.metric.type.upper() if spec.metric.type else MetricType.REFERENCE.value

                # For VALUE metrics, determine health status
                data_status = None
                if spec.is_value_metric:
                    data_status = self._determine_health_status(value, last_date)

                results.append(MetricResultEvent(
                    metric_id=spec.metric_id,
                    metric_type=actual_type,
                    metric_name=spec.metric.name,
                    status="success",
                    value=value,
                    error=None,
                    parameters=spec.metric.parameters,
                    data_status=data_status,
                    last_date=last_date,
                ))

            logger.debug(
                f"[SQL-MANAGER] DONE query for {group.table_key.table_name} in {query_elapsed:.2f}s "
                f"({len(results)} metrics, {len(consolidated_data)} data points)"
            )

        except QueryError as e:
            # QueryError preserves error details from NATS including permission status
            logger.error(f"[SQL-MANAGER] Consolidated query error for {group.table_key.full_name}: {e.message}")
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
                    data_status=data_status,
                ))
        except Exception as e:
            logger.error(f"[SQL-MANAGER] Consolidated query error for {group.table_key.full_name}: {e}")
            error_msg = str(e)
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
                    data_status=data_status,
                ))

        return results

    def _determine_health_status(self, value: Any, last_date: Optional[str]) -> str:
        """Determine health status based on value and last_date"""
        # Check for empty/null data
        if value is None:
            return TileDataStatus.EMPTY.value

        # Check for masked data (value below threshold)
        if isinstance(value, (int, float)) and value < MASKED_VALUE_THRESHOLD:
            return TileDataStatus.MASKED.value

        # Check for outdated data
        if last_date:
            try:
                # Parse the date string - handle both date-only and datetime formats
                last_date_str = last_date.replace('Z', '+00:00')
                last_date_dt = datetime.fromisoformat(last_date_str)

                # If the datetime is offset-naive (no timezone), assume UTC
                if last_date_dt.tzinfo is None:
                    last_date_dt = last_date_dt.replace(tzinfo=timezone.utc)

                now = datetime.now(timezone.utc)
                if now - last_date_dt > timedelta(days=OUTDATED_THRESHOLD_DAYS):
                    return TileDataStatus.OUTDATED.value
            except (ValueError, TypeError):
                pass  # If date parsing fails, assume healthy

        return TileDataStatus.HEALTHY.value

    def _extract_last_date(self, result: Any) -> Optional[str]:
        """Extract last_date from query result (second column if present)"""
        if not result:
            return None

        if isinstance(result, dict):
            rows = result.get("rows", [])
            if rows and len(rows[0]) >= 2:
                last_date = rows[0][1]
                return str(last_date) if last_date else None

        return None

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
            sql = self.sql_generator.generate_query(
                template_type="LAST_DATE_ONLY",
                parameters=metric.parameters,
            )

            logger.info(f"[SQL-DATE] Lightweight date query: {sql}")
            result = await self._execute_query_direct(sql, user, timeout=10)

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

    async def _execute_query_direct(
        self,
        sql: str,
        user: AuthenticatedUser,
        timeout: int = 120,
    ) -> Optional[Dict[str, Any]]:
        """Execute query via NATS directly without task registry (for parallel execution)"""
        loop = asyncio.get_running_loop()
        result_future: asyncio.Future = loop.create_future()
        request_id = str(uuid.uuid4())
        subscription = None
        start_time = datetime.now(timezone.utc)

        logger.debug(f"[NATS-TILE] START request_id={request_id[:8]} at {start_time.strftime('%H:%M:%S.%f')[:-3]}")

        try:
            nats_client = self.nats_service.nats_client
            # Ensure NATS client is connected before getting connection
            await nats_client.connect()
            nc = nats_client.get_connection()
            logger.debug(f"[NATS-TILE] request_id={request_id} NATS connection obtained, is_connected={nats_client.is_connected()}")

            # Create callback topic
            callback_topic = nats_client.build_subject(
                f"foundation.events.data_product.response.query.{request_id}"
            )
            logger.debug(f"[NATS-TILE] request_id={request_id} callback_topic={callback_topic}")

            # Response handler that resolves the future
            async def on_response(msg):
                elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.debug(f"[NATS-TILE] request_id={request_id} RESPONSE RECEIVED after {elapsed:.2f}s, data_size={len(msg.data)} bytes")
                try:
                    response_data = json.loads(msg.data.decode())
                    response = QueryResponse(**response_data)
                    logger.debug(f"[NATS-TILE] request_id={request_id} response_status={response.status}, has_data={response.data is not None}")
                    if response.status == "success":
                        if response.data:
                            rows_count = len(response.data.get("rows", [])) if isinstance(response.data, dict) else 0
                            logger.debug(f"[NATS-TILE] request_id={request_id} SUCCESS rows_count={rows_count}")
                        result_future.set_result(response.data)
                    else:
                        error_msg = response.error_message or "Query failed"
                        logger.warning(f"[NATS-TILE] request_id={request_id} FAILED error={error_msg}")
                        # Detect permission errors from the error message
                        is_permission_error = _is_permission_error(error_msg)
                        result_future.set_exception(QueryError(error_msg, is_permission_error=is_permission_error))
                except Exception as e:
                    logger.error(f"[NATS-TILE] request_id={request_id} Error parsing NATS response: {e}")
                    result_future.set_exception(QueryError(str(e), is_permission_error=False))

            # Subscribe to response
            subscription = await nc.subscribe(callback_topic, cb=on_response)
            logger.debug(f"[NATS-TILE] request_id={request_id} Subscribed to callback topic")

            # Get Auth0 subject (cached to avoid repeated JWT decode)
            auth0_subject = self._get_auth0_subject(user)

            # Create and publish request
            query_request = QueryRequest(
                request_id=request_id,
                sql_query=sql,
                user_id=auth0_subject,
                organization=config.foundation_organization,
                callback_topic=callback_topic,
                access_token=user.access_token,
            )

            request_topic = nats_client.build_subject("foundation.events.data_product.request.query")
            request_payload = query_request.model_dump_json()
            logger.debug(f"[NATS-TILE] request_id={request_id} Publishing to request_topic={request_topic}")
            logger.debug(f"[NATS-TILE] request_id={request_id} REQUEST BODY: {request_payload}")
            await nc.publish(request_topic, request_payload.encode())
            logger.debug(f"[NATS-TILE] request_id={request_id} PUBLISHED, waiting for response (timeout={timeout}s)")

            # Wait for result with timeout
            try:
                result = await asyncio.wait_for(result_future, timeout=timeout)
                elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.debug(f"[NATS-TILE] DONE request_id={request_id[:8]} in {elapsed:.2f}s")
                return result
            except asyncio.TimeoutError:
                elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.error(f"[NATS-TILE] request_id={request_id} TIMEOUT after {elapsed:.2f}s (limit={timeout}s) - NO RESPONSE RECEIVED")
                return None

        except asyncio.CancelledError:
            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
            logger.debug(f"[NATS-TILE] request_id={request_id} CANCELLED after {elapsed:.2f}s")
            raise
        except QueryError:
            # Re-raise QueryError so callers can handle permission errors properly
            raise
        except Exception as e:
            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
            logger.error(f"[NATS-TILE] request_id={request_id} ERROR after {elapsed:.2f}s: {e}", exc_info=True)
            return None
        finally:
            # Always unsubscribe
            if subscription:
                try:
                    await subscription.unsubscribe()
                    logger.debug(f"[NATS-TILE] request_id={request_id} Unsubscribed from callback topic")
                except Exception as unsub_err:
                    logger.warning(f"[NATS-TILE] request_id={request_id} Failed to unsubscribe: {unsub_err}")

    def _extract_value(self, result: Any) -> Any:
        """Extract value from query result and ensure it's a valid number"""
        if not result:
            return None

        raw_value = None

        if isinstance(result, dict):
            rows = result.get("rows", [])
            if rows and rows[0]:
                raw_value = rows[0][0]

        elif hasattr(result, 'value'):
            value = result.value
            if isinstance(value, dict) and "rows" in value:
                rows = value["rows"]
                if rows and rows[0]:
                    raw_value = rows[0][0]
            else:
                raw_value = value
        else:
            raw_value = result

        # Ensure the value is a valid number (not NaN, Infinity, or non-numeric)
        return self._sanitize_numeric_value(raw_value)

    def _sanitize_numeric_value(self, value: Any) -> Any:
        """Sanitize value to ensure it's a valid number or None"""
        if value is None:
            return None

        # Handle string representations of special values
        if isinstance(value, str):
            lower_val = value.lower().strip()
            if lower_val in ("nan", "null", "none", "infinity", "-infinity", "inf", "-inf"):
                return None
            # Try to convert string to number
            try:
                return float(value)
            except (ValueError, TypeError):
                return None

        # Handle Python float special values
        if isinstance(value, float):
            if math.isnan(value) or math.isinf(value):
                return None

        # Return numeric types as-is
        if isinstance(value, (int, float)):
            return value

        # Non-numeric types return None
        return None

    def _sse(self, event: Any) -> str:
        """Format event as SSE message"""
        return f"data: {event.model_dump_json()}\n\n"
