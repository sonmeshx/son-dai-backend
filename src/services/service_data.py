import logging
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Union

from dateutil.relativedelta import relativedelta
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_metric_value import MetricValue
from src.models.sql_metrics import (
    Aggregation,
    MetricBase,
    MetricPredictionMetadata,
    MetricType,
    TimeResolution,
)
from src.models.sql_task_registry import TaskResponse
from src.models.sql_users import AuthenticatedUser

from ..services.service_cache import CacheService
from ..sources.foundation import FoundationService
from ..sources.nats import NATSService, QueryResponse

logger = logging.getLogger(__name__)


class FilterOperator(str, Enum):
    """Operators available for filtering data"""

    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    GREATER_THAN = "greater_than"
    GREATER_THAN_EQUALS = "greater_than_equals"
    LESS_THAN = "less_than"
    LESS_THAN_EQUALS = "less_than_equals"
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    IN = "in"
    NOT_IN = "not_in"
    IS_NULL = "is_null"
    IS_NOT_NULL = "is_not_null"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"


class Filter(BaseModel):
    """Filter configuration for a tile metric"""

    operator: FilterOperator = FilterOperator.EQUALS

    value: Any

    model_config = {
        "populate_by_name": True,
    }


def get_date_filter(
    time_resolution: TimeResolution, date: datetime, date_column: str
) -> str:
    """Generate date filter based on time resolution"""
    if time_resolution == TimeResolution.DAY:
        return f"DATE({date_column}) = DATE '{date.date()}'"
    elif time_resolution == TimeResolution.WEEK:
        return (
            f"DATE_TRUNC('week', {date_column}) = "
            f"DATE_TRUNC('week', DATE '{date.date()}')"
        )
    elif time_resolution == TimeResolution.MONTH:
        return (
            f"DATE_TRUNC('month', {date_column}) = "
            f"DATE_TRUNC('month', DATE '{date.date()}')"
        )
    raise ValueError(f"Unsupported time resolution: {time_resolution}")


class DataQueryService:
    """Service for handling data queries and caching"""

    def __init__(
        self,
        session: AsyncSession,
        query_service: Union[FoundationService, NATSService],
    ):
        self.session = session
        self.query_service = query_service
        self.cache_service = CacheService(session)

    async def query(
        self,
        user: AuthenticatedUser,
        sql_query: str,
    ) -> TaskResponse:
        """Query the data"""
        if isinstance(self.query_service, NATSService):
            callback = self._create_data_callback(sql_query)
            return await self.query_service.execute_query_task(
                user,
                sql_query,
                callback,
            )
        else:
            return await self.query_service.execute_query_task(
                user,
                sql_query,
            )

    def _create_data_callback(self, sql_query: str):
        """Create a callback function to parse query results and extract the value"""

        def parse_value_callback(response: QueryResponse):
            """Parse the query response and extract the value"""
            logger.info(f"Received response for {sql_query}: {response.status}")
            logger.info(f"Response data: {response.data}")
            return response.data

        return parse_value_callback

    def _create_value_parsing_callback(self, table_name: str):
        """Create a callback function to parse query results and extract the value"""

        def parse_value_callback(response: QueryResponse):
            """Parse the query response and extract the value"""
            logger.info(f"Received response for {table_name}: {response.status}")
            logger.info(f"Response data: {response.data}")

            if response.status != "success":
                raise ValueError(
                    f"Query failed for {table_name}: {response.error_message}"
                )

            if not response.data:
                raise ValueError(f"No data returned for {table_name}")

            # Extract the value from the query result
            if not isinstance(response.data, dict) or "rows" not in response.data:
                raise ValueError(
                    f"Invalid data format for {table_name}: {response.data}"
                )

            rows = response.data["rows"]
            if not isinstance(rows, list) or len(rows) == 0:
                raise ValueError(f"No rows in result for {table_name}: {rows}")

            first_row = rows[0]
            if not isinstance(first_row, list) or len(first_row) == 0:
                raise ValueError(f"Empty row in result for {table_name}: {first_row}")

            value = first_row[0]

            # Create MetricValue object with the parsed value
            logger.info(f"Successfully parsed value {value} for {table_name}")
            return MetricValue(value=value)

        return parse_value_callback

    # TODO: rename: get_latest_date_for_product
    async def _get_latest_date_for_tile(
        self,
        user: AuthenticatedUser,
        catalog: str,
        db_schema: str,  # iceberg
        table_name: str,  # foundation
        date_column: str,
        hide_future: bool = False,
    ) -> datetime:
        """
        Get the latest date available for a tile's data source.
        If hide_future is True, returns the latest date that is <= today.
        Otherwise returns the latest date in the data source.

        Args:
            tile: The tile to get the latest date for
            hide_future: Whether to hide future dates

        Returns:
            The latest date available in the data source
        """
        # Build the query to get the latest date
        # TODO use a better query builder
        if hide_future:
            # When hiding future dates, get the latest date that is <= today
            today_str = datetime.now(UTC).strftime("%Y-%m-%d")
            query = f"""
                SELECT MAX(CAST(\"{date_column}\" AS DATE)) as max_date
                FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
                WHERE CAST(\"{date_column}\" AS DATE) <= DATE '{today_str}'
                """
        else:
            # When showing all dates, get the absolute latest date
            query = f"""
                SELECT MAX(CAST(\"{date_column}\" AS DATE)) as max_date
                FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
                """

        # Execute the query
        results = await self.query_service.execute_query(user, query)

        if results and len(results) > 0:
            # TODO: create a function to parse the dates?
            max_date = results[0].get("max_date")
            if max_date is not None:
                # Handle different date formats from Trino
                if isinstance(max_date, str):
                    try:
                        return datetime.fromisoformat(
                            max_date.replace(" ", "T")
                        ).replace(tzinfo=UTC)
                    except ValueError:
                        try:
                            return datetime.strptime(max_date, "%Y-%m-%d").replace(
                                tzinfo=UTC
                            )
                        except ValueError:
                            logger.warning(f"Could not parse date string: {max_date}")
                elif isinstance(max_date, datetime):
                    return (
                        max_date.replace(tzinfo=UTC)
                        if max_date.tzinfo is None
                        else max_date
                    )
                elif isinstance(max_date, date):
                    return datetime.combine(max_date, datetime.min.time(), tzinfo=UTC)
        raise ValueError(f"No date found for {table_name}")
        # Fallback to yesterday if no date found
        return (datetime.now(UTC) - timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )

    async def _calculate_moving_average(
        self,
        user: AuthenticatedUser,
        window_size: int,
        current_date: datetime,
        filters: Dict[str, Any],
        daily_aggregation: str,
        catalog: str,
        db_schema: str,
        table_name: str,
        value_column: str,
        date_column: str,
    ) -> TaskResponse:
        """
        Calculate a moving average for a table
        """
        if window_size <= 0:
            raise ValueError(
                f"Invalid window_size {window_size} for moving average. Must be > 0."
            )

        # The window ends the day *before* the current_date
        end_date = current_date - timedelta(days=1)
        start_date = end_date - timedelta(days=window_size - 1)

        # Build filter clause
        filter_conditions = [
            f'CAST("{date_column}" AS DATE) BETWEEN '
            f"DATE '{start_date.strftime('%Y-%m-%d')}' AND "
            f"DATE '{end_date.strftime('%Y-%m-%d')}'"
        ]
        if filters:
            for key, value in filters.items():
                escaped_value = str(value).replace("'", "''")
                filter_conditions.append(f"\"{key}\" = '{escaped_value}'")
        filter_clause = " AND ".join(filter_conditions)

        # Construct the query to get daily aggregates and average them
        query = f"""
        SELECT CAST(AVG(daily_value) AS DOUBLE) as moving_average
        FROM (
            SELECT
                CAST({daily_aggregation}(\"{value_column}\") AS DOUBLE) as daily_value
            FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
            WHERE {filter_clause}
            GROUP BY CAST(\"{date_column}\" AS DATE)
        ) daily_aggregates
        """
        # TODO: execute task async
        if isinstance(self.query_service, NATSService):
            callback = self._create_value_parsing_callback(table_name)
            return await self.query_service.execute_query_task(user, query, callback)
        else:
            return await self.query_service.execute_query_task(user, query)
        # TODO: execute task
        # if (
        #     results
        #     and len(results) > 0
        #     and results[0].get("moving_average") is not None
        # ):
        #     return float(results[0].get("moving_average"))
        # raise ValueError(
        #     f"Moving average query returned no results: {results} for query {query}"
        # )

    async def get_metric_value(
        self,
        user: AuthenticatedUser,
        metric_name: str,
        metric_type: MetricType,
        catalog: str,
        db_schema: str,
        table_name: str,
        date_column: str,
        value_column: str,
        aggregation: str,
        end_date: datetime,
        metric: MetricBase,
        time_resolution: TimeResolution,
        filters: Dict[str, Any] = {},
    ) -> TaskResponse:
        """
        Calculate a single reference metric value defined on a tile.

        Args:
            ref_metric: The reference metric configuration
            current_date: The current date (effective_date for the main metric)
        Returns:
            The calculated reference value
        """
        logger.debug(
            f"get_metric_value called - metric '{metric_name}', "
            f"type '{metric_type}', date '{end_date.isoformat()}'"
        )
        # MetricValue(
        #             name=metric.name,
        #             type=metric.type,
        #             value=value,
        #         )

        # TODO: can be done based on params info
        if metric_type == MetricType.VALUE:
            # Current value of the metric
            return await self._get_aggregated_value(
                user=user,
                table_name=table_name,
                catalog=catalog,
                db_schema=db_schema,
                date_column=date_column,
                value_column=value_column,
                aggregation=aggregation,
                filters=filters,
                time_resolution=time_resolution,
                date=end_date,
            )

        # TODO: return directly?
        if metric_type == MetricType.TARGET:
            # Target value of the metric - static value
            if metric.params_target is None:
                raise ValueError(f"Target metric {metric_name} has no target value")
            # For target metrics, we need to return a task ID, but targets are static
            # We'll create a simple task that returns the target value
            target_value = float(metric.params_target.value)
            # Create a simple query that returns the target value
            query = f"SELECT {target_value} as value"
            if isinstance(self.query_service, NATSService):
                callback = self._create_value_parsing_callback("target_metric")
                return await self.query_service.execute_query_task(
                    user, query, callback
                )
            else:
                return await self.query_service.execute_query_task(user, query)

        if metric_type == MetricType.PREVIOUS_DAY:
            historical_date = end_date - relativedelta(days=1)
            return await self._get_aggregated_value(
                user=user,
                table_name=table_name,
                catalog=catalog,
                db_schema=db_schema,
                date_column=date_column,
                value_column=value_column,
                aggregation=aggregation,
                filters=filters,
                time_resolution=time_resolution,
                date=historical_date,
            )

        if metric_type == MetricType.PREVIOUS_WEEK:
            historical_date = end_date - relativedelta(weeks=1)
            return await self._get_aggregated_value(
                user=user,
                table_name=table_name,
                catalog=catalog,
                db_schema=db_schema,
                date_column=date_column,
                value_column=value_column,
                aggregation=aggregation,
                filters=filters,
                time_resolution=time_resolution,
                date=historical_date,
            )

        if metric_type == MetricType.PREVIOUS_MONTH:
            historical_date = end_date - relativedelta(months=1)
            return await self._get_aggregated_value(
                user=user,
                table_name=table_name,
                catalog=catalog,
                db_schema=db_schema,
                date_column=date_column,
                value_column=value_column,
                aggregation=aggregation,
                filters=filters,
                time_resolution=time_resolution,
                date=historical_date,
            )

        if metric_type == MetricType.MOVING_AVERAGE:
            if metric.params_moving_average is None:
                raise ValueError(
                    f"Moving average metric {metric_name} has no window size"
                )
            return await self._calculate_moving_average(
                user=user,
                window_size=metric.params_moving_average.window_size,
                current_date=end_date,
                filters=filters,
                daily_aggregation=aggregation,
                catalog=catalog,
                db_schema=db_schema,
                table_name=table_name,
                value_column=value_column,
                date_column=date_column,
            )

        if metric_type == MetricType.PREDICTION:
            if metric.params_prediction is None:
                raise ValueError(
                    f"Prediction metric {metric_name} has no prediction table params"
                )
            pred_table = metric.params_prediction.prediction_table_name
            pred_date_col = metric.params_prediction.prediction_date_column
            pred_value_col = metric.params_prediction.prediction_value_column
            # Calculate prediction date: effective_date + 1 day
            prediction_date = end_date + timedelta(days=1)

            return await self._get_aggregated_value(
                user=user,
                table_name=pred_table,
                date_column=pred_date_col,
                value_column=pred_value_col,
                time_resolution=TimeResolution.DAY,
                aggregation=Aggregation.SUM,  # Assume predictions are pre-aggregated
                catalog=catalog,
                db_schema=db_schema,
                filters={},  # Assume no extra filters needed
                date=prediction_date,
            )

        raise ValueError(f"Unsupported metric type: {metric_type}")

    async def get_prediction_metadata(
        self,
        user: AuthenticatedUser,
        catalog: str,
        db_schema: str,
        metadata_table: str,
        prediction_value_col: str,
    ) -> MetricPredictionMetadata:
        # TODO: where the mess is this?
        # Query to get the latest metadata record for the prediction value column
        metadata_query = f"""
            SELECT metadata, created_at
            FROM "{catalog}"."{db_schema}"."{metadata_table}"
            WHERE metadata LIKE '%"target_column": "{prediction_value_col}"%'
            ORDER BY created_at DESC
            LIMIT 1
            """
        metadata_results = await self.query_service.execute_query(user, metadata_query)

        if (
            metadata_results
            and len(metadata_results) > 0
            and metadata_results[0].get("metadata") is not None
            and metadata_results[0].get("created_at") is not None
        ):
            return MetricPredictionMetadata(
                metadata=metadata_results[0].get("metadata"),
                created_at=metadata_results[0].get("created_at"),
            )
        raise ValueError(f"No prediction metadata found for {prediction_value_col}")

    async def get_populated_tile_data(
        self,
        user: AuthenticatedUser,
        metrics: List[MetricBase],
        days_prediction: int = 10,
        hide_future: bool = False,
    ):
        """Fetches the main value and calculates all reference metrics."""
        # TODO

        metric = metrics[0]

        # TODO: expose function
        # Get the latest date for this metric
        if not all([
            metric.catalog,
            metric.db_schema,
            metric.table_name,
            metric.date_column,
        ]):
            raise ValueError(
                f"Metric {metric.name} is missing required fields: catalog, db_schema, table_name, or date_column"
            )

        end_date = await self._get_latest_date_for_tile(
            user=user,
            catalog=metric.catalog,
            db_schema=metric.db_schema,
            table_name=metric.table_name,
            date_column=metric.date_column,
            hide_future=hide_future,
        )
        logger.info(f"Using enddate: {end_date.isoformat()} for metric {metric.name}")

        # Fetch Main Value
        # value = await self._get_aggregated_value(
        #     metric.table_name,
        #     metric.catalog,
        #     metric.db_schema,
        #     metric.date_column,
        #     metric.value_column,
        #     metric.aggregation,
        #     metric.filters,
        #     metric.time_resolution,
        #     end_date,
        # )

        quality_score = await self.get_quality_score(
            user=user,
            catalog=metric.catalog,
            db_schema=metric.db_schema,
            table_name=metric.table_name,
            quality_table_suffix=metric.quality_table_suffix or "_validations",
        )

        # Calculate Reference Metrics
        values = []
        prediction_metadata = None

        for metric in metrics:
            # Validate required fields for each metric
            if not all([
                metric.catalog,
                metric.db_schema,
                metric.table_name,
                metric.date_column,
                metric.value_column,
            ]):
                raise ValueError(f"Metric {metric.name} is missing required fields")

            if metric.aggregation is None or metric.time_resolution is None:
                raise ValueError(
                    f"Metric {metric.name} is missing aggregation or time_resolution"
                )

            value = await self.get_metric_value(
                user=user,
                metric_name=metric.name,
                metric_type=metric.type,
                catalog=metric.catalog,
                db_schema=metric.db_schema,
                table_name=metric.table_name,
                date_column=metric.date_column,
                value_column=metric.value_column,
                aggregation=metric.aggregation.value
                if isinstance(metric.aggregation, Aggregation)
                else metric.aggregation,
                end_date=end_date,
                metric=metric,
                time_resolution=metric.time_resolution,
                filters=metric.filters or {},
            )
            values.append(
                MetricValue(
                    name=metric.name,
                    type=metric.type,
                    value=value,
                )
            )

            # TODO: expose function? how to do this?
            # Fetch metadata if this is a prediction metric with metadata_table
            if metric.type == MetricType.PREDICTION:
                if metric.params_prediction is None:
                    raise ValueError(
                        f"Prediction metric {metric.name} has no "
                        f"prediction table params"
                    )
                prediction_metadata = await self.get_prediction_metadata(
                    user=user,
                    catalog=metric.catalog,
                    db_schema=metric.db_schema,
                    metadata_table=metric.params_prediction.metadata_table,
                    prediction_value_col=(
                        metric.params_prediction.prediction_value_column
                    ),
                )

            # # Construct PopulatedTileData
            # populated_data = PopulatedDashboardTile(
            #     value=value,
            #     quality_score=quality_score,
            #     reference_values=reference_values,
            #     error=None,
            #     effective_date=end_date,
            #     metadata={"prediction_metadata": prediction_metadata}
            #     if prediction_metadata
            #     else {},
            # )
            return (
                quality_score,
                values,
                prediction_metadata,
            )
        return None

    async def _get_aggregated_value(
        self,
        user: AuthenticatedUser,
        table_name: str,
        catalog: str,
        db_schema: str,
        date_column: str,
        value_column: str,
        aggregation: str,
        filters: Dict[str, Any],
        time_resolution: TimeResolution,
        date: datetime,
    ) -> TaskResponse:
        """
        Get an aggregated value for a specific date based on the tile configuration

        Args:
            date: The date to get the value for

        Returns:
            TaskResponse with task ID for async query execution
        """
        logger.debug(
            f"_get_aggregated_value called for table '{table_name}', "
            f"date '{date.isoformat()}'"
        )
        date_filter = get_date_filter(time_resolution, date, date_column)
        logger.info(f"get_aggregated_value {catalog}.{db_schema}.{table_name}")

        # Execute query and return task ID
        return await self._execute_value_query(
            user,
            catalog,
            db_schema,
            table_name,
            date_filter,
            value_column,
            aggregation,
            filters,
        )

    def _build_filter_condition(
        self, column: str, filter_obj: Union[Dict[str, Any], str, Filter]
    ) -> str:
        """
        Build a SQL filter condition from a filter object.

        Args:
            column: The column name to filter on
            filter_obj: The filter object containing operator and value, or a raw string

        Returns:
            A SQL condition string

        Raises:
            ValueError: If the filter operator is not supported or values are invalid
        """
        # TODO: replace all this with a query builder
        try:
            # Handle different input types
            operator: str
            value: Any
            if isinstance(filter_obj, str):
                # If it's just a string, treat it as an equals filter
                operator = "="
                value = filter_obj
            elif hasattr(filter_obj, "operator") and hasattr(filter_obj, "value"):
                # It's a Filter object (Pydantic model)
                operator = filter_obj.operator
                value = filter_obj.value
                # Convert enum to string if needed
                if hasattr(operator, "value"):
                    operator = operator.value
            elif isinstance(filter_obj, dict):
                # It's a dictionary
                operator = str(filter_obj.get("operator", "="))
                value = filter_obj.get("value")
                # Ensure operator is a string
                if not operator or operator == "None":
                    operator = "="
                # Ensure value is not None for non-null operators
                if value is None and operator not in ["is null", "is not null"]:
                    raise ValueError(
                        "Filter value cannot be None for non-null operators"
                    )
            else:
                # Fallback: treat as equals filter with the object as value
                operator = "="
                value = str(filter_obj)

            # Validate operator
            if not isinstance(operator, str):
                raise ValueError(f"Invalid operator type: {type(operator)}")

            # Convert operator to lowercase for comparison and map enum values
            operator = str(operator).lower()

            # Map FilterOperator enum values to SQL operators
            operator_mapping = {
                "equals": "=",
                "not_equals": "!=",
                "greater_than": ">",
                "greater_than_equals": ">=",
                "less_than": "<",
                "less_than_equals": "<=",
                "contains": "like",
                "not_contains": "not like",
                "in": "in",
                "not_in": "not in",
                "is_null": "is null",
                "is_not_null": "is not null",
                "starts_with": "like",
                "ends_with": "like",
            }

            # Map operator if it's an enum value
            if operator in operator_mapping:
                operator = operator_mapping[operator]

            # Validate operator against allowed values
            valid_operators = {
                "=",
                "!=",
                ">",
                ">=",
                "<",
                "<=",
                "like",
                "not like",
                "in",
                "not in",
                "is null",
                "is not null",
            }
            if operator not in valid_operators:
                raise ValueError(f"Unsupported filter operator: {operator}")

            # Handle NULL checks
            if value is None:
                if operator not in ["is null", "is not null"]:
                    raise ValueError(
                        "NULL value can only be used with IS NULL or "
                        "IS NOT NULL operators"
                    )
                return (
                    f'"{column}" IS NULL'
                    if operator == "is null"
                    else f'"{column}" IS NOT NULL'
                )

            # Handle special LIKE patterns for starts_with and ends_with
            original_operator = None
            if hasattr(filter_obj, "operator") and hasattr(
                filter_obj.operator, "value"
            ):
                original_operator = filter_obj.operator.value
            elif isinstance(filter_obj, dict):
                original_operator = filter_obj.get("operator", "").lower()

            if original_operator == "starts_with" and isinstance(value, str):
                value = f"{value}%"
            elif original_operator == "ends_with" and isinstance(value, str):
                value = f"%{value}"
            elif original_operator in ["contains", "not_contains"] and isinstance(
                value, str
            ):
                value = f"%{value}%"

            # Handle different value types
            if isinstance(value, str):
                # Check string length limit (e.g., 1000 characters)
                if len(value) > 1000:
                    raise ValueError(
                        "String value exceeds maximum length of 1000 characters"
                    )
                # Escape single quotes
                escaped_value = value.replace("'", "''")
                value_str = f"'{escaped_value}'"
            elif isinstance(value, (int, float)):
                # For numeric values, try to convert to float first to handle both
                try:
                    value_str = str(float(value))
                except (ValueError, TypeError):
                    # If conversion fails, treat as string
                    escaped_value = str(value).replace("'", "''")
                    value_str = f"'{escaped_value}'"
            elif isinstance(value, bool):
                value_str = str(value).lower()
            elif isinstance(value, list):
                # Check list size limit (e.g., 100 items)
                if len(value) > 100:
                    raise ValueError("List value exceeds maximum size of 100 items")

                # For IN/NOT IN operators, handle each value in the list
                if operator in ["in", "not in"]:
                    values = []
                    for v in value:
                        if isinstance(v, (int, float)):
                            try:
                                values.append(str(float(v)))
                            except (ValueError, TypeError):
                                values.append(f"""'{str(v).replace("'", "''")}'""")
                        elif isinstance(v, str):
                            # Check string length limit for each item
                            if len(v) > 1000:
                                raise ValueError(
                                    "String value in list exceeds maximum length "
                                    "of 1000 characters"
                                )
                            values.append(f"""'{str(v).replace("'", "''")}'""")
                        elif isinstance(v, bool):
                            values.append(str(v).lower())
                        else:
                            values.append(f"""'{str(v).replace("'", "''")}'""")
                    values_str = ", ".join(values)
                    return (
                        f'"{column}" {"IN" if operator == "in" else "NOT IN"} '
                        f"({values_str})"
                    )
                else:
                    # For non-IN operators with list, join with commas and treat
                    escaped_value = ", ".join(str(v).replace("'", "''") for v in value)
                    value_str = f"'{escaped_value}'"
            else:
                # For any other type, convert to string and escape
                escaped_value = str(value).replace("'", "''")
                value_str = f"'{escaped_value}'"

            # Build condition based on operator
            if operator == "=":
                return f'"{column}" = {value_str}'
            elif operator == "!=":
                return f'"{column}" != {value_str}'
            elif operator == ">":
                return f'"{column}" > {value_str}'
            elif operator == ">=":
                return f'"{column}" >= {value_str}'
            elif operator == "<":
                return f'"{column}" < {value_str}'
            elif operator == "<=":
                return f'"{column}" <= {value_str}'
            elif operator == "like":
                return f'"{column}" LIKE {value_str}'
            elif operator == "not like":
                return f'"{column}" NOT LIKE {value_str}'
            else:
                raise ValueError(f"Unsupported filter operator: {operator}")

        except Exception as e:
            logger.error(f"Error building filter condition for column {column}: {e}")
            raise ValueError(f"Error building filter condition: {str(e)}")

    async def _execute_value_query(
        self,
        user: AuthenticatedUser,
        catalog: str,
        db_schema: str,
        table_name: str,
        date_filter: str,
        value_column: str,
        aggregation: str,
        filters: Dict[str, Union[Filter, Dict[str, Any], str]],  # TODO: this is a mess.
    ) -> TaskResponse:
        """
        Execute a query to get an aggregated value

        Args:
            catalog: The catalog name (e.g., 'iceberg')
            db_schema: The database schema name
            table_name: The table name
            date_filter: The date filter condition
            value_column: The column to aggregate
            aggregation: The aggregation function (e.g., 'sum', 'avg')
            filters: Dictionary mapping column names to Filter objects

        Returns:
            Task ID for the async query execution
        """
        # TODO simplify this query
        # Build filter conditions
        filter_conditions = [date_filter]

        # Add additional filters
        for column, filter_obj in filters.items():
            try:
                condition = self._build_filter_condition(column, filter_obj)
                filter_conditions.append(condition)
            except ValueError as e:
                logger.error(f"Error building filter condition: {e}")
                continue

        # Combine all filters
        where_clause = " AND ".join(filter_conditions)

        # TODO: This can be a template for a query builder
        # Build the query
        query = f"""
            SELECT CAST({aggregation}({value_column}) AS DOUBLE) as value
            FROM {catalog}.{db_schema}."{table_name}"
            WHERE {where_clause}
            """

        # Use callback for NATS service to parse the value
        # TODO: this can be removed as we use nats only from now on
        if isinstance(self.query_service, NATSService):
            callback = self._create_value_parsing_callback(table_name)
            return await self.query_service.execute_query_task(user, query, callback)
        else:
            return await self.query_service.execute_query_task(user, query)

    async def get_quality_score(
        self,
        user: AuthenticatedUser,
        catalog: str,
        db_schema: str,
        table_name: str,
        quality_table_suffix: str = "_validations",
    ) -> float:
        """
        Get the quality score for a table

        Args:
            catalog: The catalog name (e.g., 'iceberg')
            db_schema: The database schema name
            table_name: The table name
            quality_table_suffix: The suffix for the quality table name

        Returns:
            The quality score as a float between 0 and 100, or None if not available
        """
        # TODO: convert to query builder
        # Build the quality query - only use the latest regardless of date
        # This avoids running the quality query for every date we're querying
        quality_table = f"_{table_name}{quality_table_suffix}"
        query = f"""
        SELECT CAST(success_percent AS DOUBLE) as quality_score
        FROM {catalog}.{db_schema}.{quality_table}
        WHERE created_at = (
            SELECT MAX(created_at)
            FROM {catalog}.{db_schema}.{quality_table}
        )
        """

        # Execute the query
        results = await self.query_service.execute_query(user, query)

        if not results:
            raise ValueError(f"No quality score found for {quality_table}")

        # Get the quality score from the first result
        quality_score = results[0].get("quality_score")
        if quality_score is None:
            raise ValueError(f"Quality score is None for {quality_table}")

        return float(quality_score)
