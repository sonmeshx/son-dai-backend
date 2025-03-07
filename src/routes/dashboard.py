from fastapi import APIRouter, HTTPException, Depends
from models.dashboard import Dashboard, Tile, PopulatedDashboard, TimeResolution, PopulatedTileData, PopulatedDashboardTile, DashboardWithTiles
from typing import List
from bson import ObjectId
from datetime import datetime
from odmantic import AIOEngine
from async_mongo_client import engine
from service.dashboard import DashboardService
from text2sql.trino_runner import TrinoRunner
from bson.errors import InvalidId
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

# Service dependencies
async def get_trino_runner():
    trino_runner = TrinoRunner()
    try:
        yield trino_runner
    finally:
        await trino_runner.close()

async def get_dashboard_service(trino_runner: TrinoRunner = Depends(get_trino_runner)):
    return DashboardService(trino_runner)

# Dashboard endpoints
@router.post("/dashboards/", response_model=Dashboard)
async def create_dashboard(dashboard: Dashboard):
    return await engine.save(dashboard)

@router.get("/dashboards/", response_model=List[Dashboard])
async def list_dashboards():
    return await engine.find(Dashboard)

@router.get("/dashboards/{dashboard_id}", response_model=Dashboard)
async def get_dashboard(dashboard_id: str):
    try:
        dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        return dashboard
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")

@router.put("/dashboards/{dashboard_id}", response_model=Dashboard)
async def update_dashboard(dashboard_id: str, dashboard_data: Dashboard):
    try:
        existing = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not existing:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        
        # Update fields
        existing.name = dashboard_data.name
        existing.description = dashboard_data.description
        existing.tile_ids = dashboard_data.tile_ids
        existing.is_public = dashboard_data.is_public
        existing.layout_type = dashboard_data.layout_type
        existing.updated_at = datetime.now()
        
        # Save
        return await engine.save(existing)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")

@router.delete("/dashboards/{dashboard_id}", response_model=Dashboard)
async def delete_dashboard(dashboard_id: str):
    try:
        dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        
        await engine.delete(dashboard)
        return dashboard
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")

@router.get("/dashboards/{dashboard_id}/landscape", response_model=DashboardWithTiles)
async def get_dashboard_landscape(dashboard_id: str):
    """
    Get a dashboard with full tile details instead of just IDs.
    This is useful for efficient rendering of the dashboard.
    """
    try:
        # Get the dashboard
        dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        
        # Load all tiles
        tiles = []
        for tile_id in dashboard.tile_ids:
            tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
            if tile:
                tiles.append(tile)
        
        # Create response
        dashboard_with_tiles = DashboardWithTiles(
            id=str(dashboard.id),
            name=dashboard.name,
            description=dashboard.description,
            layout_type=dashboard.layout_type,
            tiles=tiles
        )
        
        return dashboard_with_tiles
    except (InvalidId, ValueError) as e:
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")
    except Exception as e:
        logger.error(f"Error getting dashboard landscape: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# Tile endpoints
@router.post("/tiles/", response_model=Tile)
async def create_tile(tile: Tile):
    return await engine.save(tile)

@router.get("/tiles/", response_model=List[Tile])
async def list_tiles():
    return await engine.find(Tile)

@router.get("/tiles/{tile_id}", response_model=Tile)
async def get_tile(tile_id: str):
    try:
        tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")
        return tile
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tile ID format")

@router.put("/tiles/{tile_id}", response_model=Tile)
async def update_tile(tile_id: str, tile_data: Tile):
    try:
        existing = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not existing:
            raise HTTPException(status_code=404, detail="Tile not found")
        
        # Update fields
        existing.name = tile_data.name
        existing.description = tile_data.description
        existing.config = tile_data.config
        existing.refresh_interval = tile_data.refresh_interval
        existing.updated_at = datetime.now()
        
        # Save
        return await engine.save(existing)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tile ID format")

@router.delete("/tiles/{tile_id}", response_model=Tile)
async def delete_tile(tile_id: str):
    try:
        tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")
        
        await engine.delete(tile)
        return tile
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tile ID format")

@router.get("/dashboards/{dashboard_id}/data", response_model=PopulatedDashboard)
async def populate_dashboard(
    dashboard_id: str,
    time_resolution: TimeResolution,
    start_date: datetime,
    dashboard_service: DashboardService = Depends(get_dashboard_service)
):
    """
    Get dashboard data for the specified time period and resolution.
    This endpoint populates the dashboard with data from the configured data sources.
    """
    try:
        # Find the dashboard
        dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        
        # Create populated dashboard
        populated = PopulatedDashboard(
            id=dashboard.id,
            name=dashboard.name,
            description=dashboard.description,
            tile_ids=dashboard.tile_ids,
            is_public=dashboard.is_public,
            created_by=dashboard.created_by,
            created_at=dashboard.created_at,
            updated_at=dashboard.updated_at,
            organization_id=dashboard.organization_id,
            tags=dashboard.tags,
            tiles=[],
            time_period=time_resolution.value,
            start_date=start_date
        )
        
        # Populate tiles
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
        
        populated.tiles = tiles
        return populated
        
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")