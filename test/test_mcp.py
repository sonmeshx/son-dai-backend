import pytest
from fastapi.testclient import TestClient
from src.main import app
from src.auth import MCP_SERVICE_API_KEY

client = TestClient(app)

def test_mcp_health_check_with_api_key():
    """Test the health check endpoint with valid API key."""
    response = client.get(
        "/mcp/health",
        headers={"X-API-Key": MCP_SERVICE_API_KEY}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_mcp_health_check_without_api_key():
    """Test the health check endpoint without API key should fail."""
    response = client.get("/mcp/health")
    assert response.status_code == 401

def test_mcp_dashboards_with_api_key():
    """Test the GET dashboards endpoint with valid API key."""
    response = client.get(
        "/mcp/dashboards",
        headers={"X-API-Key": MCP_SERVICE_API_KEY}
    )
    assert response.status_code == 200
    # The result should be a list, even if empty
    assert isinstance(response.json(), list)

def test_mcp_dashboards_with_organization_filter():
    """Test the GET dashboards endpoint with organization filter."""
    org_id = "test-org-id"
    response = client.get(
        f"/mcp/dashboards?organization_ids={org_id}",
        headers={"X-API-Key": MCP_SERVICE_API_KEY}
    )
    # Should return 200 and an empty list
    assert response.status_code == 200
    assert isinstance(response.json(), list)

def test_mcp_search_with_api_key_and_org_ids():
    """Test the search endpoint with organization filtering."""
    payload = {
        "query": "test query",
        "limit": 5,
        "organization_ids": ["test-org-id"]
    }
    response = client.post(
        "/mcp/search",
        json=payload,
        headers={"X-API-Key": MCP_SERVICE_API_KEY}
    )
    assert response.status_code == 200
    assert response.json()["query"] == "test query"
    assert "results" in response.json()
    
    # Results should include dashboards, tiles and data_products
    results = response.json()["results"]
    assert "dashboards" in results
    assert "tiles" in results
    assert "data_products" in results
    
    # In tests, these will be empty lists, but the structure should be correct
    assert isinstance(results["dashboards"], list)
    assert isinstance(results["tiles"], list)
    assert isinstance(results["data_products"], list)

def test_search_dashboards_endpoint():
    """Test the specialized dashboard search endpoint."""
    payload = {
        "query": "test dashboard query",
        "limit": 5,
        "organization_ids": ["test-org-id"]
    }
    response = client.post(
        "/mcp/search/dashboards",
        json=payload,
        headers={"X-API-Key": MCP_SERVICE_API_KEY}
    )
    assert response.status_code == 200
    # Result should be a list (likely empty in tests)
    assert isinstance(response.json(), list)

def test_search_tiles_endpoint():
    """Test the specialized tile search endpoint."""
    payload = {
        "query": "test tile query",
        "limit": 5,
        "organization_ids": ["test-org-id"]
    }
    response = client.post(
        "/mcp/search/tiles",
        json=payload,
        headers={"X-API-Key": MCP_SERVICE_API_KEY}
    )
    assert response.status_code == 200
    # Result should be a list (likely empty in tests)
    assert isinstance(response.json(), list)

def test_search_products_endpoint():
    """Test the specialized product search endpoint."""
    payload = {
        "query": "test product query",
        "limit": 5
    }
    response = client.post(
        "/mcp/search/products",
        json=payload,
        headers={"X-API-Key": MCP_SERVICE_API_KEY}
    )
    assert response.status_code == 200
    # Result should be a list (likely empty in tests)
    assert isinstance(response.json(), list) 