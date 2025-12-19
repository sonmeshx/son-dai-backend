"""
Tests for ChartStreamService - Dynamic Prediction Range
"""

from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from src.models.sql_metrics import Metric
from src.services.service_chart_stream import ChartStreamService


class TestCalculatePredictionDays:
    """Test suite for _calculate_prediction_days method"""

    @pytest.fixture
    def service(self):
        """ChartStreamService instance with mocked NATS service"""
        mock_nats = MagicMock()
        return ChartStreamService(nats_service=mock_nats)

    # ========== Explicit prediction_days Tests ==========

    def test_explicit_prediction_days_used(self, service):
        """When prediction_days is explicitly provided, use it"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 1, 7)  # 7 days historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=14)
        assert result == 14

    def test_explicit_prediction_days_minimum(self, service):
        """Minimum explicit value of 1 should be respected"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 1, 31)  # 31 days historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=1)
        assert result == 1

    def test_explicit_prediction_days_maximum(self, service):
        """Maximum explicit value of 30 should be respected"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 1, 7)  # 7 days historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=30)
        assert result == 30

    # ========== Auto-calculation Tests (prediction_days=None) ==========

    def test_auto_calculate_week_view(self, service):
        """Week view (7 days) should return 7 days prediction"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 1, 7)  # 7 days historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=None)
        assert result == 7

    def test_auto_calculate_month_view_28_days(self, service):
        """Month view (28 days) should return 28 days prediction"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 1, 28)  # 28 days historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=None)
        assert result == 28

    def test_auto_calculate_month_view_30_days(self, service):
        """30 days historical should return 30 days prediction"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 1, 30)  # 30 days historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=None)
        assert result == 30

    def test_auto_calculate_caps_at_30_days(self, service):
        """Historical range > 30 days should cap prediction at 30 days"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 2, 15)  # 46 days historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=None)
        assert result == 30

    def test_auto_calculate_14_days(self, service):
        """14 days historical should return 14 days prediction"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 1, 14)  # 14 days historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=None)
        assert result == 14

    def test_auto_calculate_single_day(self, service):
        """Single day (same start/end) should return 1 day prediction"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 1, 1)  # 1 day historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=None)
        assert result == 1

    def test_auto_calculate_90_days_caps(self, service):
        """90 days historical should cap at 30 days prediction"""
        start_dt = datetime(2024, 1, 1)
        end_dt = datetime(2024, 3, 31)  # ~90 days historical

        result = service._calculate_prediction_days(start_dt, end_dt, prediction_days=None)
        assert result == 30


class TestGenerateChartQueryPredictionRange:
    """Test suite for _generate_chart_query with dynamic prediction range"""

    @pytest.fixture
    def service(self):
        """ChartStreamService instance with mocked NATS service"""
        mock_nats = MagicMock()
        return ChartStreamService(nats_service=mock_nats)

    @pytest.fixture
    def prediction_metric(self):
        """Mock CHART metric with prediction parameters"""
        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "Revenue Chart"
        metric.type = "CHART"
        metric.sql_query_template = "PREDICTION"
        metric.parameters = {
            "catalog": "test_catalog",
            "db_schema": "test_schema",
            "table_name": "revenue",
            "value_column": "amount",
            "date_column": "date",
            "aggregation": "SUM",
            "where_clause": "",
            "time_resolution": "DAY",
            "prediction_table_name": "revenue_predictions",
            "prediction_value_column": "predicted_amount",
            "prediction_date_column": "prediction_date",
        }
        return metric

    def test_default_prediction_range_week_view(self, service, prediction_metric):
        """Week view without explicit prediction_days should use 7 days"""
        sql = service._generate_chart_query(
            prediction_metric,
            "2024-01-01",
            "2024-01-07",  # 7 days
            prediction_days=None,
        )

        # Should contain prediction end date 7 days after end_date
        assert "2024-01-08" in sql  # pred_start (day after end_date)
        assert "2024-01-14" in sql  # pred_end (7 days after end_date)

    def test_default_prediction_range_month_view(self, service, prediction_metric):
        """Month view without explicit prediction_days should use 28 days"""
        sql = service._generate_chart_query(
            prediction_metric,
            "2024-01-01",
            "2024-01-28",  # 28 days
            prediction_days=None,
        )

        # Should contain prediction end date 28 days after end_date
        assert "2024-01-29" in sql  # pred_start
        assert "2024-02-25" in sql  # pred_end (28 days after end_date)

    def test_explicit_30_day_prediction(self, service, prediction_metric):
        """Explicit 30-day prediction should be respected"""
        sql = service._generate_chart_query(
            prediction_metric,
            "2024-01-01",
            "2024-01-07",  # 7 days historical
            prediction_days=30,  # But request 30 days prediction
        )

        # Should contain prediction end date 30 days after end_date
        assert "2024-01-08" in sql  # pred_start
        assert "2024-02-06" in sql  # pred_end (30 days after end_date)

    def test_capped_prediction_for_long_range(self, service, prediction_metric):
        """Long historical range should cap prediction at 30 days"""
        sql = service._generate_chart_query(
            prediction_metric,
            "2024-01-01",
            "2024-03-31",  # 91 days historical
            prediction_days=None,
        )

        # Should contain prediction end date 30 days after end_date (capped)
        assert "2024-04-01" in sql  # pred_start
        assert "2024-04-30" in sql  # pred_end (30 days - capped)

    def test_historical_query_no_prediction_table(self, service):
        """Without prediction table, should generate historical-only query"""
        metric = MagicMock(spec=Metric)
        metric.parameters = {
            "catalog": "test_catalog",
            "db_schema": "test_schema",
            "table_name": "revenue",
            "value_column": "amount",
            "date_column": "date",
            "aggregation": "SUM",
            "where_clause": "",
            "time_resolution": "DAY",
            # No prediction_table_name
        }
        metric.sql_query_template = "VALUE"  # Not PREDICTION template

        sql = service._generate_chart_query(
            metric,
            "2024-01-01",
            "2024-01-07",
            prediction_days=7,
        )

        # Should NOT contain prediction data CTE
        assert "prediction_data" not in sql
        assert "FULL OUTER JOIN" not in sql

    def test_backward_compatibility_defaults_to_historical_range(self, service, prediction_metric):
        """When prediction_days is None, should default to historical range (capped at 30)"""
        # 14 days historical
        sql = service._generate_chart_query(
            prediction_metric,
            "2024-01-01",
            "2024-01-14",
            prediction_days=None,
        )

        # pred_end should be 14 days after end_date
        assert "2024-01-15" in sql  # pred_start
        assert "2024-01-28" in sql  # pred_end (14 days)


class TestDateValidation:
    """Test suite for date validation in _generate_chart_query"""

    @pytest.fixture
    def service(self):
        """ChartStreamService instance with mocked NATS service"""
        mock_nats = MagicMock()
        return ChartStreamService(nats_service=mock_nats)

    @pytest.fixture
    def metric(self):
        """Mock CHART metric"""
        metric = MagicMock(spec=Metric)
        metric.parameters = {
            "catalog": "test_catalog",
            "db_schema": "test_schema",
            "table_name": "revenue",
            "value_column": "amount",
            "date_column": "date",
            "aggregation": "SUM",
            "time_resolution": "DAY",
        }
        metric.sql_query_template = "VALUE"
        return metric

    def test_invalid_start_date_format(self, service, metric):
        """Invalid start_date format should raise ValueError"""
        with pytest.raises(ValueError) as exc_info:
            service._generate_chart_query(metric, "invalid", "2024-01-07")

        assert "Invalid date format" in str(exc_info.value)

    def test_invalid_end_date_format(self, service, metric):
        """Invalid end_date format should raise ValueError"""
        with pytest.raises(ValueError) as exc_info:
            service._generate_chart_query(metric, "2024-01-01", "not-a-date")

        assert "Invalid date format" in str(exc_info.value)

    def test_valid_date_format(self, service, metric):
        """Valid YYYY-MM-DD format should work"""
        sql = service._generate_chart_query(metric, "2024-01-01", "2024-01-07")
        assert "2024-01-01" in sql
        assert "2024-01-07" in sql
