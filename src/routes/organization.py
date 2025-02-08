from fastapi import APIRouter, HTTPException
from typing import List
from src.models.schemas import Organization
from src.mongo_client import db
from bson import ObjectId

router = APIRouter(prefix="/v2/organizations")

# Access the organizations collection
organizations_collection = db["organizations"]

@router.post("/", response_model=Organization)
async def create_organization(org: Organization):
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
async def read_organization(org_id: str):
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