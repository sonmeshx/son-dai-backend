import pytest
from httpx import AsyncClient
from odmantic import AIOEngine
from src.main import app
from src.models.schemas import Organization, Domain

@pytest.mark.anyio
async def test_create_organization(engine: AIOEngine):
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post("/organizations/", json={"name": "Test Organization", "org_units": []})
        assert response.status_code == 201

        org_data = response.json()
        assert org_data["name"] == "Test Organization"
        assert "default_domain_id" in org_data

        # Verify the default domain was created
        default_domain = await engine.find_one(Domain, Domain.id == org_data["default_domain_id"])
        assert default_domain is not None
        assert default_domain.name == "Default Domain"
        assert default_domain.organization_id == org_data["id"]

@pytest.mark.anyio
async def test_get_organization(engine: AIOEngine):
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Create an organization first
        response = await client.post("/organizations/", json={"name": "Test Organization", "org_units": []})
        org_id = response.json()["id"]

        # Retrieve the organization
        response = await client.get(f"/organizations/{org_id}")
        assert response.status_code == 200
        assert response.json()["name"] == "Test Organization"

@pytest.mark.anyio
async def test_delete_organization(engine: AIOEngine):
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Create an organization first
        response = await client.post("/organizations/", json={"name": "Test Organization", "org_units": []})
        org_id = response.json()["id"]

        # Delete the organization
        response = await client.delete(f"/organizations/{org_id}")
        assert response.status_code == 200

        # Verify the organization is deleted
        org = await engine.find_one(Organization, Organization.id == org_id)
        assert org is None
    
    