from fastapi import APIRouter, HTTPException
from typing import List
from src.models.schemas import User
from src.mongo_client import db
from bson import ObjectId

router = APIRouter(prefix="/v2/users")

# Access the users collection
users_collection = db["users"]

@router.post("/", response_model=User)
async def create_user(user: User):
    user_dict = user.model_dump()
    result = users_collection.insert_one(user_dict)
    user_dict["_id"] = str(result.inserted_id)
    return user_dict

@router.get("/", response_model=List[User])
async def read_users():
    users = list(users_collection.find())
    for user in users:
        user["_id"] = str(user["_id"])
    return users

@router.get("/{user_id}", response_model=User)
async def read_user(user_id: str):
    user = users_collection.find_one({"_id": ObjectId(user_id)})
    if user:
        user["_id"] = str(user["_id"])
        return user
    raise HTTPException(status_code=404, detail="User not found")

@router.put("/{user_id}", response_model=User)
async def update_user(user_id: str, user: User):
    user_dict = user.model_dump()
    result = users_collection.replace_one({"_id": ObjectId(user_id)}, user_dict)
    if result.matched_count:
        user_dict["_id"] = user_id
        return user_dict
    raise HTTPException(status_code=404, detail="User not found")

@router.delete("/{user_id}", response_model=User)
async def delete_user(user_id: str):
    result = users_collection.delete_one({"_id": ObjectId(user_id)})
    if result.deleted_count:
        return {"_id": user_id}
    raise HTTPException(status_code=404, detail="User not found") 