from fastapi import APIRouter, HTTPException
from odmantic import AIOEngine
from src.models.data import DataSource
from typing import List
from async_mongo_client import engine  # Assuming this is your engine setup

router = APIRouter()

@router.post("/datasources/", response_model=DataSource)
async def create_datasource(datasource: DataSource):
    await engine.save(datasource)
    return datasource

@router.get("/datasources/", response_model=List[DataSource])
async def list_datasources():
    return await engine.find(DataSource)

@router.get("/datasources/{datasource_id}", response_model=DataSource)
async def get_datasource(datasource_id: str):
    datasource = await engine.find_one(DataSource, DataSource.id == datasource_id)
    if datasource is None:
        raise HTTPException(status_code=404, detail="DataSource not found")
    return datasource

@router.put("/datasources/{datasource_id}", response_model=DataSource)
async def update_datasource(datasource_id: str, datasource_data: DataSource):
    datasource = await engine.find_one(DataSource, DataSource.id == datasource_id)
    if datasource is None:
        raise HTTPException(status_code=404, detail="DataSource not found")
    datasource.name = datasource_data.name
    datasource.system_id = datasource_data.system_id
    datasource.connector_id = datasource_data.connector_id
    datasource.table_name = datasource_data.table_name
    datasource.data_schema = datasource_data.data_schema
    await engine.save(datasource)
    return datasource

@router.delete("/datasources/{datasource_id}", response_model=DataSource)
async def delete_datasource(datasource_id: str):
    datasource = await engine.find_one(DataSource, DataSource.id == datasource_id)
    if datasource is None:
        raise HTTPException(status_code=404, detail="DataSource not found")
    await engine.delete(datasource)
    return datasource 