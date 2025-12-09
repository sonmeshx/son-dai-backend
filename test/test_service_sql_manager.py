"""
Tests for SQLManager - Query Consolidation Service

Tests the "fetch wide, filter locally" approach:
1. Group metrics by table
2. Generate consolidated SELECT * query with widest date range
3. Parse response and split results per metric
"""

from datetime import datetime, timedelta, date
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
            today = datetime.now().date()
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

        today = datetime.now().date()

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

        groups = manager.group_metrics_by_table(metrics, datetime.now())

        assert len(groups) == 2  # Two different tables

        # Find the fct_revenue group
        revenue_key = TableKey("trino", "dbt_marts", "fct_revenue")
        assert revenue_key in groups
        assert len(groups[revenue_key].metrics) == 2

    def test_generate_consolidated_query(self, manager):
        """Should generate a valid consolidated query"""
        table_key = TableKey("trino", "dbt_marts", "fct_revenue")
        group = ConsolidatedQueryGroup(table_key=table_key)

        today = datetime.now().date()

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
        assert results[1] == 400.0
        # Metric 2 (Dec 1-8): 8 days * 100 = 800
        assert results[2] == 800.0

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
        assert results[1] == 1100.0

        # Metric 2 (AVG): 1100 / 7 days = 157.14...
        assert abs(results[2] - 157.14285714285714) < 0.001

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

        groups = manager.group_metrics_by_table(metrics, datetime.now())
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

        groups = manager.group_metrics_by_table([metric], datetime.now())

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

        groups = manager.group_metrics_by_table([metric], datetime.now())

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

        groups = manager.group_metrics_by_table([metric], datetime.now())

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

        groups = manager.group_metrics_by_table([metric1, metric2], datetime.now())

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

        groups = manager.group_metrics_by_table([metric], datetime.now())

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

        groups = manager.group_metrics_by_table(metrics, datetime.now())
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

        groups = manager.group_metrics_by_table(metrics, datetime.now())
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

        groups = manager.group_metrics_by_table(metrics, datetime.now())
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

        groups = manager.group_metrics_by_table(metrics, datetime.now())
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

        assert results[1] is None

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
        assert results[1] is None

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
        assert results[1] is None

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

        groups = manager.group_metrics_by_table(metrics, datetime.now())

        # Only REFERENCE metrics should be grouped
        assert len(groups) == 1
        group = list(groups.values())[0]
        assert len(group.metrics) == 2
        assert all(spec.metric_id in [3, 4] for spec in group.metrics)
