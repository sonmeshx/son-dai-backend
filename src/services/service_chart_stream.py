"""Chart Data Streaming Service

Streams chart data (historical + prediction) via Server-Sent Events (SSE).
Backend handles query execution and returns results directly.
"""

import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, AsyncGenerator, Dict, List, Optional

import jwt
from nats_models import QueryRequest, QueryResponse
from pydantic import BaseModel

from src.config import config
from src.models.sql_metrics import Metric
from src.models.sql_users import AuthenticatedUser
from src.sources.nats import NATSService

logger = logging.getLogger(__name__)


class TimeResolution(str, Enum):
    """Time resolution for date grouping"""
    DAY = "DAY"
    WEEK = "WEEK"
    MONTH = "MONTH"
    YEAR = "YEAR"


class ChartStreamEvent(BaseModel):
    """Base SSE event for chart streaming"""
    type: str


class ChartDataEvent(ChartStreamEvent):
    """Event containing chart data results"""
    type: str = "chart_data"
    metric_id: int
    status: str  # "success", "error"
    data: Optional[List[Dict[str, Any]]] = None  # [{date, historical_value, prediction_value}]
    error: Optional[str] = None


class ChartStreamDoneEvent(ChartStreamEvent):
    """Event signaling stream completion"""
    type: str = "done"


class PredictionMetadataEvent(ChartStreamEvent):
    """Event containing prediction metadata results"""
    type: str = "prediction_metadata"
    metric_id: int
    status: str  # "success", "error"
    metadata: Optional[Any] = None
    error: Optional[str] = None


class ChartStreamService:
    """Service for streaming chart data via SSE"""

    def __init__(self, nats_service: NATSService):
        self.nats_service = nats_service

    async def stream_chart_data(
        self,
        metric: Metric,
        user: AuthenticatedUser,
        start_date: str,
        end_date: str,
        prediction_days: Optional[int] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Stream chart data as SSE events.

        Args:
            metric: Chart metric to query
            user: Authenticated user
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            prediction_days: Number of prediction days (1-30). If None, defaults
                to the number of historical days (capped at 30).

        Yields:
            SSE formatted events
        """
        try:
            # Generate and execute query
            sql = self._generate_chart_query(metric, start_date, end_date, prediction_days)
            logger.info(f"[CHART-STREAM] metric_id={metric.id} start={start_date} end={end_date} SQL: {sql}")
            result = await self._execute_query_direct(sql, user)

            if result:
                data = self._format_chart_data(result)
                yield self._sse(ChartDataEvent(
                    metric_id=metric.id,
                    status="success",
                    data=data,
                ))
            else:
                yield self._sse(ChartDataEvent(
                    metric_id=metric.id,
                    status="error",
                    error="Query returned no result",
                ))

        except (GeneratorExit, asyncio.CancelledError):
            logger.info("Chart stream closed by client")
            raise
        except Exception as e:
            logger.error(f"Chart stream error: {e}", exc_info=True)
            yield self._sse(ChartDataEvent(
                metric_id=metric.id,
                status="error",
                error=str(e),
            ))

        # Done
        yield self._sse(ChartStreamDoneEvent())

    async def stream_prediction_metadata(
        self,
        metric: Metric,
        user: AuthenticatedUser,
    ) -> AsyncGenerator[str, None]:
        """
        Stream prediction metadata as SSE events.

        Args:
            metric: Prediction metadata metric to query
            user: Authenticated user

        Yields:
            SSE formatted events
        """
        try:
            # Generate and execute query
            sql = self._generate_prediction_metadata_query(metric)
            result = await self._execute_query_direct(sql, user, timeout=120)

            if result:
                metadata = self._extract_metadata(result)
                yield self._sse(PredictionMetadataEvent(
                    metric_id=metric.id,
                    status="success",
                    metadata=metadata,
                ))
            else:
                yield self._sse(PredictionMetadataEvent(
                    metric_id=metric.id,
                    status="error",
                    error="Query returned no result",
                ))

        except (GeneratorExit, asyncio.CancelledError):
            logger.info("Prediction metadata stream closed by client")
            raise
        except Exception as e:
            logger.error(f"Prediction metadata stream error: {e}", exc_info=True)
            yield self._sse(PredictionMetadataEvent(
                metric_id=metric.id,
                status="error",
                error=str(e),
            ))

        # Done
        yield self._sse(ChartStreamDoneEvent())

    def _generate_prediction_metadata_query(self, metric: Metric) -> str:
        """Generate SQL query for prediction metadata"""
        params = metric.parameters or {}
        template = (metric.sql_query_template or "").upper()

        catalog = params.get("catalog", "")
        db_schema = params.get("db_schema", "")
        table_name = params.get("table_name", "")
        version = params.get("version", "")

        if template == "LSTM_PREDICTION_METADATA":
            query = f"""
                SELECT metadata
                FROM {catalog}.{db_schema}.{table_name}
                WHERE version = '{version}' AND model_type = 'lstm_ensemble'
            """
        else:
            # Standard prediction metadata (LightGBM)
            query = f"""
                SELECT metadata
                FROM {catalog}.{db_schema}."{table_name}"
                WHERE version = '{version}'
            """

        return self._format_query(query)

    def _extract_metadata(self, result: Dict[str, Any]) -> Any:
        """Extract metadata from query result"""
        rows = result.get("rows", [])
        if rows and rows[0]:
            return rows[0][0]
        return None

    def _calculate_prediction_days(
        self,
        start_dt: datetime,
        end_dt: datetime,
        prediction_days: Optional[int],
    ) -> int:
        """
        Calculate the number of prediction days to display.

        Logic:
        - If prediction_days is explicitly provided, use it (already validated 1-30)
        - If not provided, default to the number of historical days (capped at 30)

        Args:
            start_dt: Start date of historical range
            end_dt: End date of historical range
            prediction_days: Explicitly requested prediction days (or None)

        Returns:
            Number of prediction days (1-30)
        """
        MAX_PREDICTION_DAYS = 30

        if prediction_days is not None:
            return prediction_days

        # Calculate historical range in days (inclusive)
        historical_days = (end_dt - start_dt).days + 1
        return min(historical_days, MAX_PREDICTION_DAYS)

    def _generate_chart_query(
        self,
        metric: Metric,
        start_date: str,
        end_date: str,
        prediction_days: Optional[int] = None,
    ) -> str:
        """Generate SQL query for chart data based on metric parameters"""
        # Validate and sanitize date parameters to prevent SQL injection
        # Parse dates to ensure they are valid YYYY-MM-DD format
        try:
            start_dt = datetime.strptime(start_date, "%Y-%m-%d")
            end_dt = datetime.strptime(end_date, "%Y-%m-%d")
        except ValueError as e:
            raise ValueError(f"Invalid date format. Expected YYYY-MM-DD: {e}")

        # Use validated dates (re-format to ensure clean output)
        safe_start_date = start_dt.strftime("%Y-%m-%d")
        safe_end_date = end_dt.strftime("%Y-%m-%d")

        params = metric.parameters or {}
        template = metric.sql_query_template or ""

        # Get required parameters
        catalog = params.get("catalog", "")
        db_schema = params.get("db_schema", "")
        table_name = params.get("table_name", "")
        value_column = params.get("value_column", "")
        date_column = params.get("date_column", "")
        aggregation = params.get("aggregation", "SUM")
        where_clause = params.get("where_clause", "")
        time_resolution = params.get("time_resolution", "DAY")

        # Get prediction parameters
        prediction_table_name = params.get("prediction_table_name", "")
        prediction_value_column = params.get("prediction_value_column", value_column)
        prediction_date_column = params.get("prediction_date_column", date_column)

        # Generate time grouping clause
        time_grouping = self._get_time_grouping(date_column, time_resolution)

        # Base date filter (using validated dates)
        # Cast the date column to DATE to ensure proper comparison with timestamps
        date_filter = f"CAST(dp.{date_column} AS DATE) >= DATE '{safe_start_date}' AND CAST(dp.{date_column} AS DATE) <= DATE '{safe_end_date}'"
        base_where = f"{where_clause} AND {date_filter}" if where_clause else date_filter

        # Calculate dynamic prediction date range
        num_prediction_days = self._calculate_prediction_days(start_dt, end_dt, prediction_days)
        pred_start = (end_dt + timedelta(days=1)).strftime("%Y-%m-%d")
        pred_end = (end_dt + timedelta(days=num_prediction_days)).strftime("%Y-%m-%d")

        if prediction_table_name and template.upper() == "PREDICTION":
            # Query with predictions using FULL OUTER JOIN
            query = f"""
                WITH historical_data AS (
                    SELECT
                        CAST({time_grouping.replace(date_column, f'dp.{date_column}')} AS DATE) as date,
                        CAST({aggregation}(dp.{value_column}) AS DOUBLE) as historical_value
                    FROM {catalog}.{db_schema}.{table_name} dp
                    WHERE {base_where}
                    GROUP BY {time_grouping.replace(date_column, f'dp.{date_column}')}
                ),
                prediction_data AS (
                    SELECT
                        CAST({time_grouping.replace(date_column, f'pred.{prediction_date_column}')} AS DATE) as date,
                        CAST({aggregation}(pred.{prediction_value_column}) AS DOUBLE) as prediction_value
                    FROM {catalog}.{db_schema}.{prediction_table_name} pred
                    WHERE CAST(pred.{prediction_date_column} AS DATE) >= DATE '{pred_start}'
                      AND CAST(pred.{prediction_date_column} AS DATE) <= DATE '{pred_end}'
                    GROUP BY {time_grouping.replace(date_column, f'pred.{prediction_date_column}')}
                )
                SELECT
                    COALESCE(h.date, p.date) as date,
                    h.historical_value,
                    p.prediction_value
                FROM historical_data h
                FULL OUTER JOIN prediction_data p ON h.date = p.date
                ORDER BY COALESCE(h.date, p.date)
            """
        else:
            # Simple historical data query
            query = f"""
                SELECT
                    CAST({time_grouping.replace(date_column, f'dp.{date_column}')} AS DATE) as date,
                    CAST({aggregation}(dp.{value_column}) AS DOUBLE) as historical_value
                FROM {catalog}.{db_schema}.{table_name} dp
                WHERE {base_where}
                GROUP BY {time_grouping.replace(date_column, f'dp.{date_column}')}
                ORDER BY {time_grouping.replace(date_column, f'dp.{date_column}')}
            """

        return self._format_query(query)

    def _get_time_grouping(self, date_column: str, time_resolution: str) -> str:
        """Get SQL time grouping expression based on resolution"""
        resolution = time_resolution.upper()
        if resolution == TimeResolution.DAY.value:
            return f"DATE({date_column})"
        elif resolution == TimeResolution.WEEK.value:
            return f"DATE_TRUNC('week', {date_column})"
        elif resolution == TimeResolution.MONTH.value:
            return f"DATE_TRUNC('month', {date_column})"
        elif resolution == TimeResolution.YEAR.value:
            return f"DATE_TRUNC('year', {date_column})"
        else:
            return f"DATE({date_column})"

    def _format_chart_data(self, result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Format query result into chart data format"""
        rows = result.get("rows", [])
        columns = result.get("columns", [])

        if not rows:
            return []

        # Find column indices
        date_idx = next((i for i, col in enumerate(columns) if col[0] == "date"), 0)
        hist_idx = next((i for i, col in enumerate(columns) if col[0] == "historical_value"), 1)
        pred_idx = next((i for i, col in enumerate(columns) if col[0] == "prediction_value"), -1)

        data = []
        for row in rows:
            item = {
                "date": str(row[date_idx]) if date_idx < len(row) else None,
                "historical_value": row[hist_idx] if hist_idx < len(row) else 0,
            }
            if pred_idx >= 0 and pred_idx < len(row):
                item["prediction_value"] = row[pred_idx]
            data.append(item)

        return data

    async def _execute_query_direct(
        self,
        sql: str,
        user: AuthenticatedUser,
        timeout: int = 120,
    ) -> Optional[Dict[str, Any]]:
        """Execute query via NATS directly"""
        loop = asyncio.get_running_loop()
        result_future: asyncio.Future = loop.create_future()
        request_id = str(uuid.uuid4())
        subscription = None
        start_time = datetime.now(timezone.utc)

        logger.info(f"[NATS-CHART] Starting query request_id={request_id}")

        try:
            nats_client = self.nats_service.nats_client
            # Ensure NATS client is connected before getting connection
            await nats_client.connect()
            nc = nats_client.get_connection()
            logger.info(f"[NATS-CHART] request_id={request_id} NATS connection obtained, is_connected={nats_client.is_connected()}")

            callback_topic = nats_client.build_subject(
                f"foundation.events.data_product.response.query.{request_id}"
            )
            logger.info(f"[NATS-CHART] request_id={request_id} callback_topic={callback_topic}")

            async def on_response(msg):
                elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.info(f"[NATS-CHART] request_id={request_id} RESPONSE RECEIVED after {elapsed:.2f}s, data_size={len(msg.data)} bytes")
                try:
                    response_data = json.loads(msg.data.decode())
                    response = QueryResponse(**response_data)
                    logger.info(f"[NATS-CHART] request_id={request_id} response_status={response.status}, has_data={response.data is not None}")
                    if response.status == "success":
                        if response.data:
                            rows_count = len(response.data.get("rows", [])) if isinstance(response.data, dict) else 0
                            logger.info(f"[NATS-CHART] request_id={request_id} SUCCESS rows_count={rows_count}")
                        result_future.set_result(response.data)
                    else:
                        logger.warning(f"[NATS-CHART] request_id={request_id} FAILED error={response.error_message}")
                        result_future.set_result(None)
                except Exception as e:
                    logger.error(f"[NATS-CHART] request_id={request_id} Error parsing NATS response: {e}")
                    result_future.set_result(None)

            subscription = await nc.subscribe(callback_topic, cb=on_response)
            logger.info(f"[NATS-CHART] request_id={request_id} Subscribed to callback topic")

            # Extract Auth0 subject
            try:
                decoded = jwt.decode(user.access_token, options={"verify_signature": False})
                auth0_subject = decoded.get('sub', str(user.id))
            except Exception:
                auth0_subject = str(user.id)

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
            logger.info(f"[NATS-CHART] request_id={request_id} Publishing to request_topic={request_topic}")
            logger.info(f"[NATS-CHART] request_id={request_id} REQUEST BODY: {request_payload}")
            await nc.publish(request_topic, request_payload.encode())
            logger.info(f"[NATS-CHART] request_id={request_id} PUBLISHED, waiting for response (timeout={timeout}s)")

            try:
                result = await asyncio.wait_for(result_future, timeout=timeout)
                elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.info(f"[NATS-CHART] request_id={request_id} Query completed in {elapsed:.2f}s, has_result={result is not None}")
                return result
            except asyncio.TimeoutError:
                elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.error(f"[NATS-CHART] request_id={request_id} TIMEOUT after {elapsed:.2f}s (limit={timeout}s) - NO RESPONSE RECEIVED")
                return None

        except asyncio.CancelledError:
            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
            logger.info(f"[NATS-CHART] request_id={request_id} CANCELLED after {elapsed:.2f}s")
            raise
        except Exception as e:
            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
            logger.error(f"[NATS-CHART] request_id={request_id} ERROR after {elapsed:.2f}s: {e}", exc_info=True)
            return None
        finally:
            if subscription:
                try:
                    await subscription.unsubscribe()
                    logger.debug(f"[NATS-CHART] request_id={request_id} Unsubscribed from callback topic")
                except Exception as unsub_err:
                    logger.warning(f"[NATS-CHART] request_id={request_id} Failed to unsubscribe: {unsub_err}")

    def _format_query(self, query: str) -> str:
        """Format SQL query by normalizing whitespace"""
        query = re.sub(r'\s+', ' ', query)
        return query.strip()

    def _sse(self, event: Any) -> str:
        """Format event as SSE message"""
        return f"data: {event.model_dump_json()}\n\n"
