"""Tile Streaming Service

Streams tile data via Server-Sent Events (SSE).
Backend handles all metric queries and returns extracted values directly.
"""

import asyncio
import json
import logging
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


class TileStreamService:
    """Service for streaming tile data via SSE"""

    def __init__(
        self,
        nats_service: NATSService,
    ):
        self.nats_service = nats_service
        self.sql_generator = SQLQueryGenerator()

    async def stream_tile_data(
        self,
        tile: Tile,
        user: AuthenticatedUser,
    ) -> AsyncGenerator[str, None]:
        """
        Stream tile data as SSE events.

        Events:
        1. tile_info - Tile metadata
        2. metric_result - Individual metric results (streamed as completed)
        3. error - Error events
        4. done - Stream completion

        Note: Health check is no longer a separate query. Frontend derives
        health status from the VALUE metric result.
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
                if mt.metric and mt.metric.type.upper() != MetricType.CHART.value
            ]

            # 3. Execute ALL metric queries in parallel (no separate health check)
            if metrics:
                tasks = [asyncio.create_task(self._query_metric(m, user)) for m in metrics]
                try:
                    for coro in asyncio.as_completed(tasks):
                        try:
                            result = await coro
                            logger.debug(f"Metric result: {result.metric_id} status={result.status}")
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
                    for task in tasks:
                        if not task.done():
                            task.cancel()
                    raise

            # 4. Done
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
    ) -> MetricResultEvent:
        """Execute a metric query via NATS and determine health status for VALUE metrics"""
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

            sql = self.sql_generator.generate_query(
                template_type=metric.sql_query_template,
                parameters=metric.parameters,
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
                last_date_dt = datetime.fromisoformat(last_date.replace('Z', '+00:00'))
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
        timeout: int = 30,
    ) -> Optional[Dict[str, Any]]:
        """Execute query via NATS directly without task registry (for parallel execution)"""
        loop = asyncio.get_running_loop()
        result_future: asyncio.Future = loop.create_future()
        request_id = str(uuid.uuid4())
        subscription = None

        try:
            nats_client = self.nats_service.nats_client
            nc = nats_client.get_connection()

            # Create callback topic
            callback_topic = nats_client.build_subject(
                f"foundation.events.data_product.response.query.{request_id}"
            )

            # Response handler that resolves the future
            async def on_response(msg):
                try:
                    response_data = json.loads(msg.data.decode())
                    response = QueryResponse(**response_data)
                    if response.status == "success":
                        result_future.set_result(response.data)
                    else:
                        result_future.set_result(None)
                except Exception as e:
                    logger.error(f"Error parsing NATS response: {e}")
                    result_future.set_result(None)

            # Subscribe to response
            subscription = await nc.subscribe(callback_topic, cb=on_response)

            # Extract Auth0 subject
            try:
                decoded = jwt.decode(user.access_token, options={"verify_signature": False})
                auth0_subject = decoded.get('sub', str(user.id))
            except Exception:
                auth0_subject = str(user.id)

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
            await nc.publish(request_topic, query_request.model_dump_json().encode())
            logger.debug(f"Published NATS query {request_id}")

            # Wait for result with timeout
            try:
                result = await asyncio.wait_for(result_future, timeout=timeout)
                return result
            except asyncio.TimeoutError:
                logger.warning(f"Query timed out after {timeout}s: {request_id}")
                return None

        except asyncio.CancelledError:
            logger.debug(f"Query cancelled: {request_id}")
            raise
        except Exception as e:
            logger.error(f"Query error: {e}", exc_info=True)
            return None
        finally:
            # Always unsubscribe
            if subscription:
                try:
                    await subscription.unsubscribe()
                except Exception:
                    pass

    def _extract_value(self, result: Any) -> Any:
        """Extract value from query result"""
        if not result:
            return None

        if isinstance(result, dict):
            rows = result.get("rows", [])
            if rows and rows[0]:
                return rows[0][0]

        if hasattr(result, 'value'):
            value = result.value
            if isinstance(value, dict) and "rows" in value:
                rows = value["rows"]
                if rows and rows[0]:
                    return rows[0][0]
            return value

        return result

    def _sse(self, event: Any) -> str:
        """Format event as SSE message"""
        return f"data: {event.model_dump_json()}\n\n"
