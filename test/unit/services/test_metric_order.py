"""Tests for metric ordering in tiles"""

import pytest

from src.models.sql_metrics import MetricResponse
from src.models.sql_metrics_tile import (
    MetricOrderUpdate,
    MetricOrderUpdateRequest,
    MetricOrderResponse,
    MetricWithOrderResponse,
    TileWithMetricsResponse,
)
from src.models.sql_user_tile_metric_preference import (
    UserTileMetricPreference,
    UserTileMetricPreferenceCreate,
    UserMetricOrderUpdate,
    UserMetricOrderUpdateRequest,
    UserMetricOrderResponse,
)


class TestMetricWithOrderResponse:
    """Tests for the MetricWithOrderResponse model"""

    def test_creates_with_order_field(self):
        """MetricWithOrderResponse includes order field"""
        metric_data = {
            "id": 1,
            "name": "Test Metric",
            "type": "VALUE",
            "source": "FOUNDATION_API",
            "refresh_interval": 60,
            "sql_query_template": None,
            "parameters": None,
            "owner_id": 1,
            "order": 5,
        }

        response = MetricWithOrderResponse(**metric_data)

        assert response.id == 1
        assert response.name == "Test Metric"
        assert response.order == 5

    def test_order_in_model_dump(self):
        """Order field is included in model_dump()"""
        metric_data = {
            "id": 1,
            "name": "Test Metric",
            "type": "VALUE",
            "source": "FOUNDATION_API",
            "refresh_interval": 60,
            "owner_id": 1,
            "order": 3,
        }

        response = MetricWithOrderResponse(**metric_data)
        dump = response.model_dump()

        assert "order" in dump
        assert dump["order"] == 3

    def test_inherits_from_metric_response(self):
        """MetricWithOrderResponse inherits all MetricResponse fields"""
        metric_data = {
            "id": 1,
            "name": "Test Metric",
            "type": "CHART",
            "source": "WEBSOCKET",
            "refresh_interval": 120,
            "sql_query_template": "SELECT * FROM test",
            "parameters": {"key": "value"},
            "owner_id": 42,
            "order": 0,
        }

        response = MetricWithOrderResponse(**metric_data)

        assert response.id == 1
        assert response.name == "Test Metric"
        assert response.type == "CHART"
        assert response.source == "WEBSOCKET"
        assert response.refresh_interval == 120
        assert response.sql_query_template == "SELECT * FROM test"
        assert response.parameters == {"key": "value"}
        assert response.owner_id == 42
        assert response.order == 0


class TestTileWithMetricsResponse:
    """Tests for TileWithMetricsResponse with ordered metrics"""

    def _create_tile_response(self, metrics):
        """Helper to create TileWithMetricsResponse with all required fields"""
        return TileWithMetricsResponse(
            id=1,
            name="Test Tile",
            description="Test description",
            type="REFERENCE_METRICS",
            config={},
            product_name="Test Product",
            product_id="test-product-uuid",
            tile_metadata={},
            tags=[],
            organization_id=1,
            owner_id=1,
            metrics=metrics,
        )

    def test_accepts_metrics_with_order(self):
        """TileWithMetricsResponse accepts MetricWithOrderResponse list"""
        metrics = [
            MetricWithOrderResponse(
                id=1,
                name="Metric A",
                type="VALUE",
                source="FOUNDATION_API",
                refresh_interval=60,
                owner_id=1,
                order=0,
            ),
            MetricWithOrderResponse(
                id=2,
                name="Metric B",
                type="CHART",
                source="FOUNDATION_API",
                refresh_interval=120,
                owner_id=1,
                order=1,
            ),
        ]

        response = self._create_tile_response(metrics)

        assert len(response.metrics) == 2
        assert response.metrics[0].order == 0
        assert response.metrics[1].order == 1

    def test_metrics_preserve_order_values(self):
        """Metrics preserve their individual order values"""
        metrics = [
            MetricWithOrderResponse(
                id=3,
                name="Third",
                type="VALUE",
                source="FOUNDATION_API",
                refresh_interval=60,
                owner_id=1,
                order=2,
            ),
            MetricWithOrderResponse(
                id=1,
                name="First",
                type="VALUE",
                source="FOUNDATION_API",
                refresh_interval=60,
                owner_id=1,
                order=0,
            ),
            MetricWithOrderResponse(
                id=2,
                name="Second",
                type="VALUE",
                source="FOUNDATION_API",
                refresh_interval=60,
                owner_id=1,
                order=1,
            ),
        ]

        response = self._create_tile_response(metrics)

        # Order values should be preserved as provided
        assert response.metrics[0].id == 3
        assert response.metrics[0].order == 2
        assert response.metrics[1].id == 1
        assert response.metrics[1].order == 0
        assert response.metrics[2].id == 2
        assert response.metrics[2].order == 1


class TestMetricOrderUpdateModels:
    """Tests for metric order update request/response models"""

    def test_metric_order_update(self):
        """MetricOrderUpdate stores metric_id and order"""
        update = MetricOrderUpdate(metric_id=5, order=2)

        assert update.metric_id == 5
        assert update.order == 2

    def test_metric_order_update_request(self):
        """MetricOrderUpdateRequest holds list of order updates"""
        request = MetricOrderUpdateRequest(
            metric_orders=[
                MetricOrderUpdate(metric_id=1, order=2),
                MetricOrderUpdate(metric_id=2, order=0),
                MetricOrderUpdate(metric_id=3, order=1),
            ]
        )

        assert len(request.metric_orders) == 3
        assert request.metric_orders[0].metric_id == 1
        assert request.metric_orders[0].order == 2
        assert request.metric_orders[1].metric_id == 2
        assert request.metric_orders[1].order == 0

    def test_metric_order_response(self):
        """MetricOrderResponse contains message and ordered IDs"""
        response = MetricOrderResponse(
            message="Successfully updated metric order",
            ordered_metric_ids=[2, 3, 1],
        )

        assert response.message == "Successfully updated metric order"
        assert response.ordered_metric_ids == [2, 3, 1]


class TestUserTileMetricPreferenceModels:
    """Tests for user-specific metric ordering preference models"""

    def test_user_tile_metric_preference_create(self):
        """UserTileMetricPreferenceCreate stores user, tile, metric, and order"""
        create = UserTileMetricPreferenceCreate(
            user_id=1,
            tile_id=2,
            metric_id=3,
            display_order=5,
        )

        assert create.user_id == 1
        assert create.tile_id == 2
        assert create.metric_id == 3
        assert create.display_order == 5

    def test_user_tile_metric_preference_create_default_order(self):
        """UserTileMetricPreferenceCreate has default display_order of 0"""
        create = UserTileMetricPreferenceCreate(
            user_id=1,
            tile_id=2,
            metric_id=3,
        )

        assert create.display_order == 0

    def test_user_metric_order_update(self):
        """UserMetricOrderUpdate stores metric_id and order"""
        update = UserMetricOrderUpdate(metric_id=5, order=2)

        assert update.metric_id == 5
        assert update.order == 2

    def test_user_metric_order_update_request(self):
        """UserMetricOrderUpdateRequest holds list of order updates"""
        request = UserMetricOrderUpdateRequest(
            metric_orders=[
                UserMetricOrderUpdate(metric_id=1, order=2),
                UserMetricOrderUpdate(metric_id=2, order=0),
                UserMetricOrderUpdate(metric_id=3, order=1),
            ]
        )

        assert len(request.metric_orders) == 3
        assert request.metric_orders[0].metric_id == 1
        assert request.metric_orders[0].order == 2
        assert request.metric_orders[1].metric_id == 2
        assert request.metric_orders[1].order == 0

    def test_user_metric_order_response(self):
        """UserMetricOrderResponse contains message and ordered IDs"""
        response = UserMetricOrderResponse(
            message="Successfully updated user metric order preferences",
            ordered_metric_ids=[2, 3, 1],
        )

        assert response.message == "Successfully updated user metric order preferences"
        assert response.ordered_metric_ids == [2, 3, 1]

    def test_user_tile_metric_preference_model(self):
        """UserTileMetricPreference model can be instantiated"""
        # Note: This is a table model, so we test basic field access
        pref = UserTileMetricPreference(
            user_id=1,
            tile_id=2,
            metric_id=3,
            display_order=5,
        )

        assert pref.user_id == 1
        assert pref.tile_id == 2
        assert pref.metric_id == 3
        assert pref.display_order == 5
