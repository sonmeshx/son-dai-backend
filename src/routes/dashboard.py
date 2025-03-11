from fastapi import APIRouter, HTTPException, Depends
from models.dashboard import Dashboard, Tile, PopulatedDashboard, TimeResolution, MetricConfig, PopulatedTileData, PopulatedDashboardTile, DashboardWithTiles, TimePeriod
from typing import List, Dict, Optional, Any
from bson import ObjectId
from datetime import datetime, timedelta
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

@router.get("/tiles/{tile_id}/derived/{dimension_value}", response_model=PopulatedTileData)
async def get_derived_tile_data(
    tile_id: str,
    dimension_value: str,
    time_resolution: TimeResolution,
    start_date: datetime,
    use_cache: bool = True,
    refresh_cache: bool = False,
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep)
):
    """
    Get data for a derived tile based on a specific dimension value
    
    Args:
        tile_id: ID of the base tile
        dimension_value: Value of the secondary dimension to filter by
        time_resolution: Time resolution to use
        start_date: Date to get data for
        use_cache: Whether to use the cache
        refresh_cache: Whether to force a refresh of the cache
    """
    try:
        # Get the tile
        tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")
            
        # Check if this tile has secondary dimension config
        if not tile.config.table_config.secondary_dimension:
            raise HTTPException(status_code=400, detail="This tile does not support derived data")
            
        # Generate historical date based on time resolution
        historical_date = None
        if time_resolution == TimeResolution.DAY:
            historical_date = start_date - timedelta(days=1)
        elif time_resolution == TimeResolution.WEEK:
            historical_date = start_date - timedelta(days=7)
        elif time_resolution == TimeResolution.MONTH:
            # Use the first day of the previous month
            if start_date.month == 1:
                historical_date = start_date.replace(year=start_date.year-1, month=12, day=1)
            else:
                historical_date = start_date.replace(month=start_date.month-1, day=1)
                
        # Get current value
        current_value, current_quality = await dashboard_service.get_derived_tile_value(
            tile.config, 
            start_date, 
            dimension_value,
            use_cache, 
            refresh_cache
        )
        
        # Get historical value if applicable
        historical_value = None
        historical_quality = None
        if historical_date:
            historical_value, historical_quality = await dashboard_service.get_derived_tile_value(
                tile.config, 
                historical_date, 
                dimension_value,
                use_cache, 
                refresh_cache
            )
        
        # Calculate change percentage if we have both values
        change_percentage = None
        if historical_value is not None and current_value is not None and historical_value != 0:
            change_percentage = ((current_value - historical_value) / abs(historical_value)) * 100
            
        # Create populated tile data
        return PopulatedTileData(
            current_value=current_value,  # Return null if no data available
            historical_value=historical_value,
            change_percentage=change_percentage,
            quality_score=current_quality,
            metadata={
                "time_resolution": time_resolution,
                "start_date": start_date.isoformat(),
                "historical_date": historical_date.isoformat() if historical_date else None,
                "cached": use_cache and not refresh_cache,
                "historical_quality_score": historical_quality,
                "dimension": tile.config.table_config.secondary_dimension,
                "dimension_value": dimension_value
            }
        )
    except (InvalidId, ValueError) as e:
        logger.error(f"Invalid tile ID format: {tile_id} - {e}")
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    except Exception as e:
        logger.error(f"Error getting derived tile data: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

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
    Get populated dashboard data with values for all tiles
    
    Args:
        dashboard_id: ID of the dashboard to populate
        time_resolution: Time resolution to use
        start_date: Date to get data for
        use_cache: Whether to use the cache
        refresh_cache: Whether to force a refresh of the cache
    """
    try:
        # Get the dashboard
        dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        
        # Create populated dashboard (copy attributes from the original)
        populated = PopulatedDashboard(
            id=dashboard.id,
            name=dashboard.name,
            description=dashboard.description,
            tile_ids=dashboard.tile_ids,
            is_public=dashboard.is_public,
            time_period=TimePeriod(time_resolution.value),
            start_date=start_date,
            created_by=dashboard.created_by,
            created_at=dashboard.created_at,
            updated_at=dashboard.updated_at,
            organization_id=dashboard.organization_id,
            tags=dashboard.tags
        )
        
        # Generate historical date based on time resolution
        historical_date = None
        if time_resolution == TimeResolution.DAY:
            historical_date = start_date - timedelta(days=1)
        elif time_resolution == TimeResolution.WEEK:
            historical_date = start_date - timedelta(days=7)
        elif time_resolution == TimeResolution.MONTH:
            # Use the first day of the previous month
            if start_date.month == 1:
                historical_date = start_date.replace(year=start_date.year-1, month=12, day=1)
            else:
                historical_date = start_date.replace(month=start_date.month-1, day=1)
        
        # Populate data for each tile
        tiles = []
        for tile_id in dashboard.tile_ids:
            try:
                # Get the tile
                tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                if not tile:
                    logger.warning(f"Tile not found: {tile_id}")
                    continue
                
                # Get current value based on tile type (regular or derived)
                current_value = None
                current_quality = None
                
                if tile.is_derived and tile.parent_tile_id and tile.dimension_value:
                    # For derived tiles, get the value for the specific dimension
                    parent_tile = await engine.find_one(Tile, Tile.id == ObjectId(tile.parent_tile_id))
                    if parent_tile and parent_tile.config.table_config.secondary_dimension:
                        # Use the regular tile value as it already has the dimension filter
                        current_value, current_quality = await dashboard_service.get_aggregated_value(
                            tile.config, 
                            start_date, 
                            use_cache, 
                            refresh_cache
                        )
                else:
                    # For regular tiles, use the regular method
                    current_value, current_quality = await dashboard_service.get_aggregated_value(
                        tile.config, 
                        start_date, 
                        use_cache, 
                        refresh_cache
                    )
                
                # Get historical value if applicable
                historical_value = None
                historical_quality = None
                if historical_date:
                    if tile.is_derived and tile.parent_tile_id and tile.dimension_value:
                        # For derived tiles, get the historical value for the specific dimension
                        historical_value, historical_quality = await dashboard_service.get_aggregated_value(
                            tile.config, 
                            historical_date, 
                            use_cache, 
                            refresh_cache
                        )
                    else:
                        # For regular tiles, use the regular method
                        historical_value, historical_quality = await dashboard_service.get_aggregated_value(
                            tile.config, 
                            historical_date, 
                            use_cache, 
                            refresh_cache
                        )
                
                # Calculate change percentage if we have both values
                change_percentage = None
                if historical_value is not None and current_value is not None and historical_value != 0:
                    change_percentage = ((current_value - historical_value) / abs(historical_value)) * 100
                
                # Create populated tile data
                tile_data = PopulatedTileData(
                    current_value=current_value,  # Return null if no data available
                    historical_value=historical_value,
                    change_percentage=change_percentage,
                    quality_score=current_quality,
                    metadata={
                        "time_resolution": time_resolution,
                        "start_date": start_date.isoformat(),
                        "historical_date": historical_date.isoformat() if historical_date else None,
                        "cached": use_cache and not refresh_cache,
                        "historical_quality_score": historical_quality,
                        "is_derived": tile.is_derived,
                        "dimension_value": tile.dimension_value if tile.is_derived else None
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

@router.get("/tiles/{tile_id}/dimensions", response_model=Dict[str, List[str]])
async def get_tile_dimensions(
    tile_id: str,
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep)
):
    """
    Get available dimension values for a tile with secondary dimension
    
    Args:
        tile_id: ID of the tile
    """
    try:
        # Get the tile
        tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")
            
        # Check if this tile has secondary dimension config
        if not tile.config.table_config.secondary_dimension:
            raise HTTPException(status_code=400, detail="This tile does not have secondary dimensions")
            
        # Get the dimension values using a Trino query
        dimension = tile.config.table_config.secondary_dimension
        table_name = f"{tile.config.table_config.catalog}.{tile.config.table_config.db_schema}.{tile.config.table_config.table_name}"
        
        # Query for distinct values
        query = f"""
        SELECT DISTINCT {dimension}
        FROM {table_name}
        WHERE {dimension} IS NOT NULL
        ORDER BY {dimension}
        LIMIT 100
        """
        
        success, result = await dashboard_service.trino_runner.execute_query(query)
        
        if not success:
            logger.error(f"Error querying dimension values: {result}")
            raise HTTPException(status_code=500, detail="Failed to query dimension values")
            
        # Extract dimension values
        values = [str(row[dimension]) for row in result if row[dimension] is not None]
        
        return {
            "dimension": dimension,
            "values": values
        }
        
    except (InvalidId, ValueError) as e:
        logger.error(f"Invalid tile ID format: {tile_id} - {e}")
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    except Exception as e:
        logger.error(f"Error getting tile dimensions: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/tiles/{tile_id}/derived", response_model=Tile)
async def create_derived_tile(
    tile_id: str,
    dimension_value: str,
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep)
):
    """
    Create a derived tile from a base tile for a specific dimension value
    
    Args:
        tile_id: ID of the base tile
        dimension_value: Value of the secondary dimension for this derived tile
    """
    try:
        # Get the parent tile
        parent_tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not parent_tile:
            raise HTTPException(status_code=404, detail="Parent tile not found")
            
        # Check if parent tile has secondary dimension
        if not parent_tile.config.table_config.secondary_dimension:
            raise HTTPException(status_code=400, detail="Parent tile does not have a secondary dimension")
            
        # Check if a derived tile with this dimension value already exists
        existing_tile = await engine.find_one(
            Tile, 
            (Tile.parent_tile_id == str(parent_tile.id)) & 
            (Tile.dimension_value == dimension_value)
        )
        if existing_tile:
            raise HTTPException(status_code=400, detail=f"A derived tile for value '{dimension_value}' already exists")
            
        # Create a copy of the parent tile's config
        parent_config_dict = parent_tile.config.dict()
        
        # Create a new metric config for the derived tile
        new_config = MetricConfig(**parent_config_dict)
        await engine.save(new_config)
        
        # Update filters to include the dimension filter
        dimension_name = parent_tile.config.table_config.secondary_dimension
        new_config.table_config.filters[dimension_name] = dimension_value
        await engine.save(new_config.table_config)
        
        # Create the derived tile
        derived_tile = Tile(
            name=f"{parent_tile.name} - {dimension_value}",
            description=f"Derived from {parent_tile.name} for {dimension_name}={dimension_value}",
            config=new_config,
            refresh_interval=parent_tile.refresh_interval,
            is_derived=True,
            parent_tile_id=str(parent_tile.id),
            dimension_value=dimension_value,
            created_by=parent_tile.created_by,
            organization_id=parent_tile.organization_id,
            tags=parent_tile.tags.copy() if parent_tile.tags else []
        )
        
        # Save to database
        await engine.save(derived_tile)
        
        return derived_tile
        
    except (InvalidId, ValueError) as e:
        logger.error(f"Invalid tile ID format: {tile_id} - {e}")
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    except Exception as e:
        logger.error(f"Error creating derived tile: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/tiles/{tile_id}/derived", response_model=List[Tile])
async def get_derived_tiles(
    tile_id: str
):
    """
    Get all derived tiles for a parent tile
    
    Args:
        tile_id: ID of the parent tile
    """
    try:
        # Verify the parent tile exists
        parent_tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not parent_tile:
            raise HTTPException(status_code=404, detail="Parent tile not found")
        
        # Get all derived tiles
        derived_tiles = await engine.find(Tile, Tile.parent_tile_id == str(parent_tile.id))
        
        return derived_tiles
    except (InvalidId, ValueError) as e:
        logger.error(f"Invalid tile ID format: {tile_id} - {e}")
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    except Exception as e:
        logger.error(f"Error fetching derived tiles: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/tiles/{tile_id}/derived/bulk", response_model=List[Tile])
async def create_derived_tiles_bulk(
    tile_id: str,
    dimension_values: List[str],
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep)
):
    """
    Create multiple derived tiles from a base tile in a single operation
    
    Args:
        tile_id: ID of the base tile
        dimension_values: List of dimension values to create derived tiles for
    """
    try:
        # Get the parent tile
        parent_tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not parent_tile:
            raise HTTPException(status_code=404, detail="Parent tile not found")
            
        # Check if parent tile has secondary dimension
        if not parent_tile.config.table_config.secondary_dimension:
            raise HTTPException(status_code=400, detail="Parent tile does not have a secondary dimension")
        
        # Get existing derived tiles to avoid duplicates
        existing_tiles = await engine.find(Tile, Tile.parent_tile_id == str(parent_tile.id))
        existing_values = {tile.dimension_value for tile in existing_tiles}
        
        # Filter out values that already have derived tiles
        new_values = [value for value in dimension_values if value not in existing_values]
        
        if not new_values:
            return []
            
        # Create derived tiles for each new value
        created_tiles = []
        dimension_name = parent_tile.config.table_config.secondary_dimension
        
        for value in new_values:
            # Create a copy of the parent tile's config
            parent_config_dict = parent_tile.config.dict()
            
            # Create a new metric config for the derived tile
            new_config = MetricConfig(**parent_config_dict)
            await engine.save(new_config)
            
            # Update filters to include the dimension filter
            new_config.table_config.filters[dimension_name] = value
            await engine.save(new_config.table_config)
            
            # Create the derived tile
            derived_tile = Tile(
                name=f"{parent_tile.name} - {value}",
                description=f"Derived from {parent_tile.name} for {dimension_name}={value}",
                config=new_config,
                refresh_interval=parent_tile.refresh_interval,
                is_derived=True,
                parent_tile_id=str(parent_tile.id),
                dimension_value=value,
                created_by=parent_tile.created_by,
                organization_id=parent_tile.organization_id,
                tags=parent_tile.tags.copy() if parent_tile.tags else []
            )
            
            # Save to database
            await engine.save(derived_tile)
            created_tiles.append(derived_tile)
        
        return created_tiles
        
    except (InvalidId, ValueError) as e:
        logger.error(f"Invalid tile ID format: {tile_id} - {e}")
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    except Exception as e:
        logger.error(f"Error creating derived tiles: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))