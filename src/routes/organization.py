from fastapi import APIRouter, HTTPException, Depends
from typing import List
from src.models.schemas import Organization, User
from src.mongo_client import db
from bson import ObjectId
from src.dependencies.role_check import role_required
from src.utils.access_control import has_org_unit_access

router = APIRouter(prefix="/v2/organizations")

# Access the organizations collection
organizations_collection = db["organizations"]

def get_current_user() -> User:
    # Mock function to get the current user
    # Replace with actual authentication logic
    return User(
        _id="user_001",
        keycloak_id="kc_123456",
        email="user@example.com",
        name="John Doe",
        organization_id="org_123",
        roles=["admin", "data_consumer"]
    )

@router.post("/", response_model=Organization)
async def create_organization(
    org: Organization,
    current_user: User = Depends(role_required(["admin"]))
):
    org_dict = org.model_dump()
    result = organizations_collection.insert_one(org_dict)
    org_dict["_id"] = str(result.inserted_id)
    return org_dict

@router.get("/", response_model=List[Organization])
async def read_organizations():
    organizations = list(organizations_collection.find())
    for org in organizations:
        org["_id"] = str(org["_id"])
    return organizations

@router.get("/{org_id}", response_model=Organization)
async def read_organization(
    org_id: str,
    current_user: User = Depends(role_required(["admin"])),
    required_org_units: List[str] = ["unit_1", "unit_2"]  # Example required units
):
    if not has_org_unit_access(current_user.org_units, required_org_units):
        raise HTTPException(status_code=403, detail="Access denied due to org unit restrictions")
    
    org = organizations_collection.find_one({"_id": ObjectId(org_id)})
    if org:
        org["_id"] = str(org["_id"])
        return org
    raise HTTPException(status_code=404, detail="Organization not found")

@router.put("/{org_id}", response_model=Organization)
async def update_organization(org_id: str, org: Organization):
    org_dict = org.model_dump()
    result = organizations_collection.replace_one({"_id": ObjectId(org_id)}, org_dict)
    if result.matched_count:
        org_dict["_id"] = org_id
        return org_dict
    raise HTTPException(status_code=404, detail="Organization not found")

@router.delete("/{org_id}", response_model=Organization)
async def delete_organization(org_id: str):
    result = organizations_collection.delete_one({"_id": ObjectId(org_id)})
    if result.deleted_count:
        return {"_id": org_id}
    raise HTTPException(status_code=404, detail="Organization not found") 