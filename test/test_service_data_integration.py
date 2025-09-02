"""
Integration test for service_data module, specifically testing get_metric_value.
This test verifies the complete flow from metric configuration to query execution.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_metrics import Aggregation, MetricBase, MetricType, TimeResolution
from src.models.sql_users import AuthenticatedUser
from src.services.service_data import DataQueryService
from src.sources.foundation import FoundationService


class TestDataQueryServiceIntegration:
    """Integration test for DataQueryService.get_metric_value"""

    @pytest.fixture
    def mock_session(self):
        """Mock database session"""
        return AsyncMock(spec=AsyncSession)

    @pytest.fixture
    def mock_foundation_service(self):
        """Mock Foundation service"""
        foundation_service = AsyncMock(spec=FoundationService)
        foundation_service.execute_query_async = AsyncMock(return_value="task-123")
        foundation_service.get_query_result = AsyncMock(
            return_value=[{"value": 150.5, "max_date": "2024-01-15"}]
        )
        return foundation_service

    @pytest.fixture
    def authenticated_user(self):
        """Sample authenticated user"""
        return AuthenticatedUser(
            id=1,
            username="testuser",
            email="test@example.com",
            name="Test User",
            theme="light",
            language="en",
            timezone="UTC",
            access_token="test-token",
        )

    @pytest.fixture
    def base_metric_config(self):
        """Base metric configuration for testing"""
        return {
            "name": "test_metric",
            "catalog": "iceberg",
            "db_schema": "foundation",
            "table_name": "test_table",
            "date_column": "created_date",
            "value_column": "amount",
            "aggregation": Aggregation.SUM,
            "time_resolution": TimeResolution.DAY,
            "filters": {},
            "refresh_interval": 3600,
            "unit": "USD",
            "quality_table_suffix": "_validations",
        }

    @pytest.fixture
    def data_query_service(self, mock_session, mock_foundation_service):
        """DataQueryService instance with mocked dependencies"""
        return DataQueryService(mock_session, mock_foundation_service)

    @pytest.mark.asyncio
    async def test_get_metric_value_value_type(
        self, data_query_service, authenticated_user, base_metric_config
    ):
        """Test VALUE metric type - current value of the metric"""
        # Arrange
        metric = MetricBase(type=MetricType.VALUE, **base_metric_config)
        end_date = datetime(2024, 1, 15, tzinfo=UTC)

        # Act
        result = await data_query_service.get_metric_value(
            user=authenticated_user,
            metric_name=metric.name,
            metric_type=metric.type,
            catalog=metric.catalog,
            db_schema=metric.db_schema,
            table_name=metric.table_name,
            date_column=metric.date_column,
            value_column=metric.value_column,
            aggregation=metric.aggregation,
            end_date=end_date,
            metric=metric,
            time_resolution=metric.time_resolution,
            filters=metric.filters,
        )

        # Assert
        assert result == "task-1"  # Based on the current implementation
        data_query_service.foundation_service.execute_query_async.assert_called_once()
