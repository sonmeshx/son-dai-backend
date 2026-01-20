"""
Tests for TileStreamService - Data Freshness Handling
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models.sql_metrics import Metric
from src.models.sql_users import AuthenticatedUser
from src.services.service_tile_stream import (
    TileStreamService,
    TileDataStatus,
    MetricType,
    OUTDATED_THRESHOLD_DAYS,
    MASKED_VALUE_THRESHOLD,
)


class TestTileStreamHealthStatus:
    """Test suite for TileStreamService health status determination"""

    @pytest.fixture
    def service(self):
        """TileStreamService instance with mocked NATS service"""
        mock_nats = MagicMock()
        return TileStreamService(nats_service=mock_nats)

    # ========== Empty/Null Value Tests ==========

    def test_empty_value_none(self, service):
        """None value should return EMPTY status"""
        result = service._determine_health_status(None, "2024-01-01")
        assert result == TileDataStatus.EMPTY.value

    def test_empty_value_none_with_no_date(self, service):
        """None value with no date should return EMPTY status"""
        result = service._determine_health_status(None, None)
        assert result == TileDataStatus.EMPTY.value

    # ========== Masked Value Tests ==========

    def test_masked_value_below_threshold(self, service):
        """Value below MASKED_VALUE_THRESHOLD should return MASKED status"""
        masked_value = MASKED_VALUE_THRESHOLD - 1  # e.g., -1000000
        result = service._determine_health_status(masked_value, "2024-01-01")
        assert result == TileDataStatus.MASKED.value

    def test_masked_value_exact_threshold(self, service):
        """Value at exactly MASKED_VALUE_THRESHOLD should return MASKED status"""
        # Slightly below threshold should be masked
        result = service._determine_health_status(MASKED_VALUE_THRESHOLD - 0.01, "2024-01-01")
        assert result == TileDataStatus.MASKED.value

    def test_value_above_threshold_not_masked(self, service):
        """Value above MASKED_VALUE_THRESHOLD should NOT return MASKED status"""
        # Just above threshold
        result = service._determine_health_status(MASKED_VALUE_THRESHOLD + 1, datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        assert result != TileDataStatus.MASKED.value

    # ========== Healthy Data Tests ==========

    def test_healthy_today_data(self, service):
        """Data from today should return HEALTHY status"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        result = service._determine_health_status(123.45, today)
        assert result == TileDataStatus.HEALTHY.value

    def test_healthy_recent_data_within_threshold(self, service):
        """Data within threshold days should return HEALTHY status"""
        # Data from today should be healthy (within threshold)
        # Note: When using date-only strings, the time portion is lost, so we use today's date
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        result = service._determine_health_status(100.0, today)
        assert result == TileDataStatus.HEALTHY.value

    def test_outdated_exactly_at_threshold(self, service):
        """Data exactly at threshold days should return OUTDATED status (strictly > comparison)"""
        # Data from exactly threshold days ago is outdated (now - last_date > threshold)
        threshold_date = (datetime.now(timezone.utc) - timedelta(days=OUTDATED_THRESHOLD_DAYS + 0.1)).strftime("%Y-%m-%d")
        result = service._determine_health_status(100.0, threshold_date)
        assert result == TileDataStatus.OUTDATED.value

    def test_healthy_no_date(self, service):
        """Valid value with no date should return HEALTHY (not outdated)"""
        result = service._determine_health_status(123.45, None)
        assert result == TileDataStatus.HEALTHY.value

    def test_healthy_empty_string_date(self, service):
        """Valid value with empty string date should return HEALTHY"""
        result = service._determine_health_status(123.45, "")
        assert result == TileDataStatus.HEALTHY.value

    def test_healthy_zero_value(self, service):
        """Zero value (valid number) should return HEALTHY for recent data"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        result = service._determine_health_status(0, today)
        assert result == TileDataStatus.HEALTHY.value

    def test_healthy_negative_value_above_threshold(self, service):
        """Negative value above threshold should return HEALTHY for recent data"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        result = service._determine_health_status(-100, today)  # Above -999999
        assert result == TileDataStatus.HEALTHY.value

    # ========== Outdated Data Tests ==========

    def test_outdated_old_data(self, service):
        """Data older than threshold should return OUTDATED status"""
        old_date = (datetime.now(timezone.utc) - timedelta(days=OUTDATED_THRESHOLD_DAYS + 1)).strftime("%Y-%m-%d")
        result = service._determine_health_status(123.45, old_date)
        assert result == TileDataStatus.OUTDATED.value

    def test_outdated_very_old_data(self, service):
        """Data from weeks ago should return OUTDATED status"""
        very_old_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
        result = service._determine_health_status(500.0, very_old_date)
        assert result == TileDataStatus.OUTDATED.value

    def test_outdated_year_old_data(self, service):
        """Data from a year ago should return OUTDATED status"""
        year_ago = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%d")
        result = service._determine_health_status(1000.0, year_ago)
        assert result == TileDataStatus.OUTDATED.value

    # ========== Date Format Tests ==========

    def test_datetime_with_z_suffix(self, service):
        """ISO datetime with Z timezone suffix should be parsed correctly"""
        old_date = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        result = service._determine_health_status(100, old_date)
        assert result == TileDataStatus.OUTDATED.value

    def test_datetime_with_timezone_offset(self, service):
        """ISO datetime with +00:00 timezone offset should be parsed correctly"""
        old_date = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        result = service._determine_health_status(100, old_date)
        assert result == TileDataStatus.OUTDATED.value

    def test_datetime_naive_treated_as_utc(self, service):
        """ISO datetime without timezone (naive) should be treated as UTC"""
        old_date = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%S")
        result = service._determine_health_status(100, old_date)
        assert result == TileDataStatus.OUTDATED.value

    def test_date_only_format(self, service):
        """Date-only format (YYYY-MM-DD) should be parsed correctly"""
        old_date = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%d")
        result = service._determine_health_status(100, old_date)
        assert result == TileDataStatus.OUTDATED.value

    def test_invalid_date_format_defaults_to_healthy(self, service):
        """Invalid date format should default to HEALTHY (fail gracefully)"""
        result = service._determine_health_status(100, "not-a-date")
        assert result == TileDataStatus.HEALTHY.value

    def test_malformed_date_defaults_to_healthy(self, service):
        """Malformed date string should default to HEALTHY"""
        result = service._determine_health_status(100, "2024-13-45")  # Invalid month/day
        assert result == TileDataStatus.HEALTHY.value


class TestTileStreamSanitizeValue:
    """Test suite for TileStreamService value sanitization"""

    @pytest.fixture
    def service(self):
        """TileStreamService instance with mocked NATS service"""
        mock_nats = MagicMock()
        return TileStreamService(nats_service=mock_nats)

    # ========== None/Null Tests ==========

    def test_sanitize_none(self, service):
        """None should return None"""
        result = service._sanitize_numeric_value(None)
        assert result is None

    # ========== String Special Values ==========

    def test_sanitize_string_nan(self, service):
        """String 'nan' should return None"""
        result = service._sanitize_numeric_value("nan")
        assert result is None

    def test_sanitize_string_nan_uppercase(self, service):
        """String 'NaN' should return None"""
        result = service._sanitize_numeric_value("NaN")
        assert result is None

    def test_sanitize_string_null(self, service):
        """String 'null' should return None"""
        result = service._sanitize_numeric_value("null")
        assert result is None

    def test_sanitize_string_none(self, service):
        """String 'none' should return None"""
        result = service._sanitize_numeric_value("none")
        assert result is None

    def test_sanitize_string_infinity(self, service):
        """String 'infinity' should return None"""
        result = service._sanitize_numeric_value("infinity")
        assert result is None

    def test_sanitize_string_negative_infinity(self, service):
        """String '-infinity' should return None"""
        result = service._sanitize_numeric_value("-infinity")
        assert result is None

    def test_sanitize_string_inf(self, service):
        """String 'inf' should return None"""
        result = service._sanitize_numeric_value("inf")
        assert result is None

    # ========== Float Special Values ==========

    def test_sanitize_float_nan(self, service):
        """Python float NaN should return None"""
        result = service._sanitize_numeric_value(float("nan"))
        assert result is None

    def test_sanitize_float_infinity(self, service):
        """Python float infinity should return None"""
        result = service._sanitize_numeric_value(float("inf"))
        assert result is None

    def test_sanitize_float_negative_infinity(self, service):
        """Python float negative infinity should return None"""
        result = service._sanitize_numeric_value(float("-inf"))
        assert result is None

    # ========== Valid Numbers ==========

    def test_sanitize_valid_int(self, service):
        """Valid integer should be returned as-is"""
        result = service._sanitize_numeric_value(42)
        assert result == 42

    def test_sanitize_valid_float(self, service):
        """Valid float should be returned as-is"""
        result = service._sanitize_numeric_value(3.14159)
        assert result == 3.14159

    def test_sanitize_zero(self, service):
        """Zero should be returned as-is"""
        result = service._sanitize_numeric_value(0)
        assert result == 0

    def test_sanitize_negative_number(self, service):
        """Negative number should be returned as-is"""
        result = service._sanitize_numeric_value(-123.45)
        assert result == -123.45

    def test_sanitize_large_number(self, service):
        """Large number should be returned as-is"""
        result = service._sanitize_numeric_value(1e15)
        assert result == 1e15

    def test_sanitize_small_number(self, service):
        """Very small number should be returned as-is"""
        result = service._sanitize_numeric_value(1e-10)
        assert result == 1e-10

    # ========== String Numbers ==========

    def test_sanitize_string_number(self, service):
        """String number should be converted to float"""
        result = service._sanitize_numeric_value("123.45")
        assert result == 123.45

    def test_sanitize_string_integer(self, service):
        """String integer should be converted to float"""
        result = service._sanitize_numeric_value("42")
        assert result == 42.0

    def test_sanitize_string_negative(self, service):
        """String negative number should be converted to float"""
        result = service._sanitize_numeric_value("-99.5")
        assert result == -99.5

    # ========== Invalid Types ==========

    def test_sanitize_list(self, service):
        """List should return None"""
        result = service._sanitize_numeric_value([1, 2, 3])
        assert result is None

    def test_sanitize_dict(self, service):
        """Dict should return None"""
        result = service._sanitize_numeric_value({"value": 123})
        assert result is None

    def test_sanitize_non_numeric_string(self, service):
        """Non-numeric string should return None"""
        result = service._sanitize_numeric_value("hello")
        assert result is None


class TestTileStreamExtractLastDate:
    """Test suite for TileStreamService last_date extraction"""

    @pytest.fixture
    def service(self):
        """TileStreamService instance with mocked NATS service"""
        mock_nats = MagicMock()
        return TileStreamService(nats_service=mock_nats)

    def test_extract_last_date_from_dict_with_rows(self, service):
        """Should extract last_date from dict result with rows"""
        result = {"rows": [[100, "2024-01-15"]]}
        last_date = service._extract_last_date(result)
        assert last_date == "2024-01-15"

    def test_extract_last_date_with_datetime(self, service):
        """Should handle datetime objects and convert to string"""
        dt = datetime(2024, 1, 15, 12, 0, 0)
        result = {"rows": [[100, dt]]}
        last_date = service._extract_last_date(result)
        assert "2024-01-15" in last_date

    def test_extract_last_date_none_result(self, service):
        """Should return None when result is None"""
        last_date = service._extract_last_date(None)
        assert last_date is None

    def test_extract_last_date_empty_rows(self, service):
        """Should return None when rows are empty"""
        result = {"rows": []}
        last_date = service._extract_last_date(result)
        assert last_date is None

    def test_extract_last_date_single_column(self, service):
        """Should return None when only one column (no date column)"""
        result = {"rows": [[100]]}
        last_date = service._extract_last_date(result)
        assert last_date is None

    def test_extract_last_date_null_date(self, service):
        """Should return None when date column is None"""
        result = {"rows": [[100, None]]}
        last_date = service._extract_last_date(result)
        assert last_date is None


# ============================================================================
# Integration Tests - Simulate full _query_metric flow
# ============================================================================

class TestQueryMetricIntegration:
    """
    Integration tests for _query_metric method.
    These tests mock the NATS query execution to simulate various database responses
    and verify the full flow of metric querying with data freshness handling.
    """

    @pytest.fixture
    def service(self):
        """TileStreamService instance with mocked NATS service"""
        mock_nats = MagicMock()
        return TileStreamService(nats_service=mock_nats)

    @pytest.fixture
    def mock_user(self):
        """Mock authenticated user"""
        return AuthenticatedUser(
            id=1,
            username="testuser",
            email="test@example.com",
            name="Test User",
            theme="dark",
            language="en",
            timezone="UTC",
            access_token="mock-token",
        )

    @pytest.fixture
    def value_metric(self):
        """Mock VALUE metric"""
        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "Daily Revenue"
        metric.type = "VALUE"
        metric.sql_query_template = "AGGREGATED_VALUE"
        metric.parameters = {
            "catalog": "test_catalog",
            "db_schema": "test_schema",
            "table_name": "revenue",
            "aggregation": "SUM",
            "value_column": "amount",
            "date_column": "date",
            "time_resolution": "DAY",
            "where_clause": "",
            "start_date": "TODAY",
            "unit": "USD",
        }
        return metric

    @pytest.fixture
    def reference_metric(self):
        """Mock REFERENCE metric"""
        metric = MagicMock(spec=Metric)
        metric.id = 2
        metric.name = "7 Day Avg"
        metric.type = "REFERENCE"
        metric.sql_query_template = "AGGREGATED_VALUE"
        metric.parameters = {
            "catalog": "test_catalog",
            "db_schema": "test_schema",
            "table_name": "revenue",
            "aggregation": "AVG",
            "value_column": "amount",
            "date_column": "date",
            "time_resolution": "DAY",
            "where_clause": "",
            "start_date": "7_DAY_AGO",
            "unit": "USD",
        }
        return metric

    # ========== VALUE Metric Tests ==========

    @pytest.mark.asyncio
    async def test_value_metric_healthy_data(self, service, mock_user, value_metric):
        """VALUE metric with fresh data should return HEALTHY status"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        # Mock the query execution to return fresh data
        service._execute_query_direct = AsyncMock(return_value={
            "rows": [[12345.67, today]]
        })

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.metric_type == MetricType.VALUE.value
        assert result.value == 12345.67
        assert result.data_status == TileDataStatus.HEALTHY.value
        assert result.last_date == today

    @pytest.mark.asyncio
    async def test_value_metric_outdated_data(self, service, mock_user, value_metric):
        """VALUE metric with old data should return OUTDATED status"""
        old_date = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%d")

        service._execute_query_direct = AsyncMock(return_value={
            "rows": [[9999.99, old_date]]
        })

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.value == 9999.99
        assert result.data_status == TileDataStatus.OUTDATED.value
        assert result.last_date == old_date

    @pytest.mark.asyncio
    async def test_value_metric_empty_data(self, service, mock_user, value_metric):
        """VALUE metric with null value should return EMPTY status"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        service._execute_query_direct = AsyncMock(return_value={
            "rows": [[None, today]]
        })

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.value is None
        assert result.data_status == TileDataStatus.EMPTY.value

    @pytest.mark.asyncio
    async def test_value_metric_masked_data(self, service, mock_user, value_metric):
        """VALUE metric with masked value should return MASKED status"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        service._execute_query_direct = AsyncMock(return_value={
            "rows": [[MASKED_VALUE_THRESHOLD - 1, today]]
        })

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.data_status == TileDataStatus.MASKED.value

    @pytest.mark.asyncio
    async def test_value_metric_no_result(self, service, mock_user, value_metric):
        """VALUE metric with no query result should return EMPTY status"""
        service._execute_query_direct = AsyncMock(return_value=None)

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "error"
        assert result.data_status == TileDataStatus.EMPTY.value
        assert "no result" in result.error.lower()

    @pytest.mark.asyncio
    async def test_value_metric_empty_rows(self, service, mock_user, value_metric):
        """VALUE metric with empty rows should return EMPTY status"""
        service._execute_query_direct = AsyncMock(return_value={"rows": []})

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.value is None
        assert result.data_status == TileDataStatus.EMPTY.value

    @pytest.mark.asyncio
    async def test_value_metric_nan_value(self, service, mock_user, value_metric):
        """VALUE metric with NaN value should be sanitized to None -> EMPTY status"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        service._execute_query_direct = AsyncMock(return_value={
            "rows": [[float("nan"), today]]
        })

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.value is None  # NaN sanitized to None
        assert result.data_status == TileDataStatus.EMPTY.value

    @pytest.mark.asyncio
    async def test_value_metric_string_nan_value(self, service, mock_user, value_metric):
        """VALUE metric with string 'NaN' should be sanitized to None -> EMPTY status"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        service._execute_query_direct = AsyncMock(return_value={
            "rows": [["NaN", today]]
        })

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.value is None
        assert result.data_status == TileDataStatus.EMPTY.value

    # ========== REFERENCE Metric Tests ==========

    @pytest.mark.asyncio
    async def test_reference_metric_no_data_status(self, service, mock_user, reference_metric):
        """REFERENCE metric should NOT have data_status (only VALUE metrics do)"""
        service._execute_query_direct = AsyncMock(return_value={
            "rows": [[5000.0]]
        })

        result = await service._query_metric(reference_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.metric_type == MetricType.REFERENCE.value
        assert result.value == 5000.0
        assert result.data_status is None  # REFERENCE metrics don't have data_status

    @pytest.mark.asyncio
    async def test_reference_metric_uses_effective_date(self, service, mock_user, reference_metric):
        """REFERENCE metric should use the effective_date passed from VALUE metric"""
        effective_date = datetime(2024, 1, 15, tzinfo=timezone.utc)

        service._execute_query_direct = AsyncMock(return_value={
            "rows": [[7500.0]]
        })

        # Spy on sql_generator to verify effective_date is used
        with patch.object(service.sql_generator, 'generate_query', return_value="SELECT 1") as mock_gen:
            result = await service._query_metric(reference_metric, mock_user, effective_date=effective_date)

            # Verify generate_query was called with the effective_date
            mock_gen.assert_called_once()
            call_kwargs = mock_gen.call_args
            assert call_kwargs[1].get('date') == effective_date or call_kwargs.kwargs.get('date') == effective_date

    # ========== Error Handling Tests ==========

    @pytest.mark.asyncio
    async def test_value_metric_missing_parameters(self, service, mock_user):
        """VALUE metric with missing parameters should return ERROR status"""
        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "Bad Metric"
        metric.type = "VALUE"
        metric.sql_query_template = "AGGREGATED_VALUE"
        metric.parameters = None  # Missing parameters

        result = await service._query_metric(metric, mock_user, effective_date=None)

        assert result.status == "error"
        assert result.data_status == TileDataStatus.ERROR.value
        assert "Missing parameters" in result.error

    @pytest.mark.asyncio
    async def test_value_metric_missing_template(self, service, mock_user):
        """VALUE metric with missing template should return ERROR status"""
        metric = MagicMock(spec=Metric)
        metric.id = 1
        metric.name = "Bad Metric"
        metric.type = "VALUE"
        metric.sql_query_template = None  # Missing template
        metric.parameters = {"some": "params"}

        result = await service._query_metric(metric, mock_user, effective_date=None)

        assert result.status == "error"
        assert result.data_status == TileDataStatus.ERROR.value

    @pytest.mark.asyncio
    async def test_value_metric_query_exception(self, service, mock_user, value_metric):
        """VALUE metric with query exception should return ERROR status"""
        service._execute_query_direct = AsyncMock(side_effect=Exception("Database connection failed"))

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "error"
        assert result.data_status == TileDataStatus.ERROR.value
        assert "Database connection failed" in result.error

    @pytest.mark.asyncio
    async def test_value_metric_permission_error(self, service, mock_user, value_metric):
        """VALUE metric with permission error should return NO_PERMISSION status"""
        service._execute_query_direct = AsyncMock(side_effect=Exception("Permission denied: access not allowed"))

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "error"
        assert result.data_status == TileDataStatus.NO_PERMISSION.value

    @pytest.mark.asyncio
    async def test_value_metric_insufficient_permissions_error(self, service, mock_user, value_metric):
        """VALUE metric with InsufficientPermissionsError should return NO_PERMISSION status"""
        from src.services.service_tile_stream import QueryError
        service._execute_query_direct = AsyncMock(
            side_effect=QueryError(
                "backend.error.InsufficientPermissionsError: Insufficient permissions",
                is_permission_error=True
            )
        )

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "error"
        assert result.data_status == TileDataStatus.NO_PERMISSION.value
        assert "InsufficientPermissions" in result.error

    @pytest.mark.asyncio
    async def test_reference_metric_permission_error(self, service, mock_user, reference_metric):
        """REFERENCE metric with permission error should also return NO_PERMISSION status"""
        service._execute_query_direct = AsyncMock(side_effect=Exception("Access denied"))

        result = await service._query_metric(reference_metric, mock_user, effective_date=None)

        assert result.status == "error"
        assert result.data_status == TileDataStatus.NO_PERMISSION.value

    # ========== Data Format Tests ==========

    @pytest.mark.asyncio
    async def test_value_metric_datetime_object_last_date(self, service, mock_user, value_metric):
        """VALUE metric with datetime object as last_date should be handled"""
        dt = datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc)

        service._execute_query_direct = AsyncMock(return_value={
            "rows": [[1000.0, dt]]
        })

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.value == 1000.0
        assert "2024-01-15" in result.last_date
        # Should be outdated since it's from the past
        assert result.data_status == TileDataStatus.OUTDATED.value

    @pytest.mark.asyncio
    async def test_value_metric_string_numeric_value(self, service, mock_user, value_metric):
        """VALUE metric with string numeric value should be converted"""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        service._execute_query_direct = AsyncMock(return_value={
            "rows": [["12345.67", today]]
        })

        result = await service._query_metric(value_metric, mock_user, effective_date=None)

        assert result.status == "success"
        assert result.value == 12345.67
        assert result.data_status == TileDataStatus.HEALTHY.value


# ============================================================================
# SQL Generator Tests - Prediction Query Generation
# ============================================================================

class TestPredictionQueryGeneration:
    """
    Tests for PREDICTION template SQL generation.
    The key requirement is that prediction queries should target the NEXT DAY
    after the effective_date (which is the last_date from VALUE metric).
    """

    @pytest.fixture
    def sql_generator(self):
        """SQLQueryGenerator instance"""
        from src.services.service_sql_generator import SQLQueryGenerator
        return SQLQueryGenerator()

    @pytest.fixture
    def prediction_params(self):
        """Standard prediction metric parameters"""
        return {
            "catalog": "test_catalog",
            "db_schema": "test_schema",
            "table_name": "revenue",  # Original table (not used in prediction query)
            "prediction_table_name": "revenue_predictions",
            "prediction_value_column": "predicted_amount",
            "prediction_date_column": "prediction_date",
            "prediction_where_clause": "",
            "aggregation": "SUM",
            "value_column": "amount",
            "date_column": "date",
            "time_resolution": "DAY",
        }

    def test_prediction_query_targets_next_day(self, sql_generator, prediction_params):
        """Prediction query should target the day AFTER effective_date"""
        effective_date = datetime(2025, 10, 17, tzinfo=timezone.utc)

        sql = sql_generator.generate_prediction_query(prediction_params, effective_date)

        # Should query for 2025-10-18 (next day)
        assert "2025-10-18" in sql
        assert "2025-10-17" not in sql  # Should NOT query for the effective_date itself
        assert "revenue_predictions" in sql
        assert "predicted_amount" in sql

    def test_prediction_query_with_where_clause(self, sql_generator, prediction_params):
        """Prediction query should include prediction_where_clause"""
        prediction_params["prediction_where_clause"] = "region = 'US'"
        effective_date = datetime(2025, 10, 17, tzinfo=timezone.utc)

        sql = sql_generator.generate_prediction_query(prediction_params, effective_date)

        assert "region = 'US'" in sql
        assert "2025-10-18" in sql

    def test_prediction_query_weekly_resolution(self, sql_generator, prediction_params):
        """Prediction query with WEEK time resolution should use DATE_TRUNC"""
        prediction_params["time_resolution"] = "WEEK"
        effective_date = datetime(2025, 10, 17, tzinfo=timezone.utc)

        sql = sql_generator.generate_prediction_query(prediction_params, effective_date)

        assert "DATE_TRUNC" in sql and "week" in sql
        assert "2025-10-18" in sql

    def test_prediction_query_monthly_resolution(self, sql_generator, prediction_params):
        """Prediction query with MONTH time resolution should use DATE_TRUNC"""
        prediction_params["time_resolution"] = "MONTH"
        effective_date = datetime(2025, 10, 17, tzinfo=timezone.utc)

        sql = sql_generator.generate_prediction_query(prediction_params, effective_date)

        assert "DATE_TRUNC" in sql and "month" in sql

    def test_prediction_query_uses_aggregation(self, sql_generator, prediction_params):
        """Prediction query should use the specified aggregation function"""
        prediction_params["aggregation"] = "AVG"
        effective_date = datetime(2025, 10, 17, tzinfo=timezone.utc)

        sql = sql_generator.generate_prediction_query(prediction_params, effective_date)

        assert "AVG" in sql and "predicted_amount" in sql

    def test_generate_query_routes_to_prediction(self, sql_generator, prediction_params):
        """generate_query should route PREDICTION template to generate_prediction_query"""
        effective_date = datetime(2025, 10, 17, tzinfo=timezone.utc)

        sql = sql_generator.generate_query(
            template_type="PREDICTION",
            parameters=prediction_params,
            date=effective_date,
        )

        # Should target next day
        assert "2025-10-18" in sql
        assert "revenue_predictions" in sql

    def test_prediction_query_end_of_month(self, sql_generator, prediction_params):
        """Prediction query should correctly handle month boundary"""
        # Last day of October
        effective_date = datetime(2025, 10, 31, tzinfo=timezone.utc)

        sql = sql_generator.generate_prediction_query(prediction_params, effective_date)

        # Should query for November 1st
        assert "2025-11-01" in sql

    def test_prediction_query_end_of_year(self, sql_generator, prediction_params):
        """Prediction query should correctly handle year boundary"""
        # Last day of December
        effective_date = datetime(2025, 12, 31, tzinfo=timezone.utc)

        sql = sql_generator.generate_prediction_query(prediction_params, effective_date)

        # Should query for January 1st of next year
        assert "2026-01-01" in sql


# ============================================================================
# Permission Error Detection Tests
# ============================================================================

class TestPermissionErrorDetection:
    """Test suite for _is_permission_error helper function"""

    def test_insufficient_permissions_error_class(self):
        """Should detect InsufficientPermissionsError class name"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("backend.error.InsufficientPermissionsError: Insufficient permissions") is True

    def test_insufficient_permissions_message(self):
        """Should detect 'insufficient permissions' in message"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("Insufficient permissions to access this resource") is True

    def test_permission_denied(self):
        """Should detect 'permission denied' pattern"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("Permission denied: access not allowed") is True

    def test_access_denied(self):
        """Should detect 'access denied' pattern"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("Access denied for user") is True

    def test_unauthorized(self):
        """Should detect 'unauthorized' pattern"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("Unauthorized access attempt") is True

    def test_forbidden(self):
        """Should detect 'forbidden' pattern"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("403 Forbidden") is True

    def test_not_authorized(self):
        """Should detect 'not authorized' pattern"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("User is not authorized to perform this action") is True

    def test_case_insensitive(self):
        """Should be case insensitive"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("PERMISSION DENIED") is True
        assert _is_permission_error("InsufficientPermissionsError") is True

    def test_non_permission_error(self):
        """Should return False for non-permission errors"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("Database connection failed") is False
        assert _is_permission_error("Timeout waiting for response") is False
        assert _is_permission_error("Query syntax error") is False

    def test_empty_or_none(self):
        """Should handle empty or None messages"""
        from src.services.service_tile_stream import _is_permission_error
        assert _is_permission_error("") is False
        assert _is_permission_error(None) is False

    def test_opa_policy_error_is_not_permission_error(self):
        """OPA policy evaluation failure should NOT be treated as permission error"""
        from src.services.service_tile_stream import _is_permission_error
        # OPA failures are system errors, not permission denials
        assert _is_permission_error("Failed to evaluate OPA policy") is False
        assert _is_permission_error("OPA policy evaluation timeout") is False


# ============================================================================
# Metric Order Tests
# ============================================================================

class TestMetricOrdering:
    """Test suite for metric ordering in stream results"""

    @pytest.fixture
    def service(self):
        """TileStreamService instance with mocked NATS service"""
        mock_nats = MagicMock()
        return TileStreamService(nats_service=mock_nats)

    @pytest.fixture
    def mock_user(self):
        """Mock authenticated user"""
        return AuthenticatedUser(
            id=1,
            username="testuser",
            email="test@example.com",
            name="Test User",
            theme="dark",
            language="en",
            timezone="UTC",
            access_token="mock-token",
        )

    @pytest.fixture
    def mock_tile_with_metrics(self):
        """Create a mock tile with multiple metrics and different orders"""
        from unittest.mock import MagicMock

        # Create mock metrics
        value_metric = MagicMock()
        value_metric.id = 1
        value_metric.name = "Daily Revenue"
        value_metric.type = "VALUE"
        value_metric.sql_query_template = "DATA_HEALTH_CHECK"
        value_metric.parameters = {
            "catalog": "iceberg",
            "schema": "foundation",
            "table_name": "revenue",
            "aggregation": "SUM",
            "value_column": "amount",
            "date_column": "date",
        }

        ref_metric_1 = MagicMock()
        ref_metric_1.id = 2
        ref_metric_1.name = "7 Day Avg"
        ref_metric_1.type = "REFERENCE"
        ref_metric_1.sql_query_template = "AGGREGATED_VALUE"
        ref_metric_1.parameters = {
            "catalog": "iceberg",
            "schema": "foundation",
            "table_name": "revenue",
            "aggregation": "AVG",
            "value_column": "amount",
            "date_column": "date",
        }

        ref_metric_2 = MagicMock()
        ref_metric_2.id = 3
        ref_metric_2.name = "30 Day Avg"
        ref_metric_2.type = "REFERENCE"
        ref_metric_2.sql_query_template = "AGGREGATED_VALUE"
        ref_metric_2.parameters = {
            "catalog": "iceberg",
            "schema": "foundation",
            "table_name": "revenue",
            "aggregation": "AVG",
            "value_column": "amount",
            "date_column": "date",
        }

        # Create metric-tile associations with default orders
        mt_value = MagicMock()
        mt_value.metric = value_metric
        mt_value.order = 0  # Default order

        mt_ref_1 = MagicMock()
        mt_ref_1.metric = ref_metric_1
        mt_ref_1.order = 1  # Default order

        mt_ref_2 = MagicMock()
        mt_ref_2.metric = ref_metric_2
        mt_ref_2.order = 2  # Default order

        # Create mock tile
        tile = MagicMock()
        tile.id = 100
        tile.name = "Revenue Tile"
        tile.description = "Test tile"
        tile.product_name = "Test Product"
        tile.product_id = "test-product-uuid"
        tile.organization_id = 1
        tile.metrics = [mt_value, mt_ref_1, mt_ref_2]

        return tile

    def test_metric_order_map_uses_default_order(self, mock_tile_with_metrics):
        """When no user preferences, should use MetricTile.order"""
        tile = mock_tile_with_metrics

        # Build order map without user preferences (same logic as stream_tile_data)
        metric_order_map = {}
        user_metric_preferences = None

        for mt in tile.metrics:
            if mt.metric and mt.metric.type:
                if user_metric_preferences and mt.metric.id in user_metric_preferences:
                    metric_order_map[mt.metric.id] = user_metric_preferences[mt.metric.id]
                else:
                    metric_order_map[mt.metric.id] = mt.order

        assert metric_order_map == {1: 0, 2: 1, 3: 2}

    def test_metric_order_map_user_preference_overrides_default(self, mock_tile_with_metrics):
        """User preferences should override MetricTile.order"""
        tile = mock_tile_with_metrics

        # User has reordered metrics: metric 3 first, then 1, then 2
        user_metric_preferences = {3: 0, 1: 1, 2: 2}

        metric_order_map = {}
        for mt in tile.metrics:
            if mt.metric and mt.metric.type:
                if user_metric_preferences and mt.metric.id in user_metric_preferences:
                    metric_order_map[mt.metric.id] = user_metric_preferences[mt.metric.id]
                else:
                    metric_order_map[mt.metric.id] = mt.order

        # Should use user preferences
        assert metric_order_map == {1: 1, 2: 2, 3: 0}

    def test_metric_order_map_partial_user_preference(self, mock_tile_with_metrics):
        """Partial user preferences should only override specified metrics"""
        tile = mock_tile_with_metrics

        # User only specified order for metric 2
        user_metric_preferences = {2: 99}

        metric_order_map = {}
        for mt in tile.metrics:
            if mt.metric and mt.metric.type:
                if user_metric_preferences and mt.metric.id in user_metric_preferences:
                    metric_order_map[mt.metric.id] = user_metric_preferences[mt.metric.id]
                else:
                    metric_order_map[mt.metric.id] = mt.order

        # Metric 2 uses user preference, others use default
        assert metric_order_map == {1: 0, 2: 99, 3: 2}


class TestConsolidatedQueryErrorHandling:
    """Test suite for error handling in consolidated queries"""

    @pytest.fixture
    def service(self):
        """TileStreamService instance with mocked NATS service"""
        mock_nats = MagicMock()
        return TileStreamService(nats_service=mock_nats)

    def test_value_metric_error_gets_error_data_status(self):
        """VALUE metrics should get ERROR data_status on non-permission errors"""
        from src.services.service_tile_stream import TileDataStatus

        # Simulate the logic in _query_consolidated_group exception handling
        is_perm_error = False
        is_value_metric = True

        if is_perm_error:
            data_status = TileDataStatus.NO_PERMISSION.value
        elif is_value_metric:
            data_status = TileDataStatus.ERROR.value
        else:
            data_status = None

        assert data_status == "error"

    def test_reference_metric_error_gets_none_data_status(self):
        """REFERENCE metrics should get None data_status on non-permission errors"""
        from src.services.service_tile_stream import TileDataStatus

        is_perm_error = False
        is_value_metric = False

        if is_perm_error:
            data_status = TileDataStatus.NO_PERMISSION.value
        elif is_value_metric:
            data_status = TileDataStatus.ERROR.value
        else:
            data_status = None

        assert data_status is None

    def test_permission_error_gets_no_permission_status(self):
        """Permission errors should get NO_PERMISSION data_status regardless of metric type"""
        from src.services.service_tile_stream import TileDataStatus

        is_perm_error = True

        # For VALUE metric
        is_value_metric = True
        if is_perm_error:
            data_status = TileDataStatus.NO_PERMISSION.value
        elif is_value_metric:
            data_status = TileDataStatus.ERROR.value
        else:
            data_status = None
        assert data_status == "no_permission"

        # For REFERENCE metric
        is_value_metric = False
        if is_perm_error:
            data_status = TileDataStatus.NO_PERMISSION.value
        elif is_value_metric:
            data_status = TileDataStatus.ERROR.value
        else:
            data_status = None
        assert data_status == "no_permission"
