from fastapi import APIRouter, HTTPException
from typing import List, Dict, Any
from src.models.schemas import Zone, Product, DataSource, System, Connector, Application
from src.mongo_client import db
from bson import ObjectId

router = APIRouter(prefix="/v2/zones")

# Access the zones collection
zones_collection = db["zones"]

@router.post("/", response_model=Zone)
async def create_zone(zone: Zone):
    zone_dict = zone.model_dump()
    result = zones_collection.insert_one(zone_dict)
    zone_dict["_id"] = str(result.inserted_id)
    return zone_dict

@router.get("/", response_model=List[Zone])
async def read_zones():
    zones = list(zones_collection.find())
    for zone in zones:
        zone["_id"] = str(zone["_id"])
    return zones

@router.get("/{zone_id}", response_model=Zone)
async def read_zone(zone_id: str):
    zone = zones_collection.find_one({"_id": ObjectId(zone_id)})
    if zone:
        zone["_id"] = str(zone["_id"])
        return zone
    raise HTTPException(status_code=404, detail="Zone not found")

@router.put("/{zone_id}", response_model=Zone)
async def update_zone(zone_id: str, zone: Zone):
    zone_dict = zone.model_dump()
    result = zones_collection.replace_one({"_id": ObjectId(zone_id)}, zone_dict)
    if result.matched_count:
        zone_dict["_id"] = zone_id
        return zone_dict
    raise HTTPException(status_code=404, detail="Zone not found")

@router.delete("/{zone_id}", response_model=Zone)
async def delete_zone(zone_id: str):
    result = zones_collection.delete_one({"_id": ObjectId(zone_id)})
    if result.deleted_count:
        return {"_id": zone_id}
    raise HTTPException(status_code=404, detail="Zone not found")

@router.get("/{zone_id}/landscape", response_model=Dict[str, Any])
async def get_zone_landscape(zone_id: str):
    # Find products associated with the zone
    products = list(db["products"].find({"zone_id": zone_id}))
    for product in products:
        product["_id"] = str(product["_id"])
    
    # Collect related data source IDs and system IDs
    data_source_ids = {product["source_id"] for product in products}
    data_sources = list(db["data_sources"].find({"_id": {"$in": list(data_source_ids)}}))
    for data_source in data_sources:
        data_source["_id"] = str(data_source["_id"])
    
    # Collect related system IDs and connector IDs
    system_ids = {data_source["system_id"] for data_source in data_sources}
    systems = list(db["systems"].find({"_id": {"$in": list(system_ids)}}))
    for system in systems:
        system["_id"] = str(system["_id"])
    
    connector_ids = {system["connector_id"] for system in systems}
    connectors = list(db["connectors"].find({"_id": {"$in": list(connector_ids)}}))
    for connector in connectors:
        connector["_id"] = str(connector["_id"])
    
    # Find applications associated with the products
    product_ids = [product["_id"] for product in products]
    applications = list(db["applications"].find({"products": {"$in": product_ids}}))
    for application in applications:
        application["_id"] = str(application["_id"])
    
    # Construct the landscape response
    landscape = {
        "zone_id": zone_id,
        "products": products,
        "data_sources": data_sources,
        "systems": systems,
        "connectors": connectors,
        "applications": applications
    }
    
    return landscape 