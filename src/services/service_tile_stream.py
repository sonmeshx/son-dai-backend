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
from typing import Any, AsyncGenerator, Dict, Optional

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


# Threshold below which values are considered masked/hidden
# This is a sentinel value used by the data platform to indicate masked data
MASKED_VALUE_THRESHOLD = -999999

# Data is considered outdated if older than this many days
OUTDATED_THRESHOLD_DAYS = 1

# In-memory cache for last_date per tile (keyed by tile_id, value is (last_date, cache_date))
# This avoids blocking other metrics while waiting for VALUE metric
_last_date_cache: Dict[int, tuple[datetime, datetime]] = {}


class TileStreamService:
    """Service for streaming tile data via SSE"""

    def __init__(
        self,
        nats_service: NATSService,
    ):
        self.nats_service = nats_service
        self.sql_generator = SQLQueryGenerator()
        # Cached Auth0 subject for this request (avoids repeated JWT decode)
        self._auth0_subject_cache: Dict[str, str] = {}

    def _get_cached_last_date(self, tile_id: int) -> Optional[datetime]:
        """
        Get cached last_date for a tile if it's still valid (same day).

        Returns None if no cache or cache is from a different day.
        """
        if tile_id not in _last_date_cache:
            return None

        cached_last_date, cache_date = _last_date_cache[tile_id]
        today = datetime.now(timezone.utc).date()

        # Cache is valid only for the same day
        if cache_date.date() == today:
            logger.debug(f"Using cached last_date for tile {tile_id}: {cached_last_date}")
            return cached_last_date

        # Cache expired, remove it
        del _last_date_cache[tile_id]
        return None

    def _cache_last_date(self, tile_id: int, last_date: datetime) -> None:
        """Cache last_date for a tile (expires at end of day)."""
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
                product_urn=tile.product_urn,
                product_metadata=None,
                metrics_count=len(tile.metrics),
                organization_id=tile.organization_id,
            ))

            # 2. Get metrics (exclude Chart for performance)
            metrics = [
                mt.metric for mt in tile.metrics
                if mt.metric and mt.metric.type and mt.metric.type.upper() != MetricType.CHART.value
            ]

            if not metrics:
                yield self._sse(StreamDoneEvent(
                    total_metrics=0,
                    successful_metrics=0,
                    failed_metrics=0,
                ))
                return

            # 3. Get cached last_date or use today as fallback
            # This allows us to run all metrics in parallel instead of waiting for VALUE
            cached_last_date = self._get_cached_last_date(tile.id)
            effective_date_for_others = cached_last_date or datetime.now(timezone.utc)

            # 4. Separate VALUE metric from other metrics
            value_metric = next(
                (m for m in metrics if m.type and m.type.upper() == MetricType.VALUE.value),
                None
            )
            other_metrics = [
                m for m in metrics if not m.type or m.type.upper() != MetricType.VALUE.value
            ]

            # 5. Create tasks for ALL metrics in parallel
            # VALUE metric uses effective_date=None (DATA_HEALTH_CHECK ignores date)
            # Other metrics use cached last_date or today
            all_tasks: list[tuple[asyncio.Task, Metric, bool]] = []

            if value_metric:
                task = asyncio.create_task(
                    self._query_metric(value_metric, user, effective_date=None)
                )
                all_tasks.append((task, value_metric, True))  # True = is_value_metric

            for m in other_metrics:
                task = asyncio.create_task(
                    self._query_metric(m, user, effective_date=effective_date_for_others)
                )
                all_tasks.append((task, m, False))

            # 6. Process results as they complete
            tasks_only = [t[0] for t in all_tasks]
            try:
                for coro in asyncio.as_completed(tasks_only):
                    try:
                        result = await coro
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
                        logger.info("Task was cancelled")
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
                logger.info("Client disconnected, cancelling pending metric queries")
                for task in tasks_only:
                    if not task.done():
                        task.cancel()
                raise

            # 7. Done
            yield self._sse(StreamDoneEvent(
                total_metrics=len(metrics),
                successful_metrics=successful,
                failed_metrics=failed,
            ))

        except (GeneratorExit, asyncio.CancelledError):
            # Client disconnected - propagate without logging as error
            logger.info("Stream closed by client")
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

            result = await self._execute_query_direct(sql, user)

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

        except Exception as e:
            logger.error(f"Metric query error for {metric.id}: {e}")
            error_msg = str(e).lower()
            # Check for permission/access errors
            health_status = None
            if is_value_metric:
                if "permission" in error_msg or "access" in error_msg:
                    health_status = TileDataStatus.MASKED.value
                else:
                    health_status = TileDataStatus.ERROR.value

            return MetricResultEvent(
                metric_id=metric.id,
                metric_type=metric_type,
                metric_name=metric.name,
                status="error",
                value=None,
                error=str(e),
                parameters=metric.parameters,
                data_status=health_status,
            )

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

        logger.info(f"[NATS-TILE] Starting query request_id={request_id}")

        try:
            nats_client = self.nats_service.nats_client
            # Ensure NATS client is connected before getting connection
            await nats_client.connect()
            nc = nats_client.get_connection()
            logger.info(f"[NATS-TILE] request_id={request_id} NATS connection obtained, is_connected={nats_client.is_connected()}")

            # Create callback topic
            callback_topic = nats_client.build_subject(
                f"foundation.events.data_product.response.query.{request_id}"
            )
            logger.info(f"[NATS-TILE] request_id={request_id} callback_topic={callback_topic}")

            # Response handler that resolves the future
            async def on_response(msg):
                elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.info(f"[NATS-TILE] request_id={request_id} RESPONSE RECEIVED after {elapsed:.2f}s, data_size={len(msg.data)} bytes")
                try:
                    response_data = json.loads(msg.data.decode())
                    response = QueryResponse(**response_data)
                    logger.info(f"[NATS-TILE] request_id={request_id} response_status={response.status}, has_data={response.data is not None}")
                    if response.status == "success":
                        if response.data:
                            rows_count = len(response.data.get("rows", [])) if isinstance(response.data, dict) else 0
                            logger.info(f"[NATS-TILE] request_id={request_id} SUCCESS rows_count={rows_count}")
                        result_future.set_result(response.data)
                    else:
                        logger.warning(f"[NATS-TILE] request_id={request_id} FAILED error={response.error_message}")
                        result_future.set_result(None)
                except Exception as e:
                    logger.error(f"[NATS-TILE] request_id={request_id} Error parsing NATS response: {e}")
                    result_future.set_result(None)

            # Subscribe to response
            subscription = await nc.subscribe(callback_topic, cb=on_response)
            logger.info(f"[NATS-TILE] request_id={request_id} Subscribed to callback topic")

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
            logger.info(f"[NATS-TILE] request_id={request_id} Publishing to request_topic={request_topic}")
            logger.info(f"[NATS-TILE] request_id={request_id} REQUEST BODY: {request_payload}")
            await nc.publish(request_topic, request_payload.encode())
            logger.info(f"[NATS-TILE] request_id={request_id} PUBLISHED, waiting for response (timeout={timeout}s)")

            # Wait for result with timeout
            try:
                result = await asyncio.wait_for(result_future, timeout=timeout)
                elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.info(f"[NATS-TILE] request_id={request_id} Query completed in {elapsed:.2f}s, has_result={result is not None}")
                return result
            except asyncio.TimeoutError:
                elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.error(f"[NATS-TILE] request_id={request_id} TIMEOUT after {elapsed:.2f}s (limit={timeout}s) - NO RESPONSE RECEIVED")
                return None

        except asyncio.CancelledError:
            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
            logger.info(f"[NATS-TILE] request_id={request_id} CANCELLED after {elapsed:.2f}s")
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
