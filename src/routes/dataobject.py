from fastapi import APIRouter, HTTPException
from typing import List
from src.models.schemas import DataObject
from src.mongo_client import db
from bson import ObjectId

router = APIRouter(prefix="/v2/data_objects")

# Access the data_objects collection
data_objects_collection = db["data_objects"]

@router.post("/", response_model=DataObject)
async def create_data_object(data_object: DataObject):
    data_object_dict = data_object.model_dump()
    result = data_objects_collection.insert_one(data_object_dict)
    data_object_dict["_id"] = str(result.inserted_id)
    return data_object_dict

@router.get("/", response_model=List[DataObject])
async def read_data_objects():
    data_objects = list(data_objects_collection.find())
    for data_object in data_objects:
        data_object["_id"] = str(data_object["_id"])
    return data_objects

@router.get("/{data_object_id}", response_model=DataObject)
async def read_data_object(data_object_id: str):
    data_object = data_objects_collection.find_one({"_id": ObjectId(data_object_id)})
    if data_object:
        data_object["_id"] = str(data_object["_id"])
        return data_object
    raise HTTPException(status_code=404, detail="DataObject not found")

@router.put("/{data_object_id}", response_model=DataObject)
async def update_data_object(data_object_id: str, data_object: DataObject):
    data_object_dict = data_object.model_dump()
    result = data_objects_collection.replace_one({"_id": ObjectId(data_object_id)}, data_object_dict)
    if result.matched_count:
        data_object_dict["_id"] = data_object_id
        return data_object_dict
    raise HTTPException(status_code=404, detail="DataObject not found")

@router.delete("/{data_object_id}", response_model=dict)
async def delete_data_object(data_object_id: str):
    result = data_objects_collection.delete_one({"_id": ObjectId(data_object_id)})
    if result.deleted_count:
        return {"_id": data_object_id}
    raise HTTPException(status_code=404, detail="DataObject not found") 