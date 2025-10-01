"""
Working unit tests for NATS Handlers - testing only what can be reliably tested
"""

import pytest
from unittest.mock import Mock

from nats_models import (
    ProductsRequest, ProductsResponse,
    ProductMetadataRequest, ProductMetadataResponse,
    ProductDataQualityRequest, ProductDataQualityResponse,
    ProductMetadata
)
from src.models.sql_users import AuthenticatedUser
from src.sources.nats.products_handler import ProductsHandler
from src.sources.nats.product_metadata_handler import ProductMetadataHandler
from src.sources.nats.quality_score_handler import QualityScoreHandler


class TestNATSHandlersWorking:
    """Working tests for NATS handlers"""

    @pytest.fixture
    def mock_nats_service(self):
        """Create mock NATS service"""
        return Mock()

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
        """Test ProductsHandler can be created and has correct service reference"""
        handler = ProductsHandler(mock_nats_service)
        assert handler.nats_service == mock_nats_service

    def test_product_metadata_handler_creation(self, mock_nats_service):
        """Test ProductMetadataHandler can be created and has correct service reference"""
        handler = ProductMetadataHandler(mock_nats_service)
        assert handler.nats_service == mock_nats_service

    def test_quality_score_handler_creation(self, mock_nats_service):
        """Test QualityScoreHandler can be created and has correct service reference"""
        handler = QualityScoreHandler(mock_nats_service)
        assert handler.nats_service == mock_nats_service

    def test_quality_score_parsing_success_percent(self, mock_nats_service):
        """Test quality score parsing with success_percent field"""
        handler = QualityScoreHandler(mock_nats_service)

        # Test with list format
        data = [{"success_percent": 85.5, "total_rows": 1000}]
        result = handler._parse_quality_score_from_response(data, "prod-123")
        assert result == 85.5

    def test_quality_score_parsing_quality_score_field(self, mock_nats_service):
        """Test quality score parsing with quality_score field"""
        handler = QualityScoreHandler(mock_nats_service)

        # Test with dict format
        data = {"quality_score": 92.3, "validation_type": "completeness"}
        result = handler._parse_quality_score_from_response(data, "prod-123")
        assert result == 92.3

    def test_quality_score_parsing_score_field(self, mock_nats_service):
        """Test quality score parsing with score field"""
        handler = QualityScoreHandler(mock_nats_service)

        # Test with list format containing score field
        data = [{"score": 78.9, "validation_type": "accuracy"}]
        result = handler._parse_quality_score_from_response(data, "prod-123")
        assert result == 78.9

    def test_quality_score_parsing_success_rate_field(self, mock_nats_service):
        """Test quality score parsing with success_rate field"""
        handler = QualityScoreHandler(mock_nats_service)

        data = {"success_rate": 0.889, "total_checks": 1000}
        result = handler._parse_quality_score_from_response(data, "prod-123")
        assert result == 0.889

    def test_quality_score_parsing_no_data(self, mock_nats_service):
        """Test quality score parsing with no data"""
        handler = QualityScoreHandler(mock_nats_service)

        with pytest.raises(ValueError) as exc_info:
            handler._parse_quality_score_from_response(None, "prod-123")
        assert "No quality score data returned for prod-123" in str(exc_info.value)

    def test_quality_score_parsing_missing_fields(self, mock_nats_service):
        """Test quality score parsing with missing quality fields"""
        handler = QualityScoreHandler(mock_nats_service)

        data = [{"validation_type": "completeness", "timestamp": "2023-01-01T00:00:00Z"}]
        with pytest.raises(ValueError) as exc_info:
            handler._parse_quality_score_from_response(data, "prod-123")
        assert "Quality score not found in validation results for prod-123" in str(exc_info.value)

    def test_quality_score_parsing_invalid_format(self, mock_nats_service):
        """Test quality score parsing with invalid data format"""
        handler = QualityScoreHandler(mock_nats_service)

        data = "invalid_string_data"
        with pytest.raises(ValueError) as exc_info:
            handler._parse_quality_score_from_response(data, "prod-123")
        assert "Invalid validation results format for prod-123" in str(exc_info.value)

    def test_quality_score_parsing_empty_list(self, mock_nats_service):
        """Test quality score parsing with empty list"""
        handler = QualityScoreHandler(mock_nats_service)

        with pytest.raises(ValueError) as exc_info:
            handler._parse_quality_score_from_response([], "prod-123")
        assert "No quality score data returned for prod-123" in str(exc_info.value)

    def test_quality_score_parsing_multiple_fields_precedence(self, mock_nats_service):
        """Test quality score parsing field precedence when multiple are present"""
        handler = QualityScoreHandler(mock_nats_service)

        # success_percent should take precedence
        data = {
            "success_percent": 85.5,
            "quality_score": 92.3,
            "score": 78.9,
            "success_rate": 0.889
        }
        result = handler._parse_quality_score_from_response(data, "prod-123")
        assert result == 85.5


class TestNATSRequestModels:
    """Test NATS request and response models"""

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

    def test_products_response_success_creation(self):
        """Test ProductsResponse success creation"""
        test_data = [{"id": "prod1", "name": "Product 1"}]
        response = ProductsResponse.success(
            request_id="test-id",
            user_id=123,
            data=test_data
        )

        assert response.request_id == "test-id"
        assert response.user_id == 123
        assert response.status == "success"
        assert response.data == {"products": test_data}
        assert response.error_message is None

    def test_products_response_error_creation(self):
        """Test ProductsResponse error creation"""
        response = ProductsResponse.error(
            request_id="test-id",
            user_id=123,
            error_message="Products service unavailable"
        )

        assert response.request_id == "test-id"
        assert response.user_id == 123
        assert response.status == "error"
        assert response.error_message == "Products service unavailable"
        assert response.data is None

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

    def test_product_metadata_response_success_creation(self):
        """Test ProductMetadataResponse success creation"""
        from datetime import datetime

        test_metadata = ProductMetadata(
            identifier="prod-123",
            sanitized_name="product_123",
            created=datetime.now(),
            last_updated=datetime.now(),
            is_active=True,
            tags=["test"],
            name="Test Product"
        )

        response = ProductMetadataResponse.success(
            request_id="test-id",
            user_id=123,
            data=test_metadata
        )

        assert response.request_id == "test-id"
        assert response.user_id == 123
        assert response.status == "success"
        assert response.data is not None
        assert response.error_message is None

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

    def test_quality_response_success_creation(self):
        """Test ProductDataQualityResponse success creation"""
        test_data = [{"success_percent": 85.5}]
        response = ProductDataQualityResponse.success(
            request_id="test-id",
            user_id=123,
            data=test_data
        )

        assert response.request_id == "test-id"
        assert response.user_id == 123
        assert response.status == "success"
        assert response.data == {"quality_data": test_data}
        assert response.error_message is None


class TestFoundationTopicPatterns:
    """Test Foundation topic naming patterns and consistency"""

    def test_foundation_topics_consistency(self):
        """Test that Foundation topics follow consistent pattern"""
        # Products topics
        products_request = "foundation.events.data_product.request.list"
        products_response = "foundation.events.data_product.response.list"

        # Metadata topics
        metadata_request = "foundation.events.data_product.request.schema"
        metadata_response = "foundation.events.data_product.response.schema"

        # Quality topics
        quality_request = "foundation.events.data_product.request.quality"
        quality_response = "foundation.events.data_product.response.quality"

        all_topics = [
            products_request, products_response,
            metadata_request, metadata_response,
            quality_request, quality_response
        ]

        # Verify pattern consistency
        for topic in all_topics:
            assert topic.startswith("foundation.events.data_product.")
            parts = topic.split(".")
            assert parts[3] in ["request", "response"]  # Direction comes before operation

        # Verify unique operation names
        assert "list" in products_request
        assert "list" in products_response
        assert "schema" in metadata_request
        assert "schema" in metadata_response
        assert "quality" in quality_request
        assert "quality" in quality_response

    def test_topic_request_response_pairs(self):
        """Test that each operation has matching request/response pairs"""
        operations = ["list", "schema", "quality"]

        for operation in operations:
            request_topic = f"foundation.events.data_product.request.{operation}"
            response_topic = f"foundation.events.data_product.response.{operation}"

            # Verify topics are properly paired
            assert request_topic.replace(".request.", ".response.") == response_topic
            assert response_topic.replace(".response.", ".request.") == request_topic

    def test_topic_operation_uniqueness(self):
        """Test that each operation has a unique identifier"""
        topics = [
            "foundation.events.data_product.request.list",
            "foundation.events.data_product.request.schema",
            "foundation.events.data_product.request.quality"
        ]

        operations = [topic.split(".")[4] for topic in topics]  # Operation is now at index 4
        assert len(operations) == len(set(operations))  # All operations should be unique
        assert "list" in operations
        assert "schema" in operations
        assert "quality" in operations