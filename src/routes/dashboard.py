from fastapi import APIRouter, HTTPException, Depends
from models.dashboard import Dashboard, Tile, DashboardTile, PopulatedDashboard, TimeResolution, MetricConfig, PopulatedTileData, PopulatedDashboardTile
from typing import List
from bson import ObjectId
from async_mongo_client import engine
from datetime import datetime
from odmantic import AIOEngine
from services.dashboard import DashboardService
from text2sql.trino_runner import TrinoRunner

router = APIRouter()

# Initialize services
trino_runner = TrinoRunner()
dashboard_service = DashboardService(trino_runner)

# Dashboard endpoints
@router.post("/dashboards/", response_model=Dashboard)
async def create_dashboard(dashboard: Dashboard):
    await engine.save(dashboard)
    return dashboard

@router.get("/dashboards/", response_model=List[Dashboard])
async def list_dashboards():
    return await engine.find(Dashboard)

@router.get("/dashboards/{dashboard_id}", response_model=Dashboard)
async def get_dashboard(dashboard_id: str):
    dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    return dashboard

@router.put("/dashboards/{dashboard_id}", response_model=Dashboard)
async def update_dashboard(dashboard_id: str, dashboard_data: Dashboard):
    dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    
    # Update fields
    dashboard.name = dashboard_data.name
    dashboard.description = dashboard_data.description
    dashboard.tile_ids = dashboard_data.tile_ids
    dashboard.is_public = dashboard_data.is_public
    dashboard.tags = dashboard_data.tags
    dashboard.updated_at = dashboard_data.updated_at
    
    await engine.save(dashboard)
    return dashboard

@router.delete("/dashboards/{dashboard_id}", response_model=Dashboard)
async def delete_dashboard(dashboard_id: str):
    dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    await engine.delete(dashboard)
    return dashboard


# Tile endpoints
@router.post("/tiles/", response_model=Tile)
async def create_tile(tile: Tile):
    await engine.save(tile)
    return tile

@router.get("/tiles/", response_model=List[Tile])
async def list_tiles():
    return await engine.find(Tile)

@router.get("/tiles/{tile_id}", response_model=Tile)
async def get_tile(tile_id: str):
    tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
    if tile is None:
        raise HTTPException(status_code=404, detail="Tile not found")
    return tile

@router.put("/tiles/{tile_id}", response_model=Tile)
async def update_tile(tile_id: str, tile_data: Tile):
    tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
    if tile is None:
        raise HTTPException(status_code=404, detail="Tile not found")
    
    # Update fields
    tile.name = tile_data.name
    tile.description = tile_data.description
    tile.config = tile_data.config
    tile.updated_at = tile_data.updated_at
    
    await engine.save(tile)
    return tile

@router.delete("/tiles/{tile_id}", response_model=Tile)
async def delete_tile(tile_id: str):
    tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
    if tile is None:
        raise HTTPException(status_code=404, detail="Tile not found")
    await engine.delete(tile)
    return tile

@router.get("/dashboards/{dashboard_id}/data", response_model=PopulatedDashboard)
async def populate_dashboard(
    dashboard_id: str,
    time_resolution: TimeResolution,
    start_date: datetime,
):
    """Get dashboard with populated data for the specified time period"""
    # Get dashboard
    dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
    if not dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    
    # Get all tiles referenced in the dashboard
    tiles = []
    for tile_id in dashboard.tile_ids:
        tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not tile:
            continue
            
        # Calculate historical date based on time resolution
        historical_date = None
        if time_resolution == TimeResolution.DAY:
            historical_date = start_date.replace(day=start_date.day - 1)
        elif time_resolution == TimeResolution.WEEK:
            historical_date = start_date.replace(day=start_date.day - 7)
        elif time_resolution == TimeResolution.MONTH:
            historical_date = start_date.replace(month=start_date.month - 1)
            
        # Get current and historical values
        current_value = await dashboard_service.get_aggregated_value(tile.config, start_date)
        historical_value = await dashboard_service.get_aggregated_value(tile.config, historical_date) if historical_date else None
        
        # Calculate change percentage
        change_percentage = None
        if historical_value is not None and historical_value != 0:
            change_percentage = ((current_value - historical_value) / historical_value) * 100
            
        # Create populated tile data
        tile_data = PopulatedTileData(
            current_value=current_value or 0.0,
            historical_value=historical_value,
            change_percentage=change_percentage,
            metadata={
                "time_resolution": time_resolution,
                "start_date": start_date.isoformat(),
                "historical_date": historical_date.isoformat() if historical_date else None
            }
        )
        
        tiles.append(PopulatedDashboardTile(
            tile_id=tile_id,
            data=tile_data
        ))
    
    # Create populated dashboard
    return PopulatedDashboard(
        **dashboard.dict(),
        tiles=tiles,
        time_period=time_resolution,
        start_date=start_date
    )