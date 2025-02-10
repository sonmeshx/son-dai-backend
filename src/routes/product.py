from fastapi import APIRouter, HTTPException
from odmantic import AIOEngine
from models.data import Product
from typing import List
from async_mongo_client import engine  # Assuming this is your engine setup

router = APIRouter()

@router.post("/products/", response_model=Product)
async def create_product(product: Product):
    await engine.save(product)
    return product

@router.get("/products/", response_model=List[Product])
async def list_products():
    return await engine.find(Product)

@router.get("/products/{product_id}", response_model=Product)
async def get_product(product_id: str):
    product = await engine.find_one(Product, Product.id == product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product

@router.put("/products/{product_id}", response_model=Product)
async def update_product(product_id: str, product_data: Product):
    product = await engine.find_one(Product, Product.id == product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    product.name = product_data.name
    product.type = product_data.type
    product.domain_id = product_data.domain_id
    product.data_schema = product_data.data_schema
    product.transformations = product_data.transformations
    product.derived_from = product_data.derived_from
    product.version = product_data.version
    product.owner_id = product_data.owner_id
    product.metadata = product_data.metadata
    product.tags = product_data.tags
    product.contract = product_data.contract
    product.access_policies = product_data.access_policies
    await engine.save(product)
    return product

@router.delete("/products/{product_id}", response_model=Product)
async def delete_product(product_id: str):
    product = await engine.find_one(Product, Product.id == product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    await engine.delete(product)
    return product 