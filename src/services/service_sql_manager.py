"""SQL Query Consolidation Manager

Consolidates multiple metric queries that share the same table into a single query.
Strategy: "Fetch wide, filter locally"
- SELECT * (all needed columns) from shared table with widest date range
- Filter and aggregate results in Python for each individual metric
"""

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from src.models.sql_metrics import Metric

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TableKey:
    """Unique identifier for a table (catalog.schema.table)"""
    catalog: str
    schema: str
    table_name: str

    @property
    def full_name(self) -> str:
        return f"{self.catalog}.{self.schema}.{self.table_name}"


@dataclass
class MetricSplitResult:
    """Result of splitting consolidated query for a single metric"""
    value: Optional[float] = None
    last_date: Optional[str] = None  # Only populated for VALUE metrics


@dataclass
class MetricQuerySpec:
    """Specification for a single metric query within a consolidated group"""
    metric: Metric
    metric_id: int
    tile_id: int
    start_date_type: str  # e.g., "TODAY", "7_DAY_AGO", "30_DAY_AGO"
    time_resolution: str  # e.g., "DAY"
    date_range: Tuple[date, date]  # (start_date, end_date)
    aggregation: str  # "SUM" or "AVG"
    value_column: str  # The column to aggregate
    date_column: str  # The date column for filtering
    where_clause: Optional[str] = None  # Additional WHERE conditions
    is_value_metric: bool = False  # Whether this is a VALUE metric (needs last_date extraction)


@dataclass
class ConsolidatedQueryGroup:
    """A group of metrics that can share a single query"""
    table_key: TableKey
    metrics: List[MetricQuerySpec] = field(default_factory=list)

    # Computed from metrics - widest date range covering all metrics
    min_date: Optional[date] = None
    max_date: Optional[date] = None

    # Common properties (must match for consolidation)
    common_date_column: Optional[str] = None
    common_where_clause: Optional[str] = None  # None means "first seen", "" means no clause

    # All value columns needed (we SELECT all of them)
    all_value_columns: List[str] = field(default_factory=list)

    # Track if any VALUE metrics are in this group (need last_date in result)
    has_value_metrics: bool = False

    def add_metric(self, spec: MetricQuerySpec) -> None:
        """Add a metric to this group and update computed fields"""
        self.metrics.append(spec)

        # Update date range to cover this metric
        start, end = spec.date_range
        if self.min_date is None or start < self.min_date:
            self.min_date = start
        if self.max_date is None or end > self.max_date:
            self.max_date = end

        # Track common date_column
        if self.common_date_column is None:
            self.common_date_column = spec.date_column
        elif self.common_date_column != spec.date_column:
            self.common_date_column = ""  # Incompatible

        # Track common where_clause
        if len(self.metrics) == 1:
            self.common_where_clause = spec.where_clause
        elif self.common_where_clause != spec.where_clause:
            self.common_where_clause = None  # Incompatible - different clauses

        # Collect all value columns we need
        if spec.value_column not in self.all_value_columns:
            self.all_value_columns.append(spec.value_column)

        # Track if this group has VALUE metrics
        if spec.is_value_metric:
            self.has_value_metrics = True

    def can_consolidate(self) -> bool:
        """Check if this group can be consolidated into a single query"""
        # Need at least 2 metrics to benefit from consolidation
        if len(self.metrics) < 2:
            return False

        # Must have same date column
        if not self.common_date_column:
            return False

        # Must have same where clause (or both None)
        if self.common_where_clause is None and len(self.metrics) > 1:
            # Check if it's because of incompatibility
            clauses = set(m.where_clause for m in self.metrics)
            if len(clauses) > 1:
                return False

        return True


class SQLManager:
    """Manages SQL query consolidation for dashboard metrics"""

    def __init__(self):
        # Date type mapping: how many days back from reference date
        self.date_offsets = {
            "TODAY": 0,
            "YESTERDAY": 1,
            "7_DAY_AGO": 6,  # 7 days including today
            "14_DAY_AGO": 13,
            "15_DAY_AGO": 14,  # 15 days including today
            "30_DAY_AGO": 29,
            "MTD": None,  # Special handling for month-to-date
        }

    def _compute_date_range(
        self,
        start_date_type: str,
        reference_date: datetime,
        hide_future: bool = True,
    ) -> Tuple[date, date]:
        """Compute the date range for a metric based on start_date_type"""
        ref_date = reference_date.date() if isinstance(reference_date, datetime) else reference_date
        end_date = ref_date

        if start_date_type == "MTD":
            # Month to date: from 1st of current month
            start_date = ref_date.replace(day=1)
        elif start_date_type in self.date_offsets:
            offset = self.date_offsets[start_date_type]
            start_date = ref_date - timedelta(days=offset)
        else:
            # Default to 7 days
            start_date = ref_date - timedelta(days=6)

        return (start_date, end_date)

    def _extract_metric_spec(
        self,
        metric: Metric,
        reference_date: datetime,
        tile_id: int = 0,
    ) -> Optional[MetricQuerySpec]:
        """Extract query specification from a metric"""
        params = metric.parameters
        if not params:
            return None

        metric_type = metric.type.upper() if metric.type else ""
        is_prediction = metric_type == "PREDICTION"
        is_value_metric = metric_type == "VALUE"

        # Extract table info - PREDICTION metrics use prediction-specific params
        catalog = params.get("catalog", "iceberg")
        schema = params.get("db_schema") or params.get("schema", "foundation")

        if is_prediction:
            # PREDICTION metrics use prediction_table_name, prediction_value_column, etc.
            table_name = params.get("prediction_table_name") or params.get("table_name")
            value_column = params.get("prediction_value_column") or params.get("value_column")
            date_column = params.get("prediction_date_column") or params.get("date_column")
            where_clause = params.get("prediction_where_clause", "")
        else:
            table_name = params.get("table_name")
            value_column = params.get("value_column")
            date_column = params.get("date_column")
            where_clause = params.get("where_clause")

        if not table_name:
            return None
        if not value_column or not date_column:
            return None

        aggregation = params.get("aggregation", "SUM").upper()
        start_date_type = params.get("start_date", "TODAY")
        time_resolution = params.get("time_resolution", "DAY")
        hide_future = params.get("hide_future", True)

        # Compute date range
        # For PREDICTION metrics, we query the NEXT day after effective_date
        if is_prediction:
            next_day = reference_date + timedelta(days=1)
            next_day_date = next_day.date() if isinstance(next_day, datetime) else next_day
            date_range = (next_day_date, next_day_date)  # Single day: tomorrow
        else:
            date_range = self._compute_date_range(start_date_type, reference_date, hide_future)

        return MetricQuerySpec(
            metric=metric,
            metric_id=metric.id,
            tile_id=tile_id,
            start_date_type=start_date_type,
            time_resolution=time_resolution,
            date_range=date_range,
            aggregation=aggregation,
            value_column=value_column,
            date_column=date_column,
            where_clause=where_clause,
            is_value_metric=is_value_metric,
        )

    def group_metrics_by_table(
        self,
        metrics: List[Metric],
        reference_date: datetime,
        allowed_types: Optional[List[str]] = None,
        metric_effective_dates: Optional[Dict[int, datetime]] = None,
    ) -> Dict[TableKey, ConsolidatedQueryGroup]:
        """
        Group metrics by their source table for potential consolidation.

        Args:
            metrics: List of metrics to group
            reference_date: Fallback reference date for computing date ranges
            allowed_types: List of metric types to consolidate (e.g., ["REFERENCE", "PREDICTION"])
                          If None, defaults to ["REFERENCE"] for backward compatibility
            metric_effective_dates: Optional mapping of metric_id to per-metric effective date.
                          When provided, each metric uses its own effective_date for date range
                          calculation instead of the shared reference_date. This is important
                          when metrics come from tiles with different cached last_dates.

        Returns:
            Dictionary mapping TableKey to ConsolidatedQueryGroup
        """
        if allowed_types is None:
            allowed_types = ["REFERENCE"]
        allowed_types_upper = [t.upper() for t in allowed_types]

        groups: Dict[TableKey, ConsolidatedQueryGroup] = {}

        for metric in metrics:
            # Only consolidate metrics of allowed types
            if not metric.type or metric.type.upper() not in allowed_types_upper:
                continue

            # Use per-metric effective date if available, otherwise fallback to reference_date
            effective_date = reference_date
            if metric_effective_dates and metric.id in metric_effective_dates:
                effective_date = metric_effective_dates[metric.id]

            spec = self._extract_metric_spec(metric, effective_date)
            if not spec:
                continue

            params = metric.parameters
            metric_type = metric.type.upper() if metric.type else ""
            is_prediction = metric_type == "PREDICTION"

            # PREDICTION metrics use prediction_table_name for grouping
            if is_prediction:
                table_name = params.get("prediction_table_name") or params.get("table_name")
            else:
                table_name = params.get("table_name")

            table_key = TableKey(
                catalog=params.get("catalog", "iceberg"),
                schema=params.get("db_schema") or params.get("schema", "foundation"),
                table_name=table_name,
            )

            if table_key not in groups:
                groups[table_key] = ConsolidatedQueryGroup(table_key=table_key)

            groups[table_key].add_metric(spec)

        return groups

    def get_consolidatable_groups(
        self,
        groups: Dict[TableKey, ConsolidatedQueryGroup],
    ) -> List[ConsolidatedQueryGroup]:
        """Get groups that can be consolidated (2+ compatible metrics)"""
        return [g for g in groups.values() if g.can_consolidate()]

    def get_non_consolidatable_metrics(
        self,
        metrics: List[Metric],
        groups: Dict[TableKey, ConsolidatedQueryGroup],
    ) -> List[Metric]:
        """Get metrics that cannot be consolidated and need individual queries"""
        # Collect metric IDs that are in consolidatable groups
        consolidated_ids = set()
        for group in groups.values():
            if group.can_consolidate():
                for spec in group.metrics:
                    consolidated_ids.add(spec.metric_id)

        # Return metrics not in any consolidatable group
        return [m for m in metrics if m.id not in consolidated_ids]

    def generate_consolidated_query(self, group: ConsolidatedQueryGroup) -> Optional[str]:
        """
        Generate a single SQL query that fetches all data needed for the group.

        Strategy: SELECT date + all value columns, with widest date range
        No aggregation in SQL - we aggregate in Python after filtering by date range.

        Args:
            group: Consolidated query group

        Returns:
            SQL query string or None if generation fails
        """
        if not group.metrics or not group.min_date or not group.max_date:
            return None

        date_col = group.common_date_column
        if not date_col:
            return None

        # Build SELECT clause: date column + all value columns
        select_columns = [f"CAST({date_col} AS DATE) as date"]
        for col in group.all_value_columns:
            select_columns.append(f"CAST({col} AS DOUBLE) as {col}")

        select_clause = ", ".join(select_columns)

        # Build FROM clause
        from_clause = group.table_key.full_name

        # Build WHERE clause: date range + any common where clause
        where_parts = [
            f"CAST({date_col} AS DATE) BETWEEN DATE '{group.min_date}' AND DATE '{group.max_date}'"
        ]
        if group.common_where_clause:
            where_parts.append(f"({group.common_where_clause})")

        where_clause = " AND ".join(where_parts)

        # Build ORDER BY for consistent results
        order_clause = f"CAST({date_col} AS DATE)"

        sql = f"SELECT {select_clause} FROM {from_clause} WHERE {where_clause} ORDER BY {order_clause}"

        formatted_sql = self._format_query(sql)
        logger.info(
            f"[SQL-MANAGER] Generated consolidated query for {group.table_key.table_name}:\n"
            f"  Date range: {group.min_date} to {group.max_date}\n"
            f"  Columns: {group.all_value_columns}\n"
            f"  Where: {group.common_where_clause or 'None'}\n"
            f"  SQL: {formatted_sql}"
        )
        return formatted_sql

    def parse_consolidated_response(
        self,
        response_data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """
        Parse the raw NATS response into a list of row dictionaries.

        Args:
            response_data: Raw response from NATS query execution
                Format: {"rows": [[...], [...]], "columns": [["name", "type"], ...]}

        Returns:
            List of dictionaries, each mapping column name to value
        """
        rows = response_data.get("rows", [])
        columns = response_data.get("columns", [])

        logger.info(
            f"[SQL-MANAGER] parse_consolidated_response: "
            f"rows={len(rows)}, raw_columns={columns}"
        )

        if not columns:
            # Fallback: assume first column is date, rest are value columns
            columns = ["date"] + [f"col_{i}" for i in range(1, len(rows[0]) if rows else 1)]
            logger.info(f"[SQL-MANAGER] Using fallback columns: {columns}")

        # Extract column names - handle both formats:
        # 1. Simple strings: ["date", "revenue"]
        # 2. Arrays with [name, type]: [["date", "date"], ["revenue", "double"]]
        col_names = []
        for c in columns:
            if isinstance(c, list) and len(c) >= 1:
                # Column is [name, type] - extract just the name
                col_names.append(str(c[0]).lower())
            else:
                # Column is already a string
                col_names.append(str(c).lower())

        logger.info(f"[SQL-MANAGER] Extracted column names: {col_names}")

        result = []
        for row in rows:
            row_dict = {}
            for i, col_name in enumerate(col_names):
                if i < len(row):
                    row_dict[col_name] = row[i]
            result.append(row_dict)

        if result:
            logger.info(f"[SQL-MANAGER] First parsed row: {result[0]}")

        return result

    def split_consolidated_results(
        self,
        group: ConsolidatedQueryGroup,
        consolidated_data: List[Dict[str, Any]],
    ) -> Dict[int, MetricSplitResult]:
        """
        Split consolidated query results into individual metric values.

        For each metric in the group:
        1. Filter rows by the metric's date range
        2. Extract values from the metric's value_column
        3. Apply the metric's aggregation (SUM or AVG)
        4. For VALUE metrics, also extract the last_date

        Args:
            group: Consolidated query group with metric specs
            consolidated_data: Parsed query response (list of row dicts)

        Returns:
            Dictionary mapping metric_id to MetricSplitResult (value + optional last_date)
        """
        results: Dict[int, MetricSplitResult] = {}

        if not consolidated_data:
            logger.warning(
                f"[SQL-MANAGER] No data returned for {group.table_key.full_name}! "
                f"Date range: {group.min_date} to {group.max_date}, "
                f"Where clause: {group.common_where_clause or 'None'}"
            )
            for spec in group.metrics:
                results[spec.metric_id] = MetricSplitResult(value=None)
            return results

        # Log available data
        first_row = consolidated_data[0]
        available_cols = list(first_row.keys())
        logger.info(
            f"[SQL-MANAGER] Splitting {len(consolidated_data)} rows, "
            f"columns={available_cols}, first_row={first_row}"
        )

        # Compute each metric's value based on its value_column, date_range, and aggregation
        for spec in group.metrics:
            start_date, end_date = spec.date_range
            start_str = start_date.strftime("%Y-%m-%d") if hasattr(start_date, 'strftime') else str(start_date)[:10]
            end_str = end_date.strftime("%Y-%m-%d") if hasattr(end_date, 'strftime') else str(end_date)[:10]

            value_column = spec.value_column.lower()  # Lowercase for consistent lookup

            logger.info(
                f"[SQL-MANAGER] Processing metric '{spec.metric.name}' (id={spec.metric_id}): "
                f"column='{value_column}', date_range={start_str}~{end_str}, agg={spec.aggregation}, "
                f"is_value={spec.is_value_metric}"
            )

            # For VALUE metrics, aggregate all values for the most recent date
            # This matches DATA_HEALTH_CHECK behavior: GROUP BY date, ORDER BY date DESC, LIMIT 1
            if spec.is_value_metric:
                # First, find the max date
                max_date = ""
                for row in consolidated_data:
                    date_str = str(row.get("date", ""))[:10]
                    if date_str > max_date:
                        max_date = date_str

                if max_date:
                    # Collect ALL values for the max date and aggregate them
                    values_for_max_date = []
                    for row in consolidated_data:
                        date_str = str(row.get("date", ""))[:10]
                        if date_str == max_date:
                            val = row.get(value_column)
                            if val is not None:
                                try:
                                    values_for_max_date.append(float(val))
                                except (ValueError, TypeError):
                                    pass

                    if values_for_max_date:
                        # Apply aggregation (SUM or AVG) to match DATA_HEALTH_CHECK behavior
                        if spec.aggregation.upper() == "AVG":
                            result_val = sum(values_for_max_date) / len(values_for_max_date)
                        else:  # Default to SUM
                            result_val = sum(values_for_max_date)

                        results[spec.metric_id] = MetricSplitResult(
                            value=result_val,
                            last_date=max_date,
                        )
                        logger.info(
                            f"[SQL-MANAGER] VALUE metric '{spec.metric.name}': "
                            f"{spec.aggregation}={result_val:.2f} ({len(values_for_max_date)} rows), last_date={max_date}"
                        )
                        continue

                results[spec.metric_id] = MetricSplitResult(value=None, last_date=max_date or None)
                logger.warning(
                    f"[SQL-MANAGER] VALUE metric '{spec.metric.name}' (id={spec.metric_id}): "
                    f"NO VALUE found at last_date={max_date}"
                )
                continue

            # For non-VALUE metrics, collect values in the date range
            values = []
            for row in consolidated_data:
                date_str = str(row.get("date", ""))[:10]  # Take YYYY-MM-DD
                if start_str <= date_str <= end_str:
                    val = row.get(value_column)
                    if val is not None:
                        try:
                            values.append(float(val))
                        except (ValueError, TypeError):
                            pass

            if not values:
                logger.warning(
                    f"[SQL-MANAGER] metric '{spec.metric.name}' (id={spec.metric_id}): "
                    f"NO VALUES found! column='{value_column}' in available columns {available_cols}, "
                    f"date_range={start_str}~{end_str}"
                )
                results[spec.metric_id] = MetricSplitResult(value=None)
            elif spec.aggregation.upper() == "AVG":
                result_val = sum(values) / len(values)
                results[spec.metric_id] = MetricSplitResult(value=result_val)
                logger.info(
                    f"[SQL-MANAGER] metric '{spec.metric.name}': AVG = {result_val:.2f} ({len(values)} values)"
                )
            else:  # Default to SUM
                result_val = sum(values)
                results[spec.metric_id] = MetricSplitResult(value=result_val)
                logger.info(
                    f"[SQL-MANAGER] metric '{spec.metric.name}': SUM = {result_val:.2f} ({len(values)} values)"
                )

        return results

    def _format_query(self, query: str) -> str:
        """Format SQL query by normalizing whitespace"""
        import re
        query = re.sub(r'\s+', ' ', query)
        query = re.sub(r'\s*,\s*', ', ', query)
        query = re.sub(r'\s*\(\s*', ' (', query)
        query = re.sub(r'\s*\)\s*', ') ', query)
        return query.strip()
