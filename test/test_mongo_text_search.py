import asyncio
import pytest
from src.services.dashboard_service import DashboardService
from src.services.data_product_service import DataProductService
from src.services.llm_query_service import LLMQueryService
from src.async_mongo_client import engine
from src.models.dashboard_models import Dashboard, Tile
from src.db.setup_text_indexes import create_text_indexes
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Mock data for testing
test_dashboard = Dashboard(
    name="Test Dashboard",
    description="Dashboard for testing search functionality",
    tags=["test", "search", "mongodb"],
    tile_ids=[],
    organization_id="test_org"
)

test_tile = Tile(
    name="Test Tile",
    description="Tile for testing search functionality",
    product_name="test_product",
    tags=["test", "search", "visualization"],
    organization_id="test_org"
)

@pytest.fixture
async def setup_test_data():
    """Set up test data for MongoDB text search testing"""
    # Create text indexes
    await create_text_indexes()
    
    # Save test data to database
    await engine.save(test_dashboard)
    await engine.save(test_tile)
    
    # Update dashboard with tile ID
    test_dashboard.tile_ids = [test_tile.id]
    await engine.save(test_dashboard)
    
    yield
    
    # Clean up test data
    await engine.delete(test_dashboard)
    await engine.delete(test_tile)

@pytest.mark.asyncio
async def test_dashboard_text_search(setup_test_data):
    """Test text search for dashboards"""
    dashboard_service = DashboardService(None)  # None for trino_runner as it's not used for search
    
    # Search for dashboard using various terms
    results = await dashboard_service.text_search_dashboards("test")
    assert len(results) >= 1
    
    results = await dashboard_service.text_search_dashboards("search")
    assert len(results) >= 1
    
    # Test organization filter
    results = await dashboard_service.text_search_dashboards("test", ["test_org"])
    assert len(results) >= 1
    
    results = await dashboard_service.text_search_dashboards("test", ["non_existent_org"])
    assert len(results) == 0

@pytest.mark.asyncio
async def test_tile_text_search(setup_test_data):
    """Test text search for tiles"""
    dashboard_service = DashboardService(None)  # None for trino_runner as it's not used for search
    
    # Search for tile using various terms
    results = await dashboard_service.text_search_tiles("test")
    assert len(results) >= 1
    
    results = await dashboard_service.text_search_tiles("visualization")
    assert len(results) >= 1
    
    # Test organization filter
    results = await dashboard_service.text_search_tiles("test", ["test_org"])
    assert len(results) >= 1
    
    results = await dashboard_service.text_search_tiles("test", ["non_existent_org"])
    assert len(results) == 0

@pytest.mark.asyncio
async def test_llm_query_service_search(setup_test_data):
    """Test LLMQueryService with MongoDB text search"""
    dashboard_service = DashboardService(None)
    data_product_service = DataProductService()
    llm_service = LLMQueryService(dashboard_service, data_product_service)
    
    # Search dashboards
    results = await llm_service.search_dashboards("test")
    assert len(results) >= 1
    
    # Search tiles
    results = await llm_service.search_tiles("test")
    assert len(results) >= 1
    
    # Test organization filter for dashboards
    results = await llm_service.search_dashboards("test", ["test_org"])
    assert len(results) >= 1
    
    # Test organization filter for tiles
    results = await llm_service.search_tiles("test", ["test_org"])
    assert len(results) >= 1 