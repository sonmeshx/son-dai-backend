from fastapi import APIRouter, HTTPException
from typing import List
from src.models.schemas import Product
from src.mongo_client import db
from bson import ObjectId

router = APIRouter(prefix="/v2/products")

# Access the data products collection
products_collection = db["products"]

@router.post("/", response_model=Product)
async def create_product(product: Product):
    product_dict = product.model_dump()
    result = products_collection.insert_one(product_dict)
    product_dict["_id"] = str(result.inserted_id)
    return product_dict

@router.get("/", response_model=List[Product])
async def read_products():
    products = list(products_collection.find())
    for product in products:
        product["_id"] = str(product["_id"])
    return products

@router.get("/{product_id}", response_model=Product)
async def read_product(product_id: str):
    product = products_collection.find_one({"_id": ObjectId(product_id)})
    if product:
        product["_id"] = str(product["_id"])
        return product
    raise HTTPException(status_code=404, detail="Data product not found")

@router.put("/{product_id}", response_model=Product)
async def update_product(product_id: str, product: Product):
    product_dict = product.model_dump()
    result = products_collection.replace_one({"_id": ObjectId(product_id)}, product_dict)
    if result.matched_count:
        product_dict["_id"] = product_id
        return product_dict
    raise HTTPException(status_code=404, detail="Data product not found")

@router.delete("/{product_id}", response_model=Product)
async def delete_product(product_id: str):
    result = products_collection.delete_one({"_id": ObjectId(product_id)})
    if result.deleted_count:
        return {"_id": product_id}
    raise HTTPException(status_code=404, detail="Data product not found") 