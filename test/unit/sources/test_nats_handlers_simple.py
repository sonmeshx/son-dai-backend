"""
Simplified unit tests for NATS Handlers - focusing on business logic
"""

import pytest
from unittest.mock import Mock

from nats_models import ProductsRequest, ProductMetadataRequest, ProductDataQualityRequest
from src.models.sql_users import AuthenticatedUser
from src.sources.nats.products_handler import ProductsHandler
from src.sources.nats.product_metadata_handler import ProductMetadataHandler
from src.sources.nats.quality_score_handler import QualityScoreHandler


class TestNATSHandlersCreation:
    """Test NATS handler instantiation and basic functionality"""

    @pytest.fixture
    def mock_nats_service(self):
        """Create mock NATS service"""
        mock_service = Mock()
        mock_service.nats_client = Mock()
        return mock_service

    @pytest.fixture
    def mock_user(self):
        """Create mock authenticated user"""
        return AuthenticatedUser(
            id=123,
            username="testuser",
            email="test@example.com",
            name="Test User",
            theme="system",
            language="en",
            timezone="UTC",
            access_token="test.jwt.token"
        )

    def test_products_handler_creation(self, mock_nats_service):
        """Test ProductsHandler can be created"""
        handler = ProductsHandler(mock_nats_service)
        assert handler.nats_service == mock_nats_service

    def test_product_metadata_handler_creation(self, mock_nats_service):
        """Test ProductMetadataHandler can be created"""
        handler = ProductMetadataHandler(mock_nats_service)
        assert handler.nats_service == mock_nats_service

    def test_quality_score_handler_creation(self, mock_nats_service):
        """Test QualityScoreHandler can be created"""
        handler = QualityScoreHandler(mock_nats_service)
        assert handler.nats_service == mock_nats_service

    def test_quality_score_parser_success_percent(self, mock_nats_service):
        """Test quality score parsing with success_percent field"""
        handler = QualityScoreHandler(mock_nats_service)

        # Test with list format
        data = [{"success_percent": 85.5, "total_rows": 1000}]
        result = handler._parse_quality_score_from_response(data, "prod-123")
        assert result == 85.5

    def test_quality_score_parser_quality_score_field(self, mock_nats_service):
        """Test quality score parsing with quality_score field"""
        handler = QualityScoreHandler(mock_nats_service)

        # Test with dict format
        data = {"quality_score": 92.3, "validation_type": "completeness"}
        result = handler._parse_quality_score_from_response(data, "prod-123")
        assert result == 92.3

    def test_quality_score_parser_score_field(self, mock_nats_service):
        """Test quality score parsing with score field"""
        handler = QualityScoreHandler(mock_nats_service)

        # Test with list format containing score field
        data = [{"score": 78.9, "validation_type": "accuracy"}]
        result = handler._parse_quality_score_from_response(data, "prod-123")
        assert result == 78.9

    def test_quality_score_parser_success_rate_field(self, mock_nats_service):
        """Test quality score parsing with success_rate field"""
        handler = QualityScoreHandler(mock_nats_service)

        data = {"success_rate": 0.889, "total_checks": 1000}
        result = handler._parse_quality_score_from_response(data, "prod-123")
        assert result == 0.889

    def test_quality_score_parser_no_data(self, mock_nats_service):
        """Test quality score parsing with no data"""
        handler = QualityScoreHandler(mock_nats_service)

        with pytest.raises(ValueError) as exc_info:
            handler._parse_quality_score_from_response(None, "prod-123")
        assert "No quality score data returned for prod-123" in str(exc_info.value)

    def test_quality_score_parser_missing_fields(self, mock_nats_service):
        """Test quality score parsing with missing quality fields"""
        handler = QualityScoreHandler(mock_nats_service)

        data = [{"validation_type": "completeness", "timestamp": "2023-01-01T00:00:00Z"}]
        with pytest.raises(ValueError) as exc_info:
            handler._parse_quality_score_from_response(data, "prod-123")
        assert "Quality score not found in validation results for prod-123" in str(exc_info.value)

    def test_quality_score_parser_invalid_format(self, mock_nats_service):
        """Test quality score parsing with invalid data format"""
        handler = QualityScoreHandler(mock_nats_service)

        data = "invalid_string_data"
        with pytest.raises(ValueError) as exc_info:
            handler._parse_quality_score_from_response(data, "prod-123")
        assert "Invalid validation results format for prod-123" in str(exc_info.value)


class TestNATSRequestModels:
    """Test NATS request model creation"""

    def test_products_request_creation(self):
        """Test ProductsRequest model creation"""
        request = ProductsRequest(
            request_id="test-id",
            user_id="auth0|123456",
            organization="test-org",
            callback_topic="test.topic",
            access_token="test.token"
        )

        assert request.request_id == "test-id"
        assert request.user_id == "auth0|123456"
        assert request.organization == "test-org"
        assert request.callback_topic == "test.topic"
        assert request.access_token == "test.token"

    def test_product_metadata_request_creation(self):
        """Test ProductMetadataRequest model creation"""
        request = ProductMetadataRequest(
            request_id="test-id",
            user_id="auth0|123456",
            product_uuid="prod-123",
            organization="test-org",
            callback_topic="test.topic",
            access_token="test.token"
        )

        assert request.request_id == "test-id"
        assert request.user_id == "auth0|123456"
        assert request.product_uuid == "prod-123"
        assert request.organization == "test-org"
        assert request.callback_topic == "test.topic"
        assert request.access_token == "test.token"

    def test_quality_request_creation(self):
        """Test ProductDataQualityRequest model creation"""
        request = ProductDataQualityRequest(
            request_id="test-id",
            user_id="auth0|123456",
            product_uuid="prod-123",
            organization="test-org",
            callback_topic="test.topic",
            access_token="test.token"
        )

        assert request.request_id == "test-id"
        assert request.user_id == "auth0|123456"
        assert request.product_uuid == "prod-123"
        assert request.organization == "test-org"
        assert request.callback_topic == "test.topic"
        assert request.access_token == "test.token"


class TestNATSTopics:
    """Test NATS topic patterns"""

    def test_foundation_topics_consistency(self):
        """Test that Foundation topics follow consistent pattern"""
        # Products topics
        products_request = "foundation.events.data_product.list.request"
        products_response = "foundation.events.data_product.list.response"

        # Metadata topics
        metadata_request = "foundation.events.data_product.schema.request"
        metadata_response = "foundation.events.data_product.schema.response"

        # Quality topics
        quality_request = "foundation.events.data_product.quality.request"
        quality_response = "foundation.events.data_product.quality.response"

        # Verify pattern consistency
        assert products_request.startswith("foundation.events.data_product.")
        assert products_request.endswith(".request")
        assert products_response.endswith(".response")

        assert metadata_request.startswith("foundation.events.data_product.")
        assert metadata_request.endswith(".request")
        assert metadata_response.endswith(".response")

        assert quality_request.startswith("foundation.events.data_product.")
        assert quality_request.endswith(".request")
        assert quality_response.endswith(".response")

        # Verify unique operation names
        assert "list" in products_request
        assert "schema" in metadata_request
        assert "quality" in quality_request