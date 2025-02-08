from fastapi import APIRouter, HTTPException
from typing import List
from src.models.schemas import System
from src.mongo_client import db
from bson import ObjectId

router = APIRouter(prefix="/v2/systems")

# Access the systems collection
systems_collection = db["systems"]

@router.post("/", response_model=System)
async def create_system(system: System):
    system_dict = system.model_dump()
    result = systems_collection.insert_one(system_dict)
    system_dict["_id"] = str(result.inserted_id)
    return system_dict

@router.get("/", response_model=List[System])
async def read_systems():
    systems = list(systems_collection.find())
    for system in systems:
        system["_id"] = str(system["_id"])
    return systems

@router.get("/{system_id}", response_model=System)
async def read_system(system_id: str):
    system = systems_collection.find_one({"_id": ObjectId(system_id)})
    if system:
        system["_id"] = str(system["_id"])
        return system
    raise HTTPException(status_code=404, detail="System not found")

@router.put("/{system_id}", response_model=System)
async def update_system(system_id: str, system: System):
    system_dict = system.model_dump()
    result = systems_collection.replace_one({"_id": ObjectId(system_id)}, system_dict)
    if result.matched_count:
        system_dict["_id"] = system_id
        return system_dict
    raise HTTPException(status_code=404, detail="System not found")

@router.delete("/{system_id}", response_model=System)
async def delete_system(system_id: str):
    result = systems_collection.delete_one({"_id": ObjectId(system_id)})
    if result.deleted_count:
        return {"_id": system_id}
    raise HTTPException(status_code=404, detail="System not found") 