from fastapi import APIRouter, HTTPException, Depends
from models.dashboard import Dashboard, Tile, DashboardTile, PopulatedDashboard, TimeResolution, MetricConfig, PopulatedTileData, PopulatedDashboardTile, DashboardWithTiles
from typing import List, Dict, Optional, Any
from bson import ObjectId
from datetime import datetime
from odmantic import AIOEngine
from async_mongo_client import engine
from services.dashboard import DashboardService
from services.trino_runner import TrinoRunner
from bson.errors import InvalidId
import logging

logger = logging.getLogger(__name__)

# Service dependencies
_trino_runner: Optional[TrinoRunner] = None
_dashboard_service: Optional[DashboardService] = None

def get_dashboard_service() -> DashboardService:
    """Get or create the dashboard service with shared Trino runner"""
    global _trino_runner, _dashboard_service
    if _dashboard_service is None:
        _trino_runner = TrinoRunner()
        _dashboard_service = DashboardService(_trino_runner)
    return _dashboard_service

async def get_trino_runner():
    """FastAPI dependency that provides access to the shared Trino runner"""
    # Get or create the shared service
    service = get_dashboard_service()
    try:
        yield service.trino_runner
    except Exception as e:
        logger.error(f"Error in Trino runner dependency: {e}")
        raise
    # Note: We don't close the runner here since it's shared

async def get_dashboard_service_dep():
    """FastAPI dependency that provides access to the shared dashboard service"""
    # Get or create the shared service
    service = get_dashboard_service()
    try:
        yield service
    except Exception as e:
        logger.error(f"Error in dashboard service dependency: {e}")
        raise
    # Note: We don't close resources here since they're shared

async def cleanup_dashboard_service():
    """Cleanup the dashboard service resources"""
    global _trino_runner, _dashboard_service
    if _trino_runner is not None:
        await _trino_runner.close()
        _trino_runner = None
        _dashboard_service = None
        logger.info("Cleaned up dashboard service resources")

router = APIRouter()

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

# Cache management endpoints
@router.post("/dashboards/cache/populate", response_model=List[Dict[str, Any]])
async def populate_all_dashboards_cache(
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep)
):
    """Pre-populate cache for all dashboards to improve performance"""
    return await dashboard_service.pre_populate_all_dashboards()

@router.post("/dashboards/{dashboard_id}/cache/populate", response_model=Dict[str, Any])
async def populate_dashboard_cache(
    dashboard_id: str,
    date: Optional[datetime] = None,
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep)
):
    """Pre-populate cache for a specific dashboard to improve performance"""
    try:
        # Get the dashboard
        dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        
        # Get all tiles in this dashboard
        tiles = []
        for tile_id in dashboard.tile_ids:
            try:
                tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                if tile:
                    tiles.append(tile)
            except (ValueError, InvalidId) as e:
                logger.warning(f"Invalid tile ID format: {tile_id} - {e}")
            except Exception as e:
                logger.error(f"Error finding tile {tile_id}: {e}")
        
        # Use provided date or current date
        if date is None:
            date = datetime.now()
        
        # Pre-populate cache
        return await dashboard_service.pre_populate_dashboard(dashboard, tiles, date)
    except (InvalidId, ValueError):
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")
    except Exception as e:
        logger.error(f"Error populating cache: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/dashboards/cache/clear")
async def clear_all_cache():
    """Clear the entire cache for all dashboards"""
    from services.cache import metric_cache
    await metric_cache.clear()
    return {"message": "Cache cleared successfully"}

@router.post("/dashboards/cache/clear-expired")
async def clear_expired_cache():
    """Clear only expired cache entries"""
    from services.cache import metric_cache
    removed = await metric_cache.clear_expired()
    return {"message": f"Cleared {removed} expired cache entries"}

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
    use_cache: bool = True,
    refresh_cache: bool = False,
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep)
):
    """
    Get dashboard data for the specified time period and resolution.
    This endpoint populates the dashboard with data from the configured data sources.
    
    Args:
        dashboard_id: The ID of the dashboard to populate
        time_resolution: The time resolution to use (day, week, month)
        start_date: The start date for the data
        use_cache: Whether to use cached values (default: True)
        refresh_cache: Whether to force refresh of cached values (default: False)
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
            try:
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
                    
                # Get current and historical values with quality scores
                current_value, current_quality = await dashboard_service.get_aggregated_value(
                    tile.config, 
                    start_date, 
                    use_cache=use_cache, 
                    refresh_cache=refresh_cache
                )
                
                historical_value = None
                historical_quality = None
                if historical_date:
                    historical_value, historical_quality = await dashboard_service.get_aggregated_value(
                        tile.config, 
                        historical_date, 
                        use_cache=use_cache, 
                        refresh_cache=refresh_cache
                    )
                
                # Calculate change percentage
                change_percentage = None
                if historical_value is not None and historical_value != 0:
                    change_percentage = ((current_value - historical_value) / historical_value) * 100
                    
                # Create populated tile data
                tile_data = PopulatedTileData(
                    current_value=current_value or 0.0,
                    historical_value=historical_value,
                    change_percentage=change_percentage,
                    quality_score=current_quality,
                    metadata={
                        "time_resolution": time_resolution,
                        "start_date": start_date.isoformat(),
                        "historical_date": historical_date.isoformat() if historical_date else None,
                        "cached": use_cache and not refresh_cache,
                        "historical_quality_score": historical_quality
                    }
                )
                
                tiles.append(PopulatedDashboardTile(
                    tile_id=tile_id,
                    data=tile_data
                ))
            except (ValueError, InvalidId) as e:
                logger.warning(f"Invalid tile ID format: {tile_id} - {e}")
            except Exception as e:
                logger.error(f"Error processing tile {tile_id}: {e}")
        
        populated.tiles = tiles
        populated.last_refresh = datetime.now()
        return populated
        
    except (InvalidId, ValueError) as e:
        logger.error(f"Invalid dashboard ID format: {dashboard_id} - {e}")
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")
    except Exception as e:
        logger.error(f"Error populating dashboard: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))