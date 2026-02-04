"""
Tests for SQLManager - Query Consolidation Service

Tests the "fetch wide, filter locally" approach:
1. Group metrics by table
2. Generate consolidated SELECT * query with widest date range
3. Parse response and split results per metric
"""

from datetime import datetime, timedelta, date, timezone
from unittest.mock import MagicMock

import pytest

from src.models.sql_metrics import Metric
from src.services.service_sql_manager import (
    ConsolidatedQueryGroup,
    MetricQuerySpec,
    SQLManager,
    TableKey,
)


class TestTableKey:
    """Test suite for TableKey data class"""

    def test_table_key_equality(self):
        """Two TableKeys with same values should be equal"""
        key1 = TableKey(catalog="trino", schema="dbt_marts", table_name="fct_revenue")
        key2 = TableKey(catalog="trino", schema="dbt_marts", table_name="fct_revenue")
        assert key1 == key2

    def test_table_key_inequality(self):
        """TableKeys with different values should not be equal"""
        key1 = TableKey(catalog="trino", schema="dbt_marts", table_name="fct_revenue")
        key2 = TableKey(catalog="trino", schema="dbt_marts", table_name="fct_costs")
        assert key1 != key2

    def test_table_key_hash(self):
        """TableKeys should be hashable for use in dicts"""
        key1 = TableKey(catalog="trino", schema="dbt_marts", table_name="fct_revenue")
        key2 = TableKey(catalog="trino", schema="dbt_marts", table_name="fct_revenue")

        d = {key1: "value1"}
        d[key2] = "value2"

        # Should only have one key since they're equal
        assert len(d) == 1
        assert d[key1] == "value2"

    def test_table_key_full_name(self):
        """full_name property should return catalog.schema.table format"""
        key = TableKey(catalog="trino", schema="dbt_marts", table_name="fct_revenue")
        assert key.full_name == "trino.dbt_marts.fct_revenue"


class TestConsolidatedQueryGroup:
    """Test suite for ConsolidatedQueryGroup"""

    def create_metric_spec(
        self,
        metric_id: int,
        start_date_type: str = "7_DAY_AGO",
        date_range: tuple = None,
        value_column: str = "revenue",
        date_column: str = "report_date",
        aggregation: str = "SUM",
        where_clause: str = None,
        tile_id: int = 0,
    ) -> MetricQuerySpec:
        """Helper to create a MetricQuerySpec"""
        if date_range is None:
            today = datetime.now(timezone.utc).date()
            date_range = (today - timedelta(days=6), today)

        metric = MagicMock(spec=Metric)
        metric.id = metric_id
        metric.name = f"Metric {metric_id}"
        metric.parameters = {}

        return MetricQuerySpec(
            metric=metric,
            metric_id=metric_id,
            tile_id=tile_id,
            start_date_type=start_date_type,
            time_resolution="DAY",
            date_range=date_range,
            aggregation=aggregation,
            value_column=value_column,
            date_column=date_column,
            where_clause=where_clause,
        )

    def test_add_single_metric(self):
        """Adding a single metric should set common properties"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        spec = self.create_metric_spec(1)
        group.add_metric(spec)

        assert len(group.metrics) == 1
        assert group.all_value_columns == ["revenue"]
        assert group.common_date_column == "report_date"

    def test_add_compatible_metrics(self):
        """Adding compatible metrics should maintain common properties"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        spec1 = self.create_metric_spec(1, start_date_type="7_DAY_AGO")
        spec2 = self.create_metric_spec(2, start_date_type="30_DAY_AGO")

        group.add_metric(spec1)
        group.add_metric(spec2)

        assert len(group.metrics) == 2
        assert group.all_value_columns == ["revenue"]
        assert group.can_consolidate() is True

    def test_add_different_value_columns(self):
        """Adding metrics with different value columns should still allow consolidation.

        We fetch all columns and compute aggregations locally.
        """
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        spec1 = self.create_metric_spec(1, value_column="revenue")
        spec2 = self.create_metric_spec(2, value_column="cost")

        group.add_metric(spec1)
        group.add_metric(spec2)

        assert len(group.metrics) == 2
        assert set(group.all_value_columns) == {"revenue", "cost"}
        assert group.can_consolidate() is True  # We fetch all columns

    def test_add_different_aggregations_still_consolidates(self):
        """Adding metrics with different aggregations should still allow consolidation.

        We fetch raw data and compute SUM/AVG in post-processing.
        """
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        spec1 = self.create_metric_spec(1, aggregation="SUM")
        spec2 = self.create_metric_spec(2, aggregation="AVG")

        group.add_metric(spec1)
        group.add_metric(spec2)

        assert group.can_consolidate() is True

    def test_date_range_expansion(self):
        """Adding metrics should expand date range to cover all"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        today = datetime.now(timezone.utc).date()

        # Metric 1: 7 days
        spec1 = self.create_metric_spec(1, date_range=(today - timedelta(days=6), today))
        # Metric 2: 30 days
        spec2 = self.create_metric_spec(2, date_range=(today - timedelta(days=29), today))

        group.add_metric(spec1)
        group.add_metric(spec2)

        # Group should have the widest range
        assert group.min_date == today - timedelta(days=29)
        assert group.max_date == today

    def test_cannot_consolidate_single_metric(self):
        """Single metric cannot be consolidated (no benefit)"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        spec = self.create_metric_spec(1)
        group.add_metric(spec)

        assert group.can_consolidate() is False

    def test_cannot_consolidate_different_date_columns(self):
        """Metrics with different date columns cannot be consolidated"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        spec1 = self.create_metric_spec(1, date_column="created_at")
        spec2 = self.create_metric_spec(2, date_column="updated_at")

        group.add_metric(spec1)
        group.add_metric(spec2)

        assert group.can_consolidate() is False


class TestSQLManager:
    """Test suite for SQLManager"""

    @pytest.fixture
    def manager(self):
        return SQLManager()

    def test_group_metrics_by_table(self, manager):
        """Should group REFERENCE metrics by their source table"""
        def create_reference_metric(metric_id, table_name, value_column):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = "REFERENCE"
            metric.sql_query_template = "AGGREGATED_VALUE"
            metric.parameters = {
                "catalog": "trino",
                "schema": "dbt_marts",
                "table_name": table_name,
                "value_column": value_column,
                "date_column": "report_date",
                "aggregation": "SUM",
                "start_date": "7_DAY_AGO",
                "time_resolution": "DAY",
            }
            return metric

        metrics = [
            create_reference_metric(1, "fct_revenue", "revenue"),
            create_reference_metric(2, "fct_revenue", "revenue"),
            create_reference_metric(3, "fct_costs", "cost"),
        ]

        groups = manager.group_metrics_by_table(metrics, datetime.now(timezone.utc))

        assert len(groups) == 2  # Two different tables

        # Find the fct_revenue group
        revenue_key = TableKey("trino", "dbt_marts", "fct_revenue")
        assert revenue_key in groups
        assert len(groups[revenue_key].metrics) == 2

    def test_generate_consolidated_query(self, manager):
        """Should generate a valid consolidated query"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        today = datetime.now(timezone.utc).date()

        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "Test"
        metric.parameters = {}

        spec1 = MetricQuerySpec(
            metric=metric,
            metric_id=1,
            tile_id=1,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(today - timedelta(days=6), today),
            aggregation="SUM",
            value_column="revenue",
            date_column="report_date",
            where_clause=None,
        )

        metric2 = MagicMock(spec=Metric)
        metric2.id = 2
        metric2.name = "Test 2"
        metric2.parameters = {}

        spec2 = MetricQuerySpec(
            metric=metric2,
            metric_id=2,
            tile_id=2,
            start_date_type="30_DAY_AGO",
            time_resolution="DAY",
            date_range=(today - timedelta(days=29), today),
            aggregation="SUM",
            value_column="revenue",
            date_column="report_date",
            where_clause=None,
        )

        group.add_metric(spec1)
        group.add_metric(spec2)

        sql = manager.generate_consolidated_query(group)

        assert sql is not None
        assert "SELECT" in sql
        assert "trino.dbt_marts.fct_revenue" in sql
        assert "revenue" in sql
        assert "ORDER BY" in sql

    def test_parse_consolidated_response(self, manager):
        """Should correctly parse query response into row dictionaries"""
        response_data = {
            "rows": [
                ["2024-12-01", 100.5],
                ["2024-12-02", 125.75],
                ["2024-12-03", 150.25],
            ],
            "columns": ["date", "value"]
        }

        result = manager.parse_consolidated_response(response_data)

        assert len(result) == 3
        assert result[0]["date"] == "2024-12-01"
        assert result[0]["value"] == 100.5
        assert result[2]["value"] == 150.25

    def test_parse_consolidated_response_with_column_type_arrays(self, manager):
        """Should correctly parse query response when columns include type info.

        NATS responses may return columns as [name, type] arrays instead of simple strings.
        """
        response_data = {
            "rows": [
                ["2024-12-01", 100.5, 50.25],
                ["2024-12-02", 200.75, 75.50],
            ],
            "columns": [["date", "date"], ["revenue", "double"], ["cost", "double"]]
        }

        result = manager.parse_consolidated_response(response_data)

        assert len(result) == 2
        # Column names should be extracted from arrays
        assert result[0]["date"] == "2024-12-01"
        assert result[0]["revenue"] == 100.5
        assert result[0]["cost"] == 50.25
        assert result[1]["revenue"] == 200.75

    def test_split_consolidated_results(self, manager):
        """Should correctly split results by date range"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        # Metric 1: Dec 5-8 (4 days)
        metric1 = MagicMock(spec=Metric)
        metric1.id = 1
        metric1.parameters = {}

        spec1 = MetricQuerySpec(
            metric=metric1,
            metric_id=1,
            tile_id=1,
            start_date_type="TODAY",
            time_resolution="DAY",
            date_range=(date(2024, 12, 5), date(2024, 12, 8)),
            aggregation="SUM",
            value_column="revenue",
            date_column="report_date",
            where_clause=None,
        )

        # Metric 2: Dec 1-8 (8 days)
        metric2 = MagicMock(spec=Metric)
        metric2.id = 2
        metric2.parameters = {}

        spec2 = MetricQuerySpec(
            metric=metric2,
            metric_id=2,
            tile_id=2,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2024, 12, 1), date(2024, 12, 8)),
            aggregation="SUM",
            value_column="revenue",
            date_column="report_date",
            where_clause=None,
        )

        group.add_metric(spec1)
        group.add_metric(spec2)

        # Consolidated data with daily values
        consolidated_data = [
            {"date": "2024-12-01", "revenue": 100.0},
            {"date": "2024-12-02", "revenue": 100.0},
            {"date": "2024-12-03", "revenue": 100.0},
            {"date": "2024-12-04", "revenue": 100.0},
            {"date": "2024-12-05", "revenue": 100.0},
            {"date": "2024-12-06", "revenue": 100.0},
            {"date": "2024-12-07", "revenue": 100.0},
            {"date": "2024-12-08", "revenue": 100.0},
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # Metric 1 (Dec 5-8): 4 days * 100 = 400
        assert results[1].value == 400.0
        # Metric 2 (Dec 1-8): 8 days * 100 = 800
        assert results[2].value == 800.0

    def test_split_with_different_aggregations(self, manager):
        """Should correctly apply SUM vs AVG aggregations"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        # Metric 1 with SUM aggregation
        metric1 = MagicMock(spec=Metric)
        metric1.id = 1
        metric1.parameters = {}

        spec1 = MetricQuerySpec(
            metric=metric1,
            metric_id=1,
            tile_id=1,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2024, 12, 2), date(2024, 12, 8)),
            aggregation="SUM",
            value_column="revenue",
            date_column="report_date",
            where_clause=None,
        )

        # Metric 2 with AVG aggregation
        metric2 = MagicMock(spec=Metric)
        metric2.id = 2
        metric2.parameters = {}

        spec2 = MetricQuerySpec(
            metric=metric2,
            metric_id=2,
            tile_id=2,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2024, 12, 2), date(2024, 12, 8)),
            aggregation="AVG",
            value_column="revenue",
            date_column="report_date",
            where_clause=None,
        )

        group.add_metric(spec1)
        group.add_metric(spec2)

        # Consolidated data with raw rows
        consolidated_data = [
            {"date": "2024-12-02", "revenue": 100.0},
            {"date": "2024-12-03", "revenue": 150.0},
            {"date": "2024-12-04", "revenue": 200.0},
            {"date": "2024-12-05", "revenue": 120.0},
            {"date": "2024-12-06", "revenue": 180.0},
            {"date": "2024-12-07", "revenue": 160.0},
            {"date": "2024-12-08", "revenue": 190.0},
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # Metric 1 (SUM): 100 + 150 + 200 + 120 + 180 + 160 + 190 = 1100
        assert results[1].value == 1100.0

        # Metric 2 (AVG): 1100 / 7 days = 157.14...
        assert abs(results[2].value - 157.14285714285714) < 0.001

    def test_mixed_consolidatable_and_non_consolidatable(self, manager):
        """Test scenario with both consolidatable and non-consolidatable metrics"""
        def create_reference_metric(metric_id, table_name, value_column):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = "REFERENCE"
            metric.sql_query_template = "AGGREGATED_VALUE"
            metric.parameters = {
                "catalog": "trino",
                "schema": "dbt_marts",
                "table_name": table_name,
                "value_column": value_column,
                "date_column": "report_date",
                "aggregation": "SUM",
                "start_date": "7_DAY_AGO",
                "time_resolution": "DAY",
            }
            return metric

        metrics = [
            # Same table - can be consolidated
            create_reference_metric(1, "fct_revenue", "revenue"),
            create_reference_metric(2, "fct_revenue", "revenue"),
            create_reference_metric(3, "fct_revenue", "cost"),  # Different column - still consolidatable
            # Different table: cannot be consolidated with the above
            create_reference_metric(4, "fct_costs", "cost"),
        ]

        groups = manager.group_metrics_by_table(metrics, datetime.now(timezone.utc))
        consolidatable = manager.get_consolidatable_groups(groups)
        non_consolidatable = manager.get_non_consolidatable_metrics(metrics, groups)

        # fct_revenue group with 3 metrics CAN be consolidated
        assert len(consolidatable) == 1
        assert len(consolidatable[0].metrics) == 3

        # Only metric 4 (fct_costs) needs individual query (only 1 metric in its group)
        assert len(non_consolidatable) == 1
        assert non_consolidatable[0].id == 4


class TestDbSchemaParameterHandling:
    """Test suite for db_schema vs schema parameter compatibility.

    The frontend uses 'db_schema' as the parameter name, but some code paths
    may use 'schema'. We need to handle both for backwards compatibility.
    """

    @pytest.fixture
    def manager(self):
        return SQLManager()

    def test_group_metrics_with_db_schema_parameter(self, manager):
        """Should correctly handle metrics using db_schema parameter (standard format)"""
        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "Test Metric"
        metric.type = "REFERENCE"
        metric.parameters = {
            "catalog": "iceberg",
            "db_schema": "foundation",  # Standard parameter name
            "table_name": "revenue_table",
            "value_column": "revenue",
            "date_column": "report_date",
            "aggregation": "SUM",
            "start_date": "7_DAY_AGO",
        }

        groups = manager.group_metrics_by_table([metric], datetime.now(timezone.utc))

        assert len(groups) == 1
        table_key = list(groups.keys())[0]
        assert table_key.schema == "foundation"
        assert table_key.full_name == "iceberg.foundation.revenue_table"

    def test_group_metrics_with_schema_parameter_fallback(self, manager):
        """Should correctly handle metrics using schema parameter (fallback)"""
        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "Test Metric"
        metric.type = "REFERENCE"
        metric.parameters = {
            "catalog": "iceberg",
            "schema": "legacy_schema",  # Fallback parameter name
            "table_name": "revenue_table",
            "value_column": "revenue",
            "date_column": "report_date",
            "aggregation": "SUM",
            "start_date": "7_DAY_AGO",
        }

        groups = manager.group_metrics_by_table([metric], datetime.now(timezone.utc))

        assert len(groups) == 1
        table_key = list(groups.keys())[0]
        assert table_key.schema == "legacy_schema"

    def test_db_schema_takes_priority_over_schema(self, manager):
        """When both db_schema and schema are present, db_schema should win"""
        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "Test Metric"
        metric.type = "REFERENCE"
        metric.parameters = {
            "catalog": "iceberg",
            "db_schema": "correct_schema",  # This should be used
            "schema": "wrong_schema",  # This should be ignored
            "table_name": "revenue_table",
            "value_column": "revenue",
            "date_column": "report_date",
            "aggregation": "SUM",
            "start_date": "7_DAY_AGO",
        }

        groups = manager.group_metrics_by_table([metric], datetime.now(timezone.utc))

        table_key = list(groups.keys())[0]
        assert table_key.schema == "correct_schema"

    def test_consolidate_metrics_from_same_table_different_schema_params(self, manager):
        """Metrics with same table but different schema param names should consolidate.

        If one metric uses db_schema and another uses schema, but both resolve
        to the same schema name, they should be grouped together.
        """
        metric1 = MagicMock(spec=Metric)
        metric1.id = 1
        metric1.name = "Metric 1"
        metric1.type = "REFERENCE"
        metric1.parameters = {
            "catalog": "iceberg",
            "db_schema": "foundation",  # Uses db_schema
            "table_name": "revenue_table",
            "value_column": "revenue",
            "date_column": "report_date",
            "aggregation": "SUM",
            "start_date": "7_DAY_AGO",
        }

        metric2 = MagicMock(spec=Metric)
        metric2.id = 2
        metric2.name = "Metric 2"
        metric2.type = "REFERENCE"
        metric2.parameters = {
            "catalog": "iceberg",
            "schema": "foundation",  # Uses schema fallback but same value
            "table_name": "revenue_table",
            "value_column": "cost",
            "date_column": "report_date",
            "aggregation": "SUM",
            "start_date": "7_DAY_AGO",
        }

        groups = manager.group_metrics_by_table([metric1, metric2], datetime.now(timezone.utc))

        # Both metrics should be in the same group
        assert len(groups) == 1
        group = list(groups.values())[0]
        assert len(group.metrics) == 2
        assert group.can_consolidate() is True

    def test_default_schema_when_missing(self, manager):
        """Should use 'foundation' as default when neither db_schema nor schema is provided"""
        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "Test Metric"
        metric.type = "REFERENCE"
        metric.parameters = {
            "catalog": "iceberg",
            # No db_schema or schema provided
            "table_name": "revenue_table",
            "value_column": "revenue",
            "date_column": "report_date",
            "aggregation": "SUM",
            "start_date": "7_DAY_AGO",
        }

        groups = manager.group_metrics_by_table([metric], datetime.now(timezone.utc))

        table_key = list(groups.keys())[0]
        assert table_key.schema == "foundation"  # Default value


class TestWhereClauseHandling:
    """Test suite for where_clause handling in consolidation.

    Metrics with different where_clause values cannot be consolidated together
    because they filter different subsets of data.
    """

    @pytest.fixture
    def manager(self):
        return SQLManager()

    def test_consolidate_metrics_with_same_where_clause(self, manager):
        """Metrics with identical where_clause should consolidate"""
        def create_metric(metric_id, where_clause):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = "REFERENCE"
            metric.parameters = {
                "catalog": "iceberg",
                "db_schema": "foundation",
                "table_name": "revenue_table",
                "value_column": "revenue",
                "date_column": "report_date",
                "aggregation": "SUM",
                "start_date": "7_DAY_AGO",
                "where_clause": where_clause,
            }
            return metric

        metrics = [
            create_metric(1, "region = 'US'"),
            create_metric(2, "region = 'US'"),  # Same where clause
        ]

        groups = manager.group_metrics_by_table(metrics, datetime.now(timezone.utc))
        consolidatable = manager.get_consolidatable_groups(groups)

        assert len(consolidatable) == 1
        assert consolidatable[0].can_consolidate() is True
        assert consolidatable[0].common_where_clause == "region = 'US'"

    def test_cannot_consolidate_metrics_with_different_where_clauses(self, manager):
        """Metrics with different where_clause values should NOT consolidate"""
        def create_metric(metric_id, where_clause):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = "REFERENCE"
            metric.parameters = {
                "catalog": "iceberg",
                "db_schema": "foundation",
                "table_name": "revenue_table",
                "value_column": "revenue",
                "date_column": "report_date",
                "aggregation": "SUM",
                "start_date": "7_DAY_AGO",
                "where_clause": where_clause,
            }
            return metric

        metrics = [
            create_metric(1, "region = 'US'"),
            create_metric(2, "region = 'EU'"),  # Different where clause!
        ]

        groups = manager.group_metrics_by_table(metrics, datetime.now(timezone.utc))
        consolidatable = manager.get_consolidatable_groups(groups)
        non_consolidatable = manager.get_non_consolidatable_metrics(metrics, groups)

        # Should NOT be consolidatable because where clauses differ
        assert len(consolidatable) == 0
        # Both metrics should be in non-consolidatable
        assert len(non_consolidatable) == 2

    def test_consolidate_metrics_with_no_where_clause(self, manager):
        """Metrics with no where_clause should consolidate"""
        def create_metric(metric_id):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = "REFERENCE"
            metric.parameters = {
                "catalog": "iceberg",
                "db_schema": "foundation",
                "table_name": "revenue_table",
                "value_column": "revenue",
                "date_column": "report_date",
                "aggregation": "SUM",
                "start_date": "7_DAY_AGO",
                # No where_clause
            }
            return metric

        metrics = [create_metric(1), create_metric(2)]

        groups = manager.group_metrics_by_table(metrics, datetime.now(timezone.utc))
        consolidatable = manager.get_consolidatable_groups(groups)

        assert len(consolidatable) == 1
        assert consolidatable[0].can_consolidate() is True
        assert consolidatable[0].common_where_clause is None

    def test_mixed_where_clause_with_none(self, manager):
        """Metrics where one has where_clause and one doesn't should NOT consolidate"""
        def create_metric(metric_id, where_clause=None):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = "REFERENCE"
            params = {
                "catalog": "iceberg",
                "db_schema": "foundation",
                "table_name": "revenue_table",
                "value_column": "revenue",
                "date_column": "report_date",
                "aggregation": "SUM",
                "start_date": "7_DAY_AGO",
            }
            if where_clause:
                params["where_clause"] = where_clause
            metric.parameters = params
            return metric

        metrics = [
            create_metric(1, "region = 'US'"),  # Has where_clause
            create_metric(2, None),  # No where_clause
        ]

        groups = manager.group_metrics_by_table(metrics, datetime.now(timezone.utc))
        consolidatable = manager.get_consolidatable_groups(groups)

        # Should NOT be consolidatable
        assert len(consolidatable) == 0


class TestDateRangeTypes:
    """Test suite for different date range types (TODAY, 7_DAY_AGO, THIS_MONTH, etc.)"""

    @pytest.fixture
    def manager(self):
        return SQLManager()

    def test_today_date_range(self, manager):
        """TODAY should produce a single day range"""
        ref_date = datetime(2024, 12, 9)
        start, end = manager._compute_date_range("TODAY", ref_date)

        assert start == date(2024, 12, 9)
        assert end == date(2024, 12, 9)

    def test_7_day_ago_date_range(self, manager):
        """7_DAY_AGO should produce 7 days including today"""
        ref_date = datetime(2024, 12, 9)
        start, end = manager._compute_date_range("7_DAY_AGO", ref_date)

        assert start == date(2024, 12, 3)  # 6 days back
        assert end == date(2024, 12, 9)  # today

    def test_15_day_ago_date_range(self, manager):
        """15_DAY_AGO should produce 15 days including today"""
        ref_date = datetime(2024, 12, 9)
        start, end = manager._compute_date_range("15_DAY_AGO", ref_date)

        assert start == date(2024, 11, 25)  # 14 days back
        assert end == date(2024, 12, 9)  # today

    def test_30_day_ago_date_range(self, manager):
        """30_DAY_AGO should produce 30 days including today"""
        ref_date = datetime(2024, 12, 9)
        start, end = manager._compute_date_range("30_DAY_AGO", ref_date)

        assert start == date(2024, 11, 10)  # 29 days back
        assert end == date(2024, 12, 9)  # today

    def test_mtd_date_range(self, manager):
        """MTD (Month to Date) should start from 1st of current month"""
        ref_date = datetime(2024, 12, 15)
        start, end = manager._compute_date_range("MTD", ref_date)

        assert start == date(2024, 12, 1)  # First of month
        assert end == date(2024, 12, 15)  # Today

    def test_unknown_date_range_defaults_to_7_days(self, manager):
        """Unknown date type should default to 7 days"""
        ref_date = datetime(2024, 12, 9)
        start, end = manager._compute_date_range("UNKNOWN_TYPE", ref_date)

        assert start == date(2024, 12, 3)  # 6 days back (like 7_DAY_AGO)
        assert end == date(2024, 12, 9)


class TestEmptyAndEdgeCases:
    """Test suite for empty data and edge cases"""

    @pytest.fixture
    def manager(self):
        return SQLManager()

    def test_split_results_with_empty_data(self, manager):
        """Should return None for all metrics when no data returned"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.parameters = {}

        spec = MetricQuerySpec(
            metric=metric,
            metric_id=1,
            tile_id=1,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2024, 12, 1), date(2024, 12, 8)),
            aggregation="SUM",
            value_column="revenue",
            date_column="report_date",
            where_clause=None,
        )
        group.add_metric(spec)

        # Empty data
        consolidated_data = []

        results = manager.split_consolidated_results(group, consolidated_data)

        assert results[1].value is None

    def test_split_results_with_missing_value_column(self, manager):
        """Should return None when value column is missing from data"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.parameters = {}

        spec = MetricQuerySpec(
            metric=metric,
            metric_id=1,
            tile_id=1,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2024, 12, 1), date(2024, 12, 8)),
            aggregation="SUM",
            value_column="missing_column",  # Column doesn't exist in data
            date_column="report_date",
            where_clause=None,
        )
        group.add_metric(spec)

        consolidated_data = [
            {"date": "2024-12-01", "revenue": 100.0},  # Has 'revenue', not 'missing_column'
            {"date": "2024-12-02", "revenue": 200.0},
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # Should be None because column doesn't exist
        assert results[1].value is None

    def test_split_results_with_data_outside_date_range(self, manager):
        """Should return None when all data is outside the metric's date range"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.parameters = {}

        spec = MetricQuerySpec(
            metric=metric,
            metric_id=1,
            tile_id=1,
            start_date_type="TODAY",
            time_resolution="DAY",
            date_range=(date(2024, 12, 10), date(2024, 12, 10)),  # Dec 10 only
            aggregation="SUM",
            value_column="revenue",
            date_column="report_date",
            where_clause=None,
        )
        group.add_metric(spec)

        # Data is from Dec 1-5, but metric wants Dec 10
        consolidated_data = [
            {"date": "2024-12-01", "revenue": 100.0},
            {"date": "2024-12-02", "revenue": 200.0},
            {"date": "2024-12-03", "revenue": 300.0},
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # Should be None because no data in the metric's date range
        assert results[1].value is None

    def test_generate_query_for_empty_group(self, manager):
        """Should return None for group with no metrics"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        sql = manager.generate_consolidated_query(group)

        assert sql is None

    def test_skip_non_reference_metrics(self, manager):
        """group_metrics_by_table should skip VALUE and PREDICTION metrics"""
        def create_metric(metric_id, metric_type):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = metric_type
            metric.parameters = {
                "catalog": "iceberg",
                "db_schema": "foundation",
                "table_name": "revenue_table",
                "value_column": "revenue",
                "date_column": "report_date",
                "aggregation": "SUM",
                "start_date": "7_DAY_AGO",
            }
            return metric

        metrics = [
            create_metric(1, "VALUE"),  # Should be skipped
            create_metric(2, "PREDICTION"),  # Should be skipped
            create_metric(3, "REFERENCE"),  # Should be included
            create_metric(4, "REFERENCE"),  # Should be included
        ]

        groups = manager.group_metrics_by_table(metrics, datetime.now(timezone.utc))

        # Only REFERENCE metrics should be grouped
        assert len(groups) == 1
        group = list(groups.values())[0]
        assert len(group.metrics) == 2
        assert all(spec.metric_id in [3, 4] for spec in group.metrics)


class TestMetricSplitResult:
    """Test suite for MetricSplitResult - the return type from split_consolidated_results"""

    @pytest.fixture
    def manager(self):
        return SQLManager()

    def test_split_results_returns_metric_split_result(self, manager):
        """split_consolidated_results should return Dict[int, MetricSplitResult]"""
        from src.services.service_sql_manager import MetricSplitResult

        table_key = TableKey("iceberg", "foundation", "cargo_tonnages")
        group = ConsolidatedQueryGroup(table_key=table_key)

        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "cargo_weight"
        metric.type = "REFERENCE"
        metric.parameters = {}

        spec = MetricQuerySpec(
            metric=metric,
            metric_id=1,
            tile_id=25,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2025, 12, 5), date(2025, 12, 11)),
            aggregation="AVG",
            value_column="cargo_weight",
            date_column="flight_date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(spec)

        # Add another metric to make it consolidatable
        metric2 = MagicMock(spec=Metric)
        metric2.id = 2
        metric2.name = "passenger_weight"
        metric2.type = "REFERENCE"
        metric2.parameters = {}

        spec2 = MetricQuerySpec(
            metric=metric2,
            metric_id=2,
            tile_id=25,
            start_date_type="30_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2025, 11, 12), date(2025, 12, 11)),
            aggregation="AVG",
            value_column="passenger_weight",
            date_column="flight_date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(spec2)

        consolidated_data = [
            {"date": "2025-12-05", "cargo_weight": 100.0, "passenger_weight": 200.0},
            {"date": "2025-12-06", "cargo_weight": 110.0, "passenger_weight": 210.0},
            {"date": "2025-12-07", "cargo_weight": 120.0, "passenger_weight": 220.0},
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # Results should be MetricSplitResult instances
        assert isinstance(results[1], MetricSplitResult)
        assert isinstance(results[2], MetricSplitResult)
        assert results[1].value is not None
        assert results[1].last_date is None  # Non-VALUE metrics don't get last_date


class TestValueMetricConsolidation:
    """Test suite for VALUE metric consolidation with last_date extraction.

    Based on production logs showing VALUE metrics being consolidated with
    REFERENCE metrics from the same table.
    """

    @pytest.fixture
    def manager(self):
        return SQLManager()

    def test_value_metric_extracts_last_date(self, manager):
        """VALUE metrics should extract last_date from consolidated results"""
        from src.services.service_sql_manager import MetricSplitResult

        table_key = TableKey("iceberg", "foundation", "cargo_tonnages_per_vehicle_type")
        group = ConsolidatedQueryGroup(table_key=table_key)

        # VALUE metric - should get last_date
        value_metric = MagicMock(spec=Metric)
        value_metric.id = 139
        value_metric.name = "passenger_sum_weight"
        value_metric.type = "VALUE"
        value_metric.parameters = {}

        value_spec = MetricQuerySpec(
            metric=value_metric,
            metric_id=139,
            tile_id=25,
            start_date_type="TODAY",
            time_resolution="DAY",
            date_range=(date(2025, 12, 10), date(2025, 12, 10)),
            aggregation="SUM",
            value_column="passenger_sum_weight",
            date_column="flight_date",
            where_clause=None,
            is_value_metric=True,  # This is a VALUE metric
        )
        group.add_metric(value_spec)

        # REFERENCE metric - 7-day average
        ref_metric = MagicMock(spec=Metric)
        ref_metric.id = 142
        ref_metric.name = "7-day Average"
        ref_metric.type = "REFERENCE"
        ref_metric.parameters = {}

        ref_spec = MetricQuerySpec(
            metric=ref_metric,
            metric_id=142,
            tile_id=25,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2025, 12, 4), date(2025, 12, 10)),
            aggregation="AVG",
            value_column="passenger_sum_weight",
            date_column="flight_date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(ref_spec)

        # Simulated consolidated data (like from production)
        consolidated_data = [
            {"date": "2025-12-04", "passenger_sum_weight": 200.0},
            {"date": "2025-12-05", "passenger_sum_weight": 210.0},
            {"date": "2025-12-06", "passenger_sum_weight": 220.0},
            {"date": "2025-12-07", "passenger_sum_weight": 230.0},
            {"date": "2025-12-08", "passenger_sum_weight": 240.0},
            {"date": "2025-12-09", "passenger_sum_weight": 250.0},
            {"date": "2025-12-10", "passenger_sum_weight": 273.07},  # Last date's value
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # VALUE metric should get value from last date and include last_date
        assert results[139].value == 273.07
        assert results[139].last_date == "2025-12-10"

        # REFERENCE metric should get AVG across date range, no last_date
        expected_avg = sum(d["passenger_sum_weight"] for d in consolidated_data) / len(consolidated_data)
        assert abs(results[142].value - expected_avg) < 0.01
        assert results[142].last_date is None

    def test_value_metric_aggregates_multiple_rows_for_same_date(self, manager):
        """VALUE metrics should aggregate ALL rows for the most recent date.

        This is the key fix for the bug where dashboard tiles showed different
        values than tile detail page. The tile detail uses DATA_HEALTH_CHECK
        which does GROUP BY date, while consolidated queries returned raw rows.
        Without proper aggregation, only one arbitrary row's value was used.
        """
        from src.services.service_sql_manager import MetricSplitResult

        table_key = TableKey("iceberg", "foundation", "cargo_tonnages")
        group = ConsolidatedQueryGroup(table_key=table_key)

        # VALUE metric with SUM aggregation
        value_metric = MagicMock(spec=Metric)
        value_metric.id = 1
        value_metric.name = "Total Weight"
        value_metric.type = "VALUE"
        value_metric.parameters = {}

        value_spec = MetricQuerySpec(
            metric=value_metric,
            metric_id=1,
            tile_id=10,
            start_date_type="TODAY",
            time_resolution="DAY",
            date_range=(date(2025, 12, 10), date(2025, 12, 10)),
            aggregation="SUM",
            value_column="weight",
            date_column="date",
            where_clause=None,
            is_value_metric=True,
        )
        group.add_metric(value_spec)

        # Add a reference metric so consolidation is possible
        ref_metric = MagicMock(spec=Metric)
        ref_metric.id = 2
        ref_metric.name = "7-day Avg"
        ref_metric.type = "REFERENCE"
        ref_metric.parameters = {}

        ref_spec = MetricQuerySpec(
            metric=ref_metric,
            metric_id=2,
            tile_id=10,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2025, 12, 4), date(2025, 12, 10)),
            aggregation="SUM",
            value_column="weight",
            date_column="date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(ref_spec)

        # Simulated consolidated data with MULTIPLE ROWS for the same date
        # This is the scenario that caused the bug - no GROUP BY in consolidated query
        consolidated_data = [
            {"date": "2025-12-04", "weight": 100.0},
            {"date": "2025-12-05", "weight": 110.0},
            {"date": "2025-12-10", "weight": 50.0},   # First row for max date
            {"date": "2025-12-10", "weight": 75.0},   # Second row for max date
            {"date": "2025-12-10", "weight": 125.0},  # Third row for max date
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # VALUE metric should SUM all 3 rows for 2025-12-10: 50 + 75 + 125 = 250
        # Before the fix, it would have returned just one of these values (e.g., 125)
        assert results[1].value == 250.0
        assert results[1].last_date == "2025-12-10"

    def test_value_metric_avg_aggregation_multiple_rows(self, manager):
        """VALUE metrics with AVG should average ALL rows for the most recent date."""
        from src.services.service_sql_manager import MetricSplitResult

        table_key = TableKey("iceberg", "foundation", "metrics")
        group = ConsolidatedQueryGroup(table_key=table_key)

        # VALUE metric with AVG aggregation
        value_metric = MagicMock(spec=Metric)
        value_metric.id = 1
        value_metric.name = "Average Weight"
        value_metric.type = "VALUE"
        value_metric.parameters = {}

        value_spec = MetricQuerySpec(
            metric=value_metric,
            metric_id=1,
            tile_id=10,
            start_date_type="TODAY",
            time_resolution="DAY",
            date_range=(date(2025, 12, 10), date(2025, 12, 10)),
            aggregation="AVG",
            value_column="weight",
            date_column="date",
            where_clause=None,
            is_value_metric=True,
        )
        group.add_metric(value_spec)

        # Add a reference metric so consolidation is possible
        ref_metric = MagicMock(spec=Metric)
        ref_metric.id = 2
        ref_metric.name = "Reference"
        ref_metric.type = "REFERENCE"
        ref_metric.parameters = {}

        ref_spec = MetricQuerySpec(
            metric=ref_metric,
            metric_id=2,
            tile_id=10,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2025, 12, 4), date(2025, 12, 10)),
            aggregation="SUM",
            value_column="weight",
            date_column="date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(ref_spec)

        # Multiple rows for max date
        consolidated_data = [
            {"date": "2025-12-04", "weight": 100.0},
            {"date": "2025-12-10", "weight": 60.0},
            {"date": "2025-12-10", "weight": 80.0},
            {"date": "2025-12-10", "weight": 100.0},
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # AVG of (60 + 80 + 100) / 3 = 80.0
        assert results[1].value == 80.0
        assert results[1].last_date == "2025-12-10"

    def test_has_value_metrics_flag_in_group(self, manager):
        """ConsolidatedQueryGroup should track has_value_metrics flag"""
        table_key = TableKey("iceberg", "foundation", "cargo_tonnages")
        group = ConsolidatedQueryGroup(table_key=table_key)

        # Add non-VALUE metric first
        ref_metric = MagicMock(spec=Metric)
        ref_metric.id = 1
        ref_metric.name = "Reference"
        ref_metric.type = "REFERENCE"
        ref_metric.parameters = {}

        ref_spec = MetricQuerySpec(
            metric=ref_metric,
            metric_id=1,
            tile_id=1,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2025, 12, 4), date(2025, 12, 10)),
            aggregation="SUM",
            value_column="weight",
            date_column="date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(ref_spec)
        assert group.has_value_metrics is False

        # Add VALUE metric
        value_metric = MagicMock(spec=Metric)
        value_metric.id = 2
        value_metric.name = "Value"
        value_metric.type = "VALUE"
        value_metric.parameters = {}

        value_spec = MetricQuerySpec(
            metric=value_metric,
            metric_id=2,
            tile_id=1,
            start_date_type="TODAY",
            time_resolution="DAY",
            date_range=(date(2025, 12, 10), date(2025, 12, 10)),
            aggregation="SUM",
            value_column="weight",
            date_column="date",
            where_clause=None,
            is_value_metric=True,
        )
        group.add_metric(value_spec)
        assert group.has_value_metrics is True


class TestPredictionMetricConsolidation:
    """Test suite for PREDICTION metric consolidation.

    PREDICTION metrics query the next day after effective_date and use
    prediction-specific parameters (prediction_table_name, etc.)
    """

    @pytest.fixture
    def manager(self):
        return SQLManager()

    def test_prediction_metrics_grouped_by_prediction_table(self, manager):
        """PREDICTION metrics should be grouped by prediction_table_name"""
        def create_metric(metric_id, metric_type, prediction_table=None):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = metric_type
            params = {
                "catalog": "iceberg",
                "db_schema": "foundation",
                "table_name": "base_table",  # Base table for VALUE metrics
                "value_column": "weight",
                "date_column": "flight_date",
                "aggregation": "SUM",
                "start_date": "TODAY",
            }
            if prediction_table:
                params["prediction_table_name"] = prediction_table
                params["prediction_value_column"] = "predicted_weight"
                params["prediction_date_column"] = "prediction_date"
            metric.parameters = params
            return metric

        metrics = [
            create_metric(1, "VALUE"),  # From base_table
            create_metric(2, "PREDICTION", "predictions_table"),  # From predictions_table
            create_metric(3, "PREDICTION", "predictions_table"),  # Same predictions_table
        ]

        # Allow VALUE and PREDICTION types
        groups = manager.group_metrics_by_table(
            metrics,
            datetime(2025, 12, 10),
            allowed_types=["VALUE", "PREDICTION"]
        )

        # Should have 2 groups: base_table (VALUE) and predictions_table (PREDICTION x2)
        assert len(groups) == 2

        # Check PREDICTION metrics are grouped together
        prediction_key = TableKey("iceberg", "foundation", "predictions_table")
        assert prediction_key in groups
        assert len(groups[prediction_key].metrics) == 2

    def test_prediction_date_range_is_next_day(self, manager):
        """PREDICTION metrics should query the day AFTER effective_date"""
        metric = MagicMock(spec=Metric)
        metric.id = 140
        metric.name = "passenger_sum_weight-prediction"
        metric.type = "PREDICTION"
        metric.parameters = {
            "catalog": "iceberg",
            "db_schema": "foundation",
            "table_name": "base_table",
            "prediction_table_name": "predictions_table",
            "prediction_value_column": "predicted_weight",
            "prediction_date_column": "prediction_date",
            "value_column": "weight",
            "date_column": "flight_date",
            "aggregation": "SUM",
            "start_date": "TODAY",
        }

        # Effective date is Dec 10, so PREDICTION should query Dec 11
        effective_date = datetime(2025, 12, 10)
        spec = manager._extract_metric_spec(metric, effective_date)

        assert spec is not None
        assert spec.date_range == (date(2025, 12, 11), date(2025, 12, 11))

    def test_prediction_returns_none_when_no_future_data(self, manager):
        """PREDICTION metrics should return None when querying future dates with no data"""
        from src.services.service_sql_manager import MetricSplitResult

        table_key = TableKey("iceberg", "foundation", "predictions_table")
        group = ConsolidatedQueryGroup(table_key=table_key)

        # PREDICTION metric querying Dec 11
        pred_metric = MagicMock(spec=Metric)
        pred_metric.id = 140
        pred_metric.name = "passenger_sum_weight-prediction"
        pred_metric.type = "PREDICTION"
        pred_metric.parameters = {}

        pred_spec = MetricQuerySpec(
            metric=pred_metric,
            metric_id=140,
            tile_id=25,
            start_date_type="TODAY",
            time_resolution="DAY",
            date_range=(date(2025, 12, 11), date(2025, 12, 11)),  # Tomorrow
            aggregation="SUM",
            value_column="predicted_weight",
            date_column="prediction_date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(pred_spec)

        # Another prediction to make it consolidatable
        pred_metric2 = MagicMock(spec=Metric)
        pred_metric2.id = 147
        pred_metric2.name = "cargo_sum_weight-prediction"
        pred_metric2.type = "PREDICTION"
        pred_metric2.parameters = {}

        pred_spec2 = MetricQuerySpec(
            metric=pred_metric2,
            metric_id=147,
            tile_id=26,
            start_date_type="TODAY",
            time_resolution="DAY",
            date_range=(date(2025, 12, 11), date(2025, 12, 11)),
            aggregation="SUM",
            value_column="cargo_predicted",
            date_column="prediction_date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(pred_spec2)

        # Data only goes up to Dec 10, but PREDICTION queries Dec 11
        consolidated_data = [
            {"date": "2025-12-09", "predicted_weight": 250.0, "cargo_predicted": 260.0},
            {"date": "2025-12-10", "predicted_weight": 273.07, "cargo_predicted": 267.21},
            # No Dec 11 data - predictions for tomorrow don't exist yet
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # Both PREDICTION metrics should return None (no data for Dec 11)
        assert results[140].value is None
        assert results[147].value is None


class TestRealWorldConsolidation:
    """Integration tests based on real production logs.

    These tests simulate the actual data flow observed in production,
    including multi-tile dashboards with VALUE, REFERENCE, and PREDICTION metrics.
    """

    @pytest.fixture
    def manager(self):
        return SQLManager()

    def test_cargo_tonnages_consolidation(self, manager):
        """Test consolidation scenario from cargo_tonnages_per_vehicle_type table.

        Based on production log showing:
        - 3 tiles (Passenger, Cargo, RFS Weight) sharing same table
        - Each tile has VALUE, PREDICTION, and REFERENCE metrics
        - 14 metrics consolidated into 1 query
        """
        from src.services.service_sql_manager import MetricSplitResult

        table_key = TableKey("iceberg", "foundation", "cargo_tonnages_per_vehicle_type_mb66p8")
        group = ConsolidatedQueryGroup(table_key=table_key)

        # Tile 25: Passenger Weight
        # VALUE metric
        m139 = MagicMock(spec=Metric)
        m139.id = 139
        m139.name = "passenger_sum_weight"
        m139.type = "VALUE"
        m139.parameters = {}

        group.add_metric(MetricQuerySpec(
            metric=m139, metric_id=139, tile_id=25,
            start_date_type="TODAY", time_resolution="DAY",
            date_range=(date(2026, 12, 10), date(2026, 12, 10)),
            aggregation="SUM", value_column="passenger_sum_weight",
            date_column="flight_date", where_clause=None, is_value_metric=True,
        ))

        # PREDICTION metric (queries next day)
        m140 = MagicMock(spec=Metric)
        m140.id = 140
        m140.name = "passenger_sum_weight-prediction"
        m140.type = "PREDICTION"
        m140.parameters = {}

        group.add_metric(MetricQuerySpec(
            metric=m140, metric_id=140, tile_id=25,
            start_date_type="TODAY", time_resolution="DAY",
            date_range=(date(2026, 12, 11), date(2026, 12, 11)),  # Next day
            aggregation="SUM", value_column="passenger_sum_weight",
            date_column="flight_date", where_clause=None, is_value_metric=False,
        ))

        # 7-day Average
        m142 = MagicMock(spec=Metric)
        m142.id = 142
        m142.name = "7-day Average"
        m142.type = "REFERENCE"
        m142.parameters = {}

        group.add_metric(MetricQuerySpec(
            metric=m142, metric_id=142, tile_id=25,
            start_date_type="7_DAY_AGO", time_resolution="DAY",
            date_range=(date(2026, 12, 4), date(2026, 12, 10)),
            aggregation="AVG", value_column="passenger_sum_weight",
            date_column="flight_date", where_clause=None, is_value_metric=False,
        ))

        # 30-day Average
        m144 = MagicMock(spec=Metric)
        m144.id = 144
        m144.name = "30-day Average"
        m144.type = "REFERENCE"
        m144.parameters = {}

        group.add_metric(MetricQuerySpec(
            metric=m144, metric_id=144, tile_id=25,
            start_date_type="30_DAY_AGO", time_resolution="DAY",
            date_range=(date(2026, 11, 11), date(2026, 12, 10)),
            aggregation="AVG", value_column="passenger_sum_weight",
            date_column="flight_date", where_clause=None, is_value_metric=False,
        ))

        # Tile 26: Cargo Weight - VALUE metric
        m146 = MagicMock(spec=Metric)
        m146.id = 146
        m146.name = "cargo_sum_weight"
        m146.type = "VALUE"
        m146.parameters = {}

        group.add_metric(MetricQuerySpec(
            metric=m146, metric_id=146, tile_id=26,
            start_date_type="TODAY", time_resolution="DAY",
            date_range=(date(2026, 12, 10), date(2026, 12, 10)),
            aggregation="SUM", value_column="cargo_sum_weight",
            date_column="flight_date", where_clause=None, is_value_metric=True,
        ))

        # Simulated data (90 rows in production, showing subset)
        consolidated_data = [
            {"date": "2026-11-11", "passenger_sum_weight": 232.02, "cargo_sum_weight": 303.28},
            {"date": "2026-11-20", "passenger_sum_weight": 240.0, "cargo_sum_weight": 280.0},
            {"date": "2026-12-01", "passenger_sum_weight": 250.0, "cargo_sum_weight": 270.0},
            {"date": "2026-12-04", "passenger_sum_weight": 215.0, "cargo_sum_weight": 265.0},
            {"date": "2026-12-05", "passenger_sum_weight": 220.0, "cargo_sum_weight": 260.0},
            {"date": "2026-12-06", "passenger_sum_weight": 225.0, "cargo_sum_weight": 268.0},
            {"date": "2026-12-07", "passenger_sum_weight": 218.0, "cargo_sum_weight": 262.0},
            {"date": "2026-12-08", "passenger_sum_weight": 222.0, "cargo_sum_weight": 264.0},
            {"date": "2026-12-09", "passenger_sum_weight": 228.0, "cargo_sum_weight": 266.0},
            {"date": "2026-12-10", "passenger_sum_weight": 273.07, "cargo_sum_weight": 267.21},
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # VALUE metrics: value from last date, with last_date
        assert results[139].value == 273.07
        assert results[139].last_date == "2026-12-10"
        assert results[146].value == 267.21
        assert results[146].last_date == "2026-12-10"

        # PREDICTION: No data for Dec 11
        assert results[140].value is None

        # 7-day Average (Dec 4-10): AVG of 7 values
        seven_day_values = [215.0, 220.0, 225.0, 218.0, 222.0, 228.0, 273.07]
        expected_7day_avg = sum(seven_day_values) / len(seven_day_values)
        assert abs(results[142].value - expected_7day_avg) < 0.01
        assert results[142].last_date is None  # Non-VALUE metrics don't get last_date

        # 30-day Average: AVG of all data in range
        thirty_day_values = [d["passenger_sum_weight"] for d in consolidated_data]
        expected_30day_avg = sum(thirty_day_values) / len(thirty_day_values)
        assert abs(results[144].value - expected_30day_avg) < 0.01

    def test_consolidation_with_allowed_types(self, manager):
        """Test that allowed_types parameter filters metric types correctly"""
        def create_metric(metric_id, metric_type):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = metric_type
            metric.parameters = {
                "catalog": "iceberg",
                "db_schema": "foundation",
                "table_name": "test_table",
                "value_column": "value",
                "date_column": "date",
                "aggregation": "SUM",
                "start_date": "TODAY",
            }
            return metric

        metrics = [
            create_metric(1, "VALUE"),
            create_metric(2, "REFERENCE"),
            create_metric(3, "PREDICTION"),
            create_metric(4, "CHART"),  # Should always be excluded
        ]

        # Test with VALUE, REFERENCE, PREDICTION allowed
        groups = manager.group_metrics_by_table(
            metrics,
            datetime(2025, 12, 10),
            allowed_types=["VALUE", "REFERENCE", "PREDICTION"]
        )

        assert len(groups) == 1
        group = list(groups.values())[0]
        assert len(group.metrics) == 3  # VALUE, REFERENCE, PREDICTION
        metric_ids = {spec.metric_id for spec in group.metrics}
        assert metric_ids == {1, 2, 3}

        # Test with only REFERENCE allowed (original behavior)
        groups_ref_only = manager.group_metrics_by_table(
            metrics,
            datetime(2025, 12, 10),
            allowed_types=["REFERENCE"]
        )

        assert len(groups_ref_only) == 1
        group_ref = list(groups_ref_only.values())[0]
        assert len(group_ref.metrics) == 1
        assert group_ref.metrics[0].metric_id == 2

    def test_metric_effective_dates_parameter(self, manager):
        """Test that metric_effective_dates allows per-metric reference dates"""
        def create_metric(metric_id):
            metric = MagicMock(spec=Metric)
            metric.id = metric_id
            metric.name = f"Metric {metric_id}"
            metric.type = "VALUE"
            metric.parameters = {
                "catalog": "iceberg",
                "db_schema": "foundation",
                "table_name": "test_table",
                "value_column": "value",
                "date_column": "date",
                "aggregation": "SUM",
                "start_date": "TODAY",
            }
            return metric

        metrics = [create_metric(1), create_metric(2)]

        # Metric 1 from tile with effective_date Dec 10
        # Metric 2 from tile with effective_date Dec 8 (older cached date)
        metric_effective_dates = {
            1: datetime(2025, 12, 10),
            2: datetime(2025, 12, 8),
        }

        groups = manager.group_metrics_by_table(
            metrics,
            datetime(2025, 12, 10),  # Fallback
            allowed_types=["VALUE"],
            metric_effective_dates=metric_effective_dates,
        )

        group = list(groups.values())[0]

        # Metric 1 should have date_range based on Dec 10
        spec1 = next(s for s in group.metrics if s.metric_id == 1)
        assert spec1.date_range == (date(2025, 12, 10), date(2025, 12, 10))

        # Metric 2 should have date_range based on Dec 8
        spec2 = next(s for s in group.metrics if s.metric_id == 2)
        assert spec2.date_range == (date(2025, 12, 8), date(2025, 12, 8))

        # Group's date range should span both
        assert group.min_date == date(2025, 12, 8)
        assert group.max_date == date(2025, 12, 10)

    def test_7_day_vs_15_day_reference_metrics_return_different_values(self, manager):
        """7-day and 15-day reference metrics should return different values.

        This regression test ensures that 15_DAY_AGO is correctly mapped to
        14 days back (15 days including today), not falling through to the
        7-day default.

        Bug: Previously, 15_DAY_AGO was not in the date_offsets dictionary,
        causing it to default to 7 days, making 7-day and 15-day metrics
        return identical values.
        """
        from src.services.service_sql_manager import MetricSplitResult

        table_key = TableKey("iceberg", "foundation", "cargo_tonnages")
        group = ConsolidatedQueryGroup(table_key=table_key)

        ref_date = datetime(2025, 12, 15)

        # 7-day REFERENCE metric
        metric_7day = MagicMock(spec=Metric)
        metric_7day.id = 1
        metric_7day.name = "7-day Average"
        metric_7day.type = "REFERENCE"
        metric_7day.parameters = {}

        spec_7day = MetricQuerySpec(
            metric=metric_7day,
            metric_id=1,
            tile_id=1,
            start_date_type="7_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2025, 12, 9), date(2025, 12, 15)),  # 7 days: Dec 9-15
            aggregation="AVG",
            value_column="weight",
            date_column="date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(spec_7day)

        # 15-day REFERENCE metric
        metric_15day = MagicMock(spec=Metric)
        metric_15day.id = 2
        metric_15day.name = "15-day Average"
        metric_15day.type = "REFERENCE"
        metric_15day.parameters = {}

        spec_15day = MetricQuerySpec(
            metric=metric_15day,
            metric_id=2,
            tile_id=1,
            start_date_type="15_DAY_AGO",
            time_resolution="DAY",
            date_range=(date(2025, 12, 1), date(2025, 12, 15)),  # 15 days: Dec 1-15
            aggregation="AVG",
            value_column="weight",
            date_column="date",
            where_clause=None,
            is_value_metric=False,
        )
        group.add_metric(spec_15day)

        # Simulated data: older data has lower values
        # This creates a scenario where 7-day avg != 15-day avg
        consolidated_data = [
            # Dec 1-8: older data with lower values (only in 15-day range)
            {"date": "2025-12-01", "weight": 100.0},
            {"date": "2025-12-02", "weight": 105.0},
            {"date": "2025-12-03", "weight": 110.0},
            {"date": "2025-12-04", "weight": 115.0},
            {"date": "2025-12-05", "weight": 120.0},
            {"date": "2025-12-06", "weight": 125.0},
            {"date": "2025-12-07", "weight": 130.0},
            {"date": "2025-12-08", "weight": 135.0},
            # Dec 9-15: more recent data with higher values (in both ranges)
            {"date": "2025-12-09", "weight": 200.0},
            {"date": "2025-12-10", "weight": 210.0},
            {"date": "2025-12-11", "weight": 220.0},
            {"date": "2025-12-12", "weight": 230.0},
            {"date": "2025-12-13", "weight": 240.0},
            {"date": "2025-12-14", "weight": 250.0},
            {"date": "2025-12-15", "weight": 260.0},
        ]

        results = manager.split_consolidated_results(group, consolidated_data)

        # 7-day average (Dec 9-15): higher values only
        # (200 + 210 + 220 + 230 + 240 + 250 + 260) / 7 = 230.0
        seven_day_values = [200.0, 210.0, 220.0, 230.0, 240.0, 250.0, 260.0]
        expected_7day_avg = sum(seven_day_values) / len(seven_day_values)

        # 15-day average (Dec 1-15): includes older lower values
        # Sum all 15 values / 15 = 170.0
        fifteen_day_values = [100.0, 105.0, 110.0, 115.0, 120.0, 125.0, 130.0, 135.0,
                              200.0, 210.0, 220.0, 230.0, 240.0, 250.0, 260.0]
        expected_15day_avg = sum(fifteen_day_values) / len(fifteen_day_values)

        assert results[1].value == expected_7day_avg  # 230.0
        assert results[2].value == expected_15day_avg  # 170.0

        # THE KEY ASSERTION: They must be different!
        assert results[1].value != results[2].value, \
            "7-day and 15-day reference metrics should return different values"

    def test_15_day_ago_date_range_computation(self, manager):
        """Verify 15_DAY_AGO computes correct date range (regression test)"""
        ref_date = datetime(2025, 12, 15)

        # This was failing before the fix - 15_DAY_AGO was not in date_offsets
        start, end = manager._compute_date_range("15_DAY_AGO", ref_date)

        # 15 days including today = 14 days back
        assert start == date(2025, 12, 1)
        assert end == date(2025, 12, 15)

        # Verify it's different from 7-day
        start_7day, end_7day = manager._compute_date_range("7_DAY_AGO", ref_date)
        assert start_7day == date(2025, 12, 9)  # 6 days back

        # The start dates must be different
        assert start != start_7day, \
            "15_DAY_AGO should have a different start date than 7_DAY_AGO"
