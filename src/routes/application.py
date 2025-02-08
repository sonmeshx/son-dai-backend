from fastapi import APIRouter, HTTPException
from typing import List
from src.models.schemas import Application
from src.mongo_client import db
from bson import ObjectId

router = APIRouter(prefix="/v2/applications")

# Access the applications collection
applications_collection = db["applications"]

@router.post("/", response_model=Application)
async def create_application(application: Application):
    application_dict = application.model_dump()
    result = applications_collection.insert_one(application_dict)
    application_dict["_id"] = str(result.inserted_id)
    return application_dict

@router.get("/", response_model=List[Application])
async def read_applications():
    applications = list(applications_collection.find())
    for application in applications:
        application["_id"] = str(application["_id"])
    return applications

@router.get("/{application_id}", response_model=Application)
async def read_application(application_id: str):
    application = applications_collection.find_one({"_id": ObjectId(application_id)})
    if application:
        application["_id"] = str(application["_id"])
        return application
    raise HTTPException(status_code=404, detail="Application not found")

@router.put("/{application_id}", response_model=Application)
async def update_application(application_id: str, application: Application):
    application_dict = application.model_dump()
    result = applications_collection.replace_one({"_id": ObjectId(application_id)}, application_dict)
    if result.matched_count:
        application_dict["_id"] = application_id
        return application_dict
    raise HTTPException(status_code=404, detail="Application not found")

@router.delete("/{application_id}", response_model=Application)
async def delete_application(application_id: str):
    result = applications_collection.delete_one({"_id": ObjectId(application_id)})
    if result.deleted_count:
        return {"_id": application_id}
    raise HTTPException(status_code=404, detail="Application not found") 