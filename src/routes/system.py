from fastapi import APIRouter, HTTPException
from odmantic import AIOEngine
from src.models.data import System
from typing import List
from async_mongo_client import engine  # Assuming this is your engine setup

router = APIRouter()

@router.post("/systems/", response_model=System)
async def create_system(system: System):
    await engine.save(system)
    return system

@router.get("/systems/", response_model=List[System])
async def list_systems():
    return await engine.find(System)

@router.get("/systems/{system_id}", response_model=System)
async def get_system(system_id: str):
    system = await engine.find_one(System, System.id == system_id)
    if system is None:
        raise HTTPException(status_code=404, detail="System not found")
    return system

@router.put("/systems/{system_id}", response_model=System)
async def update_system(system_id: str, system_data: System):
    system = await engine.find_one(System, System.id == system_id)
    if system is None:
        raise HTTPException(status_code=404, detail="System not found")
    system.name = system_data.name
    system.type = system_data.type
    await engine.save(system)
    return system

@router.delete("/systems/{system_id}", response_model=System)
async def delete_system(system_id: str):
    system = await engine.find_one(System, System.id == system_id)
    if system is None:
        raise HTTPException(status_code=404, detail="System not found")
    await engine.delete(system)
    return system 