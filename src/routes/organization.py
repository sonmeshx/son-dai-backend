from fastapi import APIRouter, HTTPException, Depends
from odmantic import AIOEngine
from models.organization import Organization, OrgUnit, Domain, OrganizationCreate
from typing import List
from bson import ObjectId
from async_mongo_client import engine

router = APIRouter()

@router.post("/organizations/", response_model=Organization)
async def create_organization(org_data: OrganizationCreate):
    # Create organization with empty default domain
    org = Organization(name=org_data.name, org_units=org_data.org_units, default_domain_id="")
    await engine.save(org)

    # Create default domain
    default_domain = Domain(
        name="Default Domain",
        organization_id=str(org.id),
        org_unit_id=None
    )
    await engine.save(default_domain)

    # Update organization with default domain ID
    org.default_domain_id = str(default_domain.id)
    await engine.save(org)

    return org

@router.get("/organizations/", response_model=List[Organization])
async def list_organizations():
    return await engine.find(Organization)

@router.get("/organizations/{org_id}", response_model=Organization)
async def get_organization(org_id: str):
    org = await engine.find_one(Organization, Organization.id == ObjectId(org_id))
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org

@router.put("/organizations/{org_id}", response_model=Organization)
async def update_organization(org_id: str, org_data: Organization):
    org = await engine.find_one(Organization, Organization.id == ObjectId(org_id))
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    org.name = org_data.name
    org.org_units = org_data.org_units
    org.default_domain_id = org_data.default_domain_id
    await engine.save(org)
    return org

@router.delete("/organizations/{org_id}", response_model=Organization)
async def delete_organization(org_id: str):
    org = await engine.find_one(Organization, Organization.id == ObjectId(org_id))
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    await engine.delete(org)
    return org

