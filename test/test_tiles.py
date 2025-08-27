import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel

from main import app
from models.sql_tiles import (
    Tile,
    TileBase,
    TileCreate,
    TileList,
    TileResponse,
    TileUpdate,
)


@pytest.fixture
def client():
    """Test client fixture"""
    return TestClient(app)


@pytest.fixture
def sample_tile_data():
    """Sample tile data for testing"""
    return {
        "name": "Test Tile",
        "description": "A test tile for testing purposes",
        "config": {"chart_type": "line", "data_source": "test_db"},
        "product_name": "test_product",
        "tile_metadata": {"refresh_interval": 300},
        "tags": ["test", "sample"],
        "organization_id": 1,
    }


def test_tile_models():
    """Test tile model creation and validation"""
    # Test TileCreate model
    tile_create = TileCreate(**sample_tile_data())
    assert tile_create.name == "Test Tile"
    assert tile_create.organization_id == 1

    # Test TileUpdate model
    tile_update = TileUpdate(name="Updated Tile")
    assert tile_update.name == "Updated Tile"
    assert tile_update.description is None

    # Test TileResponse model
    tile_response_data = {
        "id": 1,
        "name": "Test Tile",
        "description": "A test tile for testing purposes",
        "config": {"chart_type": "line", "data_source": "test_db"},
        "product_name": "test_product",
        "tile_metadata": {"refresh_interval": 300},
        "tags": ["test", "sample"],
        "organization_id": 1,
        "owner_id": 1,
        "created_at": "2024-01-15T10:30:00Z",
        "updated_at": None,
    }
    tile_response = TileResponse(**tile_response_data)
    assert tile_response.id == 1
    assert tile_response.name == "Test Tile"


def test_tile_list_model():
    """Test TileList model"""
    tiles_data = {
        "tiles": [
            {
                "id": 1,
                "name": "Tile 1",
                "description": "First tile",
                "config": {},
                "product_name": "product1",
                "tile_metadata": {},
                "tags": [],
                "organization_id": 1,
                "owner_id": 1,
                "created_at": "2024-01-15T10:30:00Z",
                "updated_at": None,
            }
        ],
        "total": 1,
        "page": 1,
        "size": 100,
    }

    tile_list = TileList(**tiles_data)
    assert len(tile_list.tiles) == 1
    assert tile_list.total == 1
    assert tile_list.page == 1
    assert tile_list.size == 100


def test_tile_base_inheritance():
    """Test that Tile model properly inherits from TileBase"""
    # This test ensures that the inheritance structure is correct
    assert issubclass(Tile, TileBase)

    # Check that Tile has all the base fields plus additional ones
    tile_fields = set(Tile.__fields__.keys())
    base_fields = set(TileBase.__fields__.keys())

    # Tile should have all base fields
    assert base_fields.issubset(tile_fields)

    # Tile should have additional fields
    additional_fields = {"id", "organization_id", "owner_id", "updated_at"}
    assert additional_fields.issubset(tile_fields)


def test_tile_service_methods():
    """Test that tile service has the required methods"""
    # This test ensures the service has the new method
    from services.service_tile import TileService

    # Check if the new method exists
    assert hasattr(TileService, "get_by_dashboard_id")
    assert callable(getattr(TileService, "get_by_dashboard_id"))


if __name__ == "__main__":
    # Run basic model tests
    test_tile_models()
    test_tile_list_model()
    test_tile_base_inheritance()
    test_tile_service_methods()
    print("All basic model tests passed!")
