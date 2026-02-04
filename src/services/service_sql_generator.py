"""SQL Query Generator Service

Ports the frontend SQL generation logic to Python for server-side
query generation in tile streaming.
"""

import re
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, Optional


class StartDateType(str, Enum):
    """Start date types for date range queries"""
    TODAY = "TODAY"
    SEVEN_DAY_AGO = "7_DAY_AGO"
    FIFTEEN_DAY_AGO = "15_DAY_AGO"
    THIRTY_DAY_AGO = "30_DAY_AGO"
    THIS_WEEK = "THIS_WEEK"
    THIS_MONTH = "THIS_MONTH"


class TimeResolution(str, Enum):
    """Time resolution for date grouping"""
    DAY = "DAY"
    WEEK = "WEEK"
    MONTH = "MONTH"
    YEAR = "YEAR"


class QueryTemplate(str, Enum):
    """Query template types"""
    AGGREGATED_VALUE = "AGGREGATED_VALUE"
    PREDICTION = "PREDICTION"
    PREDICTION_METADATA = "PREDICTION_METADATA"
    LSTM_PREDICTION_METADATA = "LSTM_PREDICTION_METADATA"
    DATA_HEALTH_CHECK = "DATA_HEALTH_CHECK"
    LAST_DATE_ONLY = "LAST_DATE_ONLY"  # Lightweight query to get just the last date


class SQLQueryGenerator:
    """Service for generating SQL queries from templates and parameters"""

    def generate_query(
        self,
        template_type: str,
        parameters: Dict[str, Any],
        date: Optional[datetime] = None
    ) -> str:
        """
        Generate SQL query based on template type and parameters.

        Args:
            template_type: The SQL query template type
            parameters: Parameters for the query
            date: Reference date for date calculations (defaults to now)

        Returns:
            Generated SQL query string
        """
        if date is None:
            date = datetime.now(timezone.utc)

        template_type_upper = template_type.upper()

        if template_type_upper == QueryTemplate.AGGREGATED_VALUE.value:
            return self.generate_aggregated_value_query(parameters, date)
        elif template_type_upper == QueryTemplate.DATA_HEALTH_CHECK.value:
            return self.generate_data_health_check_query(parameters)
        elif template_type_upper == QueryTemplate.LAST_DATE_ONLY.value:
            return self.generate_last_date_only_query(parameters)
        elif template_type_upper == QueryTemplate.PREDICTION_METADATA.value:
            return self.generate_prediction_metadata_query(parameters)
        elif template_type_upper == QueryTemplate.LSTM_PREDICTION_METADATA.value:
            return self.generate_lstm_prediction_metadata_query(parameters)
        elif template_type_upper == QueryTemplate.PREDICTION.value:
            return self.generate_prediction_query(parameters, date)
        else:
            # For unknown templates, use generic template population
            return self._populate_template(template_type, parameters)

    def generate_aggregated_value_query(
        self,
        params: Dict[str, Any],
        date: datetime
    ) -> str:
        """
        Generate SQL query for aggregated value metrics.

        Args:
            params: Query parameters including catalog, db_schema, table_name, etc.
            date: Reference date for date calculations

        Returns:
            Generated SQL query string
        """
        # Validate required parameters
        self._validate_aggregated_params(params)

        # Determine date filter clause based on start_date type
        start_date = params.get("start_date", "TODAY")

        if start_date == StartDateType.TODAY.value:
            # For single day queries, use time resolution clause
            date_filter_clause = self._get_time_resolution_clause(params, date)
        else:
            # For trend queries (7-day, 15-day, 30-day, etc.), use date range clause
            date_filter_clause = self._get_date_range_clause(params, date)

        # Build the base WHERE clause
        where_clause = params.get("where_clause", "")
        if where_clause:
            base_where_clause = f"{where_clause} AND {date_filter_clause}"
        else:
            base_where_clause = date_filter_clause

        # Build the query
        aggregation = params["aggregation"]
        value_column = params["value_column"]
        catalog = params["catalog"]
        db_schema = params["db_schema"]
        table_name = params["table_name"]

        # Used for REFERENCE metrics with date filtering (7_DAY_AGO, 30_DAY_AGO, etc.)
        query = f"""
            SELECT CAST({aggregation}({value_column}) AS DOUBLE) as value
            FROM {catalog}.{db_schema}.{table_name}
            WHERE {base_where_clause}
        """

        return self._format_query(query)

    def generate_data_health_check_query(self, params: Dict[str, Any]) -> str:
        """
        Generate SQL query for data health check.

        This query fetches the most recent value and date to determine
        data freshness and availability.

        Args:
            params: Query parameters

        Returns:
            Generated SQL query string
        """
        # Validate required parameters
        self._validate_aggregated_params(params)

        # Use only the base where_clause without any date filtering
        where_clause = params.get("where_clause", "")
        base_where_clause = where_clause if where_clause else "1=1"

        aggregation = params["aggregation"]
        value_column = params["value_column"]
        date_column = params["date_column"]
        catalog = params["catalog"]
        db_schema = params["db_schema"]
        table_name = params["table_name"]

        query = f"""
            SELECT
                CAST({aggregation}({value_column}) AS DOUBLE) as value,
                CAST({date_column} AS DATE) as last_date
            FROM {catalog}.{db_schema}.{table_name}
            WHERE {base_where_clause}
            GROUP BY CAST({date_column} AS DATE)
            ORDER BY CAST({date_column} AS DATE) DESC
            LIMIT 1
        """

        return self._format_query(query)

    def generate_last_date_only_query(self, params: Dict[str, Any]) -> str:
        """
        Generate lightweight SQL query to fetch only the last date.

        This is used when cache misses to quickly get the effective_date
        before running consolidated queries. Much faster than DATA_HEALTH_CHECK
        since it doesn't aggregate values.

        Args:
            params: Query parameters

        Returns:
            Generated SQL query string
        """
        # Validate required parameters
        required_fields = ["catalog", "db_schema", "table_name", "date_column"]
        missing = [f for f in required_fields if not params.get(f)]
        if missing:
            raise ValueError(f"Missing required parameters for LAST_DATE_ONLY: {', '.join(missing)}")

        date_column = params["date_column"]
        catalog = params["catalog"]
        db_schema = params["db_schema"]
        table_name = params["table_name"]
        where_clause = params.get("where_clause", "")

        base_where_clause = where_clause if where_clause else "1=1"

        query = f"""
            SELECT MAX({date_column}) as last_date
            FROM {catalog}.{db_schema}.{table_name}
            WHERE {base_where_clause}
        """

        return self._format_query(query)

    def generate_prediction_metadata_query(self, params: Dict[str, Any]) -> str:
        """
        Generate SQL query for prediction metadata (LightGBM models).

        Args:
            params: Query parameters including catalog, db_schema, table_name, version

        Returns:
            Generated SQL query string
        """
        catalog = params.get("catalog", "")
        db_schema = params.get("db_schema", "")
        table_name = params.get("table_name", "")
        version = params.get("version", "")

        query = f"""
            SELECT metadata
            FROM {catalog}.{db_schema}."{table_name}"
            WHERE version = '{version}'
        """

        return self._format_query(query)

    def generate_lstm_prediction_metadata_query(self, params: Dict[str, Any]) -> str:
        """
        Generate SQL query for LSTM ensemble prediction metadata.

        Args:
            params: Query parameters including catalog, db_schema, table_name, version

        Returns:
            Generated SQL query string
        """
        catalog = params.get("catalog", "")
        db_schema = params.get("db_schema", "")
        table_name = params.get("table_name", "")
        version = params.get("version", "")

        query = f"""
            SELECT metadata
            FROM {catalog}.{db_schema}.{table_name}
            WHERE version = '{version}' AND model_type = 'lstm_ensemble'
        """

        return self._format_query(query)

    def generate_prediction_query(
        self,
        params: Dict[str, Any],
        date: datetime
    ) -> str:
        """
        Generate SQL query for prediction metrics (next day prediction value).

        For tile predictions, we query the prediction table for the day AFTER
        the effective_date (which is the last_date from VALUE metric).
        This gives us the "next day" predicted value.

        Args:
            params: Query parameters including prediction table info
            date: Reference date (effective_date from VALUE metric)

        Returns:
            Generated SQL query string
        """
        catalog = params.get("catalog", "")
        db_schema = params.get("db_schema", "")
        # Support both prediction-specific params and standard params (fallback)
        # Note: We don't fallback where_clause because it may contain column references
        # that are incompatible with the prediction table
        prediction_table_name = params.get("prediction_table_name") or params.get("table_name", "")
        prediction_value_column = params.get("prediction_value_column") or params.get("value_column", "")
        prediction_date_column = params.get("prediction_date_column") or params.get("date_column", "")
        prediction_where_clause = params.get("prediction_where_clause", "")
        aggregation = params.get("aggregation", "SUM")
        time_resolution = params.get("time_resolution", "DAY")

        # Query the NEXT day after effective_date (from VALUE metric's last_date)
        # The tile shows: actual value for date X, and predicted value for date X+1 (tomorrow's forecast)
        next_day = date + timedelta(days=1)
        target_date_str = next_day.strftime("%Y-%m-%d")

        # Build date filter based on time resolution
        time_resolution_upper = time_resolution.upper()
        if time_resolution_upper == TimeResolution.DAY.value:
            date_filter = f"DATE({prediction_date_column}) = DATE '{target_date_str}'"
        elif time_resolution_upper == TimeResolution.WEEK.value:
            date_filter = f"DATE_TRUNC('week', {prediction_date_column}) = DATE_TRUNC('week', DATE '{target_date_str}')"
        elif time_resolution_upper == TimeResolution.MONTH.value:
            date_filter = f"DATE_TRUNC('month', {prediction_date_column}) = DATE_TRUNC('month', DATE '{target_date_str}')"
        elif time_resolution_upper == TimeResolution.YEAR.value:
            date_filter = f"DATE_TRUNC('year', {prediction_date_column}) = DATE_TRUNC('year', DATE '{target_date_str}')"
        else:
            date_filter = f"DATE({prediction_date_column}) = DATE '{target_date_str}'"

        # Build WHERE clause
        if prediction_where_clause:
            where_clause = f"{prediction_where_clause} AND {date_filter}"
        else:
            where_clause = date_filter

        query = f"""
            SELECT CAST({aggregation}({prediction_value_column}) AS DOUBLE) as value
            FROM {catalog}.{db_schema}.{prediction_table_name}
            WHERE {where_clause}
        """

        return self._format_query(query)

    def _validate_aggregated_params(self, params: Dict[str, Any]) -> None:
        """Validate required parameters for aggregated queries"""
        required_fields = ["catalog", "db_schema", "table_name", "value_column", "date_column", "aggregation"]
        missing = [f for f in required_fields if not params.get(f)]
        if missing:
            raise ValueError(f"Missing required parameters: {', '.join(missing)}")

    def _get_date_range_clause(
        self,
        params: Dict[str, Any],
        date: datetime
    ) -> str:
        """
        Generate date range WHERE clause based on start_date type.

        Args:
            params: Query parameters containing start_date and date_column
            date: Reference date (typically today)

        Returns:
            SQL date range clause string
        """
        start_date_type = params.get("start_date", "TODAY")
        date_column = params["date_column"]
        hide_future = params.get("hide_future", True)

        today = date.date()
        end_date = today

        # Calculate start date based on StartDateType
        if start_date_type == StartDateType.SEVEN_DAY_AGO.value:
            start_date = today - timedelta(days=6)  # 7 days including today
        elif start_date_type == StartDateType.FIFTEEN_DAY_AGO.value:
            start_date = today - timedelta(days=14)  # 15 days including today
        elif start_date_type == StartDateType.THIRTY_DAY_AGO.value:
            start_date = today - timedelta(days=29)  # 30 days including today
        elif start_date_type == StartDateType.THIS_WEEK.value:
            # Start of current week (Monday)
            day_of_week = today.weekday()  # Monday is 0
            start_date = today - timedelta(days=day_of_week)
        elif start_date_type == StartDateType.THIS_MONTH.value:
            # Start of current month
            start_date = today.replace(day=1)
        elif start_date_type == StartDateType.TODAY.value:
            start_date = today
        else:
            raise ValueError(f"Invalid start date type: {start_date_type}")

        start_date_str = start_date.strftime("%Y-%m-%d")
        end_date_str = end_date.strftime("%Y-%m-%d")

        # Apply hide_future logic
        if hide_future is False:
            # When not hiding future dates, only use start date (no end date)
            return f"CAST({date_column} AS DATE) >= DATE '{start_date_str}'"
        else:
            # When hiding future dates, cap the end date at today
            return f"CAST({date_column} AS DATE) BETWEEN DATE '{start_date_str}' AND DATE '{end_date_str}'"

    def _get_time_resolution_clause(
        self,
        params: Dict[str, Any],
        date: datetime
    ) -> str:
        """
        Generate time resolution clause for single-day queries.

        Args:
            params: Query parameters containing time_resolution and date_column
            date: Reference date

        Returns:
            SQL time resolution clause string
        """
        time_resolution = params.get("time_resolution", "DAY")
        date_column = params["date_column"]
        date_str = date.strftime("%Y-%m-%d")

        time_resolution_upper = time_resolution.upper()

        if time_resolution_upper == TimeResolution.DAY.value:
            return f"DATE({date_column}) = DATE '{date_str}'"
        elif time_resolution_upper == TimeResolution.WEEK.value:
            return f"DATE_TRUNC('week', {date_column}) = DATE_TRUNC('week', DATE '{date_str}')"
        elif time_resolution_upper == TimeResolution.MONTH.value:
            return f"DATE_TRUNC('month', {date_column}) = DATE_TRUNC('month', DATE '{date_str}')"
        elif time_resolution_upper == TimeResolution.YEAR.value:
            return f"DATE_TRUNC('year', {date_column}) = DATE_TRUNC('year', DATE '{date_str}')"
        else:
            raise ValueError(f"Invalid time resolution: {time_resolution}")

    def _populate_template(
        self,
        template: str,
        params: Dict[str, Any]
    ) -> str:
        """
        Populate a query template with parameters.

        Args:
            template: SQL template with {param} placeholders
            params: Dictionary of parameter values

        Returns:
            Populated query string
        """
        result = template
        # Sort parameters by key length (longest first) to prevent partial replacements
        sorted_params = sorted(params.items(), key=lambda x: len(x[0]), reverse=True)

        for key, value in sorted_params:
            placeholder = f"{{{key}}}"
            result = result.replace(placeholder, str(value))

        return result

    def _format_query(self, query: str) -> str:
        """
        Format SQL query by normalizing whitespace.

        Args:
            query: Raw SQL query

        Returns:
            Formatted SQL query
        """
        # Normalize whitespace
        query = re.sub(r'\s+', ' ', query)
        query = re.sub(r'\s*,\s*', ', ', query)
        query = re.sub(r'\s*\(\s*', ' (', query)
        query = re.sub(r'\s*\)\s*', ') ', query)
        query = re.sub(r'\s+', ' ', query)
        return query.strip()
