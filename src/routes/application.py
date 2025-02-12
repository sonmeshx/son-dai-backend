from fastapi import APIRouter, HTTPException
from odmantic import AIOEngine
from src.models.data import Application
from typing import List
from async_mongo_client import engine  # Assuming this is your engine setup

router = APIRouter()

@router.post("/applications/", response_model=Application)
async def create_application(application: Application):
    await engine.save(application)
    return application

@router.get("/applications/", response_model=List[Application])
async def list_applications():
    return await engine.find(Application)

@router.get("/applications/{application_id}", response_model=Application)
async def get_application(application_id: str):
    application = await engine.find_one(Application, Application.id == application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application

@router.put("/applications/{application_id}", response_model=Application)
async def update_application(application_id: str, application_data: Application):
    application = await engine.find_one(Application, Application.id == application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    application.name = application_data.name
    application.domain_id = application_data.domain_id
    application.data_schema = application_data.data_schema
    application.derived_from = application_data.derived_from
    application.version = application_data.version
    await engine.save(application)
    return application

@router.delete("/applications/{application_id}", response_model=Application)
async def delete_application(application_id: str):
    application = await engine.find_one(Application, Application.id == application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    await engine.delete(application)
    return application