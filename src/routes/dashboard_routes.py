from fastapi import APIRouter, HTTPException, Depends
from models.dashboard_models import Dashboard, Tile, PopulatedDashboard, TimeResolution, TileConfig, PopulatedTileData, PopulatedDashboardTile, DashboardWithTiles, TimePeriod, ReferenceMetricType, ReferenceMetric, ReferenceValue
from typing import List, Dict, Optional, Any
from bson import ObjectId
from datetime import datetime, timedelta, UTC
from odmantic import AIOEngine
from async_mongo_client import engine
from services.dashboard_service import DashboardService
from services.trino_runner import TrinoRunner
from bson.errors import InvalidId
from config import config
from services.postgres_service import postgres_service
from services.user_service import user_service
from auth import get_current_user
from uuid import UUID
import logging

logger = logging.getLogger(__name__)

# Service dependencies
_trino_runner: Optional[TrinoRunner] = None
_dashboard_service: Optional[DashboardService] = None

def get_dashboard_service() -> DashboardService:
    """Get or create the dashboard service with shared Trino runner"""
    global _trino_runner, _dashboard_service
    if _dashboard_service is None:
        logger.info("Creating dashboard service")
        _trino_runner = TrinoRunner(query_timeout=config.trino_query_timeout)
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
@router.post("/dashboards", response_model=Dashboard)
async def create_dashboard(dashboard: Dashboard, user: dict = Depends(get_current_user)):
    """
    Create a new dashboard
    
    You can specify reference metrics in the reference_metrics list.
    Each reference metric type will be applied only to tiles that support it.
    Note: Target values should be set directly on tiles using the target_value field,
    rather than using dashboard-level reference metrics.
    
    The dashboard will be associated with the user's organization automatically.
    """
    # Validate reference metrics if present
    if dashboard.reference_metrics:
        for i, ref_metric in enumerate(dashboard.reference_metrics):
            # Remove target value validation as we'll use tile's target_value instead
            
            # Ensure moving average has window_size
            if ref_metric.type == ReferenceMetricType.MOVING_AVERAGE and "window_size" not in ref_metric.params:
                raise HTTPException(
                    status_code=400,
                    detail=f"Reference metric of type 'moving_average' at index {i} must have window_size in params"
                )
    
    # Set creator information
    dashboard.created_by = user.get("sub")
    
    # Get user's organization ID
    if not dashboard.organization_id:
        user_org_ids = await user_service.get_user_organization_ids(user)
        if user_org_ids and len(user_org_ids) > 0:
            dashboard.organization_id = user_org_ids[0]
            logger.info(f"Setting organization_id {user_org_ids[0]} for new dashboard")
    
    return await engine.save(dashboard)

@router.get("/dashboards", response_model=List[Dashboard])
async def list_dashboards(organization_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    """
    List dashboards, filtered by organization ID
    
    If organization_id is provided as a query parameter, it will filter by that specific organization.
    Otherwise, it will return dashboards from all organizations the user belongs to.
    """
    try:
        # Get all user's organization IDs
        user_org_ids = await user_service.get_user_organization_ids(user)
        
        if not user_org_ids:
            logger.warning(f"No organizations found for user {user.get('sub')}")
            return []
            
        # If specific organization_id is provided, check if user belongs to it
        if organization_id:
            if organization_id in user_org_ids:
                # Find dashboards for this specific organization only
                dashboards = await engine.find(Dashboard, Dashboard.organization_id == organization_id)
                logger.info(f"Found {len(dashboards)} dashboards for specified organization {organization_id}")
            else:
                # User does not belong to this organization, return empty list
                logger.warning(f"User {user.get('sub')} attempted to access organization {organization_id} but does not belong to it")
                return []
        else:
            # Create query for all user's organizations
            query = None
            for org_id in user_org_ids:
                if query is None:
                    query = (Dashboard.organization_id == org_id)
                else:
                    query = query | (Dashboard.organization_id == org_id)
                
            # Find dashboards for all of the user's organizations
            dashboards = await engine.find(Dashboard, query)
            logger.info(f"Found {len(dashboards)} dashboards for user's organizations {user_org_ids}")
        
        return dashboards
    except Exception as e:
        logger.error(f"Error listing dashboards: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/dashboards/{dashboard_id}", response_model=Dashboard)
async def get_dashboard(dashboard_id: str, user: dict = Depends(get_current_user)):
    """
    Get a dashboard by ID
    
    Only returns the dashboard if it belongs to one of the user's organizations or is public
    """
    try:
        obj_id = ObjectId(dashboard_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")
    
    # Get the dashboard
    dashboard = await engine.find_one(Dashboard, Dashboard.id == obj_id)
    if not dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    
    # Check if user has access to this dashboard
    if dashboard.is_public:
        #Public dashboards are accessible to all
        return dashboard
        
    # Check user's organizations
    user_org_ids = await user_service.get_user_organization_ids(user)
    if dashboard.organization_id in user_org_ids:
        return dashboard
    
    # User does not have access to this dashboard
    raise HTTPException(status_code=403, detail="You don't have access to this dashboard")

@router.get("/dashboards/{dashboard_id}/landscape", response_model=DashboardWithTiles)
async def get_dashboard_landscape(dashboard_id: str, user: dict = Depends(get_current_user)):
    """
    Get a dashboard with full tile details instead of just IDs.
    This is useful for efficient rendering of the dashboard.
    
    Only returns the dashboard if it belongs to one of the user's organizations or is public.
    """
    try:
        # Get the dashboard
        dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        
        # Check if user has access to this dashboard
        if not dashboard.is_public:
            # Check user's organizations
            user_org_ids = await user_service.get_user_organization_ids(user)
            if dashboard.organization_id not in user_org_ids:
                # User does not have access to this dashboard
                raise HTTPException(status_code=403, detail="You don't have access to this dashboard")
        
        # Load all tiles
        tiles = []
        for tile_id in dashboard.tile_ids:
            tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
            if tile:
                # Fix table_name in tile config if concatenated
                if tile.config and "table_name" in tile.config:
                    table_name = tile.config["table_name"]
                    if "." in table_name:
                        parts = table_name.split(".")
                        if len(parts) == 3:  # catalog.schema.table pattern
                            tile.config["table_name"] = parts[2]
                
                tiles.append(tile)
        
        # Create response
        dashboard_with_tiles = DashboardWithTiles(
            id=str(dashboard.id),
            name=dashboard.name,
            description=dashboard.description,
            imageUrl=dashboard.imageUrl,
            tiles=tiles,
            organization_id=dashboard.organization_id,
            metadata=dashboard.metadata
        )
        
        return dashboard_with_tiles
    except (InvalidId, ValueError) as e:
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")
    except Exception as e:
        logger.error(f"Error getting dashboard landscape: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/dashboards/{dashboard_id}", response_model=Dashboard)
async def update_dashboard(dashboard_id: str, dashboard_update: Dashboard):
    """
    Update an existing dashboard
    
    You can update the reference metrics in the reference_metrics list.
    Each reference metric will only be applied to tiles that support that metric type.
    Note: Target values should be set directly on tiles using the target_value field,
    rather than using dashboard-level reference metrics.
    """
    try:
        obj_id = ObjectId(dashboard_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")
    
    # Get existing dashboard
    dashboard = await engine.find_one(Dashboard, Dashboard.id == obj_id)
    if not dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    
    # Validate reference metrics if present
    if dashboard_update.reference_metrics:
        for i, ref_metric in enumerate(dashboard_update.reference_metrics):
            # Remove target value validation as we'll use tile's target_value instead
            
            # Ensure moving average has window_size
            if ref_metric.type == ReferenceMetricType.MOVING_AVERAGE and "window_size" not in ref_metric.params:
                raise HTTPException(
                    status_code=400,
                    detail=f"Reference metric of type 'moving_average' at index {i} must have window_size in params"
                )
    
    # Update fields
    for field, value in dashboard_update.model_dump(exclude={"id"}).items():
        setattr(dashboard, field, value)
    
    # Update the updated_at timestamp
    dashboard.updated_at = datetime.now(UTC)
    
    # Save the updated dashboard
    await engine.save(dashboard)
    return dashboard

@router.delete("/dashboards/{dashboard_id}", response_model=Dashboard)
async def delete_dashboard(dashboard_id: str, user: dict = Depends(get_current_user)):
    """
    Delete a dashboard
    
    Only allows deletion if the dashboard belongs to one of the user's organizations.
    """
    try:
        dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        
        # Check if user has access to delete this dashboard
        user_org_ids = await user_service.get_user_organization_ids(user)
        if dashboard.organization_id not in user_org_ids:
            # User does not have permission to delete this dashboard
            raise HTTPException(status_code=403, detail="You don't have permission to delete this dashboard")
        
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
@router.post("/tiles", response_model=Tile)
async def create_tile(tile: Tile):
    """
    Create a new dashboard tile
    
    You can specify which reference metric types this tile supports in the supported_reference_metrics field.
    The actual reference metric configurations will be defined at the dashboard level.
    You can also set a direct target_value on the tile for simpler setup.
    """
    # If target_value is provided, automatically add TARGET to supported reference metrics
    if tile.target_value is not None and ReferenceMetricType.TARGET not in tile.supported_reference_metrics:
        tile.supported_reference_metrics.append(ReferenceMetricType.TARGET)
    
    # Validate that supported_reference_metrics only contains valid types
    for metric_type in tile.supported_reference_metrics:
        if not isinstance(metric_type, ReferenceMetricType):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid reference metric type: {metric_type}"
            )
    
    return await engine.save(tile)

@router.get("/tiles", response_model=List[Tile])
async def list_tiles():
    # Get all tiles from database
    tiles = await engine.find(Tile)
    
    # Fix table_name in each tile's config
    for tile in tiles:
        if tile.config and "table_name" in tile.config:
            # Check if table_name contains catalog and schema
            table_name = tile.config["table_name"]
            if "." in table_name:
                # Split by dots and use the last part as the actual table name
                parts = table_name.split(".")
                if len(parts) == 3:  # catalog.schema.table pattern
                    tile.config["table_name"] = parts[2]
    
    return tiles

@router.get("/tiles/{tile_id}", response_model=Tile)
async def get_tile(tile_id: str):
    """
    Get a tile by ID
    """
    try:
        obj_id = ObjectId(tile_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    
    tile = await engine.find_one(Tile, Tile.id == obj_id)
    if not tile:
        raise HTTPException(status_code=404, detail="Tile not found")
    
    return tile

@router.put("/tiles/{tile_id}", response_model=Tile)
async def update_tile(tile_id: str, tile_update: Tile):
    """
    Update an existing dashboard tile
    
    You can update which reference metric types this tile supports in the supported_reference_metrics field.
    You can also set a direct target_value on the tile for simpler setup.
    """
    try:
        obj_id = ObjectId(tile_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    
    # If target_value is provided, automatically add TARGET to supported reference metrics
    if tile_update.target_value is not None and ReferenceMetricType.TARGET not in tile_update.supported_reference_metrics:
        tile_update.supported_reference_metrics.append(ReferenceMetricType.TARGET)
        
    # Validate that supported_reference_metrics only contains valid types
    for metric_type in tile_update.supported_reference_metrics:
        if not isinstance(metric_type, ReferenceMetricType):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid reference metric type: {metric_type}"
            )
    
    # Get existing tile
    tile = await engine.find_one(Tile, Tile.id == obj_id)
    if not tile:
        raise HTTPException(status_code=404, detail="Tile not found")
        
    # Update fields
    for field, value in tile_update.model_dump(exclude={"id"}).items():
        setattr(tile, field, value)
        
    # Update the updated_at timestamp
    tile.updated_at = datetime.now(UTC)
    
    # Save the updated tile
    await engine.save(tile)
    return tile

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
        secondary_dimension = tile.config.get("secondary_dimension")
        if not secondary_dimension:
            raise HTTPException(status_code=400, detail="This tile does not support derived data")
            
        # Generate historical date based on time resolution
        historical_date = None
        if time_resolution == TimeResolution.DAY:
            historical_date = start_date - timedelta(days=1)
        elif time_resolution == TimeResolution.WEEK:
            # For "previous week", use the same day of last week (not just 7 days ago)
            historical_date = start_date - timedelta(days=7)
        elif time_resolution == TimeResolution.MONTH:
            # Use the first day of the previous month
            if start_date.month == 1:
                historical_date = start_date.replace(year=start_date.year-1, month=12, day=1)
            else:
                historical_date = start_date.replace(month=start_date.month-1, day=1)
        
        # Clone the config and add dimension filter
        modified_config = tile.config.copy()
        
        # Add the dimension filter if not already present
        if "filters" not in modified_config:
            modified_config["filters"] = {}
        if dimension_value not in modified_config["filters"].get(secondary_dimension, ""):
            modified_config["filters"][secondary_dimension] = dimension_value
        
        # Get current and historical values in a single query
        current_result, historical_result = await dashboard_service.get_aggregated_values_with_history(
            modified_config,
            start_date,
            historical_date,
            use_cache,
            refresh_cache
        )
        
        current_value, current_quality, error = current_result
        historical_value, _, _ = historical_result if historical_result else (None, None, None)
        
        # Create reference_values dictionary
        reference_values = {}
        
        # Add time-based reference metrics first (previous day/week/month)
        if historical_value is not None:
            # Calculate change percentage
            change_percentage = None
            if current_value is not None and historical_value != 0:
                change_percentage = ((current_value - historical_value) / abs(historical_value)) * 100
            
            # Use enum types as keys and ReferenceValue objects as values
            if time_resolution == TimeResolution.DAY:
                reference_values[ReferenceMetricType.PREVIOUS_DAY.value] = ReferenceValue(
                    value=historical_value,
                    change_percentage=change_percentage
                )
            elif time_resolution == TimeResolution.WEEK:
                reference_values[ReferenceMetricType.PREVIOUS_WEEK.value] = ReferenceValue(
                    value=historical_value,
                    change_percentage=change_percentage
                )
            elif time_resolution == TimeResolution.MONTH:
                reference_values[ReferenceMetricType.PREVIOUS_MONTH.value] = ReferenceValue(
                    value=historical_value,
                    change_percentage=change_percentage
                )
        
        # Create a lookup map for reference metrics defined directly on the tile
        tile_metrics_by_type = {metric.type.value: metric for metric in tile.reference_metrics}
        
        # Add other reference metrics (like targets)
        for metric_type in tile.supported_reference_metrics:
            metric_type_value = metric_type.value
            # Skip the ones we've already added (previous day/week/month)
            if metric_type_value in reference_values:
                continue
            
            # For target metrics, only use the tile's target_value
            if metric_type == ReferenceMetricType.TARGET:
                # Only use tile's target_value 
                if tile.target_value is not None:
                    target_value = tile.target_value
                    
                    # Calculate target reference value using helper
                    target_ref_value = calculate_reference_value(
                        metric_type=ReferenceMetricType.TARGET,
                        current_value=current_value,
                        reference_value=target_value,
                        has_error=error
                    )
                    if target_ref_value:
                        reference_values[metric_type_value] = target_ref_value
                # Skip dashboard-level TARGET reference metrics
                continue
            
            # First check if the tile has this reference metric (for non-target metrics)
            ref_metric = None
            if metric_type_value in tile_metrics_by_type:
                ref_metric = tile_metrics_by_type[metric_type_value]
            # Otherwise check if the dashboard has it
            elif metric_type_value in dashboard_metrics_by_type:
                ref_metric = dashboard_metrics_by_type[metric_type_value]
            
            # If we found a reference metric, apply it
            if ref_metric:
                # Handle specific reference metric types (not TARGET since we already handled that)
                if metric_type == ReferenceMetricType.MOVING_AVERAGE:
                    # Get window size from params (default to 7 days if not specified)
                    window_size = ref_metric.params.get("window_size", 7)
                    
                    # Calculate the moving average
                    moving_avg_value = None
                    
                    try:
                        # Fetch data for the moving average window
                        end_date = start_date - timedelta(days=1)  # Start from yesterday
                        start_window_date = end_date - timedelta(days=window_size-1)  # Go back window_size days
                        
                        # Get all values for the window period
                        window_values = []
                        
                        # Loop through each day in the window
                        for days_back in range(window_size):
                            window_date = end_date - timedelta(days=days_back)
                            
                            # Get value for this date
                            window_result = await dashboard_service.get_aggregated_value(
                                tile.config,
                                window_date,
                                use_cache=True,  # Always use cache for historical window values
                                refresh_cache=False,
                                skip_quality=True  # Skip quality check for historical window values
                            )
                            
                            window_value, _, window_error = window_result  # Ignore quality for historical values
                            
                            # Only include valid values in the average
                            if window_value is not None and not window_error:
                                window_values.append(window_value)
                        
                        # Calculate the average if we have values
                        if window_values:
                            moving_avg_value = sum(window_values) / len(window_values)
                            
                            # Calculate change percentage
                            change_percentage = None
                            if not error and current_value is not None and moving_avg_value != 0:
                                change_percentage = ((current_value - moving_avg_value) / abs(moving_avg_value)) * 100
                            
                            # Add to reference values
                            reference_values[metric_type_value] = ReferenceValue(
                                value=moving_avg_value,
                                change_percentage=change_percentage
                            )
                    except Exception as e:
                        logger.error(f"Error calculating moving average: {e}")
                        # Don't add the reference value if calculation failed
            
        # Create populated tile data (now using Pydantic model)
        return PopulatedTileData(
            value=current_value,
            quality_score=current_quality,
            error=error,
            reference_values=reference_values,
            metadata={
                "time_resolution": time_resolution.value if hasattr(time_resolution, "value") else str(time_resolution),
                "start_date": start_date.isoformat(),
                "cached": use_cache and not refresh_cache,
                "dimension": secondary_dimension,
                "dimension_value": dimension_value
            },
            last_refresh=datetime.now(UTC)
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
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep),
    user: dict = Depends(get_current_user)
):
    """
    Get populated dashboard data with values for all tiles
    
    Args:
        dashboard_id: ID of the dashboard to populate
        time_resolution: Time resolution to use
        start_date: Date to get data for
        use_cache: Whether to use the cache
        refresh_cache: Whether to force a refresh of the cache
        
    Only returns data for dashboards that belong to one of the user's organizations or are public.
    """
    try:
        # Get the dashboard
        dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        
        # Check if user has access to this dashboard
        # if not dashboard.is_public:
        #     # Check user's organizations
        #     user_org_ids = await user_service.get_user_organization_ids(user)
        #     if dashboard.organization_id not in user_org_ids:
        #         # User does not have access to this dashboard
        #         raise HTTPException(status_code=403, detail="You don't have access to this dashboard")
        
        # Create populated dashboard (copy attributes from the original)
        populated = PopulatedDashboard(
            id=str(dashboard.id),
            name=dashboard.name,
            description=dashboard.description,
            tile_ids=dashboard.tile_ids,
            is_public=dashboard.is_public,
            imageUrl=dashboard.imageUrl,
            time_period=TimePeriod(time_resolution.value),
            start_date=start_date,
            created_by=dashboard.created_by,
            metadata=dashboard.metadata,
            created_at=dashboard.created_at,
            updated_at=dashboard.updated_at,
            organization_id=dashboard.organization_id,
            tags=dashboard.tags if dashboard.tags else None,
            reference_metrics=dashboard.reference_metrics,
            last_refresh=datetime.now(UTC)
        )
        
        # Generate historical dates for all time periods
        day_historical_date = start_date - timedelta(days=1)
        week_historical_date = start_date - timedelta(days=7)
        month_historical_date = None
        if start_date.month == 1:
            month_historical_date = start_date.replace(year=start_date.year-1, month=12, day=1)
        else:
            month_historical_date = start_date.replace(month=start_date.month-1, day=1)
        
        # Process each tile
        tiles = []
        dashboard_error = None
        
        # Create a lookup map for dashboard reference metrics by type
        dashboard_metrics_by_type = {metric.type.value: metric for metric in dashboard.reference_metrics}
        
        for tile_id in dashboard.tile_ids:
            try:
                # Get the tile to access its attributes
                tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                if not tile:
                    logger.warning(f"Tile not found: {tile_id}")
                    continue
                
                # Calculate reference metrics for this tile
                reference_values = {}
                
                # Check which reference types are supported by this tile
                supported_types = [metric.value for metric in tile.supported_reference_metrics]
                
                # Get current value and any needed historical values
                current_result = None
                day_historical_result = None
                week_historical_result = None
                month_historical_result = None
                
                # Always get current value
                single_current_result = await dashboard_service.get_aggregated_value(
                    tile.config,
                    start_date,
                    use_cache,
                    refresh_cache
                )
                current_value, current_quality, error = single_current_result
                
                # Fetch historical day value if supported
                if ReferenceMetricType.PREVIOUS_DAY.value in supported_types:
                    day_result = await dashboard_service.get_aggregated_value(
                        tile.config,
                        day_historical_date,
                        use_cache,
                        refresh_cache,
                        skip_quality=True  # Skip quality check for historical values
                    )
                    day_value, _, day_error = day_result 
                    
                    # Add previous day reference value
                    if day_value is not None:
                        change_percentage = None
                        if not error and current_value is not None and day_value != 0:
                            change_percentage = ((current_value - day_value) / abs(day_value)) * 100
                        
                        reference_values[ReferenceMetricType.PREVIOUS_DAY.value] = ReferenceValue(
                            value=day_value,
                            change_percentage=change_percentage
                        )
                
                # Fetch historical week value if supported
                if ReferenceMetricType.PREVIOUS_WEEK.value in supported_types:
                    week_result = await dashboard_service.get_aggregated_value(
                        tile.config,
                        week_historical_date,
                        use_cache,
                        refresh_cache,
                        skip_quality=True  # Skip quality check for historical values
                    )
                    week_value, _, week_error = week_result
                    
                    # Add previous week reference value
                    if week_value is not None:
                        change_percentage = None
                        if not error and current_value is not None and week_value != 0:
                            change_percentage = ((current_value - week_value) / abs(week_value)) * 100
                        
                        reference_values[ReferenceMetricType.PREVIOUS_WEEK.value] = ReferenceValue(
                            value=week_value,
                            change_percentage=change_percentage
                        )
                
                # Fetch historical month value if supported
                if ReferenceMetricType.PREVIOUS_MONTH.value in supported_types:
                    month_result = await dashboard_service.get_aggregated_value(
                        tile.config,
                        month_historical_date,
                        use_cache,
                        refresh_cache,
                        skip_quality=True  # Skip quality check for historical values
                    )
                    month_value, _, month_error = month_result
                    
                    # Add previous month reference value
                    if month_value is not None:
                        change_percentage = None
                        if not error and current_value is not None and month_value != 0:
                            change_percentage = ((current_value - month_value) / abs(month_value)) * 100
                        
                        reference_values[ReferenceMetricType.PREVIOUS_MONTH.value] = ReferenceValue(
                            value=month_value,
                            change_percentage=change_percentage
                        )
                
                # Create a lookup map for tile reference metrics by type
                tile_metrics_by_type = {metric.type.value: metric for metric in tile.reference_metrics}
                
                # Add other reference metrics (like targets)
                for metric_type in tile.supported_reference_metrics:
                    metric_type_value = metric_type.value
                    # Skip the ones we've already added (previous day/week/month)
                    if metric_type_value in reference_values:
                        continue
                    
                    # For target metrics, only use the tile's target_value
                    if metric_type == ReferenceMetricType.TARGET:
                        # Only use tile's target_value 
                        if tile.target_value is not None:
                            target_value = tile.target_value
                            
                            # Calculate target reference value using helper
                            target_ref_value = calculate_reference_value(
                                metric_type=ReferenceMetricType.TARGET,
                                current_value=current_value,
                                reference_value=target_value,
                                has_error=error
                            )
                            if target_ref_value:
                                reference_values[metric_type_value] = target_ref_value
                        # Skip dashboard-level TARGET reference metrics
                        continue
                    
                    # First check if the tile has this reference metric (for non-target metrics)
                    ref_metric = None
                    if metric_type_value in tile_metrics_by_type:
                        ref_metric = tile_metrics_by_type[metric_type_value]
                    # Otherwise check if the dashboard has it
                    elif metric_type_value in dashboard_metrics_by_type:
                        ref_metric = dashboard_metrics_by_type[metric_type_value]
                    
                    # If we found a reference metric, apply it
                    if ref_metric:
                        # Handle specific reference metric types (not TARGET since we already handled that)
                        if metric_type == ReferenceMetricType.MOVING_AVERAGE:
                            # Get window size from params (default to 7 days if not specified)
                            window_size = ref_metric.params.get("window_size", 7)
                            
                            # Calculate the moving average
                            moving_avg_value = None
                            
                            try:
                                # Fetch data for the moving average window
                                end_date = start_date - timedelta(days=1)  # Start from yesterday
                                start_window_date = end_date - timedelta(days=window_size-1)  # Go back window_size days
                                
                                # Get all values for the window period
                                window_values = []
                                
                                # Loop through each day in the window
                                for days_back in range(window_size):
                                    window_date = end_date - timedelta(days=days_back)
                                    
                                    # Get value for this date
                                    window_result = await dashboard_service.get_aggregated_value(
                                        tile.config,
                                        window_date,
                                        use_cache=True,  # Always use cache for historical window values
                                        refresh_cache=False,
                                        skip_quality=True  # Skip quality check for historical window values
                                    )
                                    
                                    window_value, _, window_error = window_result  # Ignore quality for historical values
                                    
                                    # Only include valid values in the average
                                    if window_value is not None and not window_error:
                                        window_values.append(window_value)
                                
                                # Calculate the average if we have values
                                if window_values:
                                    moving_avg_value = sum(window_values) / len(window_values)
                                    
                                    # Calculate change percentage
                                    change_percentage = None
                                    if not error and current_value is not None and moving_avg_value != 0:
                                        change_percentage = ((current_value - moving_avg_value) / abs(moving_avg_value)) * 100
                                    
                                    # Add to reference values
                                    reference_values[metric_type_value] = ReferenceValue(
                                        value=moving_avg_value,
                                        change_percentage=change_percentage
                                    )
                            except Exception as e:
                                logger.error(f"Error calculating moving average: {e}")
                                # Don't add the reference value if calculation failed
                
                # Create populated tile data
                tile_data = PopulatedTileData(
                    value=current_value,
                    quality_score=current_quality,
                    error=error,
                    reference_values=reference_values,
                    metadata={
                        "time_resolution": time_resolution.value if hasattr(time_resolution, "value") else str(time_resolution),
                        "start_date": start_date.isoformat(),
                        "cached": use_cache and not refresh_cache,
                        "is_derived": tile.is_derived,
                        "dimension_value": tile.dimension_value if tile.is_derived else None
                    },
                    last_refresh=datetime.now(UTC)
                )
                
                # Use product_name directly from the tile model if available,
                # otherwise try to get it from config
                product_name = tile.product_name
                    
                unit = tile.config.get("unit", "")
                
                # Create the populated tile with the name from the tile entity
                # Also populate the supported_reference_metrics and target_value from the tile
                populated_tile = PopulatedDashboardTile(
                    tile_id=tile_id,
                    name=tile.name,
                    product_name=product_name,
                    unit=unit,
                    data=tile_data,
                    supported_reference_metrics=tile.supported_reference_metrics,
                    target_value=tile.target_value,
                    change_direction=tile.change_direction,
                    metadata=tile.metadata
                )
                tiles.append(populated_tile)
                
                # If this tile had an error, set the dashboard error
                if error and not dashboard_error:
                    dashboard_error = f"Some tiles failed to load: {error}"
                
            except (ValueError, InvalidId) as e:
                logger.warning(f"Invalid tile ID format: {tile_id} - {e}")
            except Exception as e:
                error_msg = f"Error processing tile {tile_id}: {e}"
                logger.error(error_msg)
                if not dashboard_error:
                    dashboard_error = error_msg
        
        populated.tiles = tiles
        populated.error = dashboard_error
        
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
        secondary_dimension = tile.config.get("secondary_dimension")
        if not secondary_dimension:
            raise HTTPException(status_code=400, detail="This tile does not have secondary dimensions")
            
        # Get the dimension values using a Trino query
        dimension = secondary_dimension
        catalog = tile.config.get("catalog", "iceberg")
        db_schema = tile.config.get("db_schema", "foundation")
        table_name = f"{catalog}.{db_schema}.{tile.config.get('table_name')}"
        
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
        secondary_dimension = parent_tile.config.get("secondary_dimension")
        if not secondary_dimension:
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
        parent_config_dict = parent_tile.config.copy()
        
        # Update the filters to include the dimension filter
        dimension_name = secondary_dimension
        if "filters" not in parent_config_dict:
            parent_config_dict["filters"] = {}
        parent_config_dict["filters"][dimension_name] = dimension_value
        
        # Create the derived tile with the embedded config
        derived_tile = Tile(
            name=f"{parent_tile.name} - {dimension_value}",
            description=f"Derived from {parent_tile.name} for {dimension_name}={dimension_value}",
            config=parent_config_dict,
            refresh_interval=parent_tile.refresh_interval,
            product_name=parent_tile.product_name,  # Copy product_name from parent
            is_derived=True,
            parent_tile_id=str(parent_tile.id),
            dimension_value=dimension_value,
            created_by=parent_tile.created_by,
            metadata=parent_tile.metadata.copy() if parent_tile.metadata else {},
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
        secondary_dimension = parent_tile.config.get("secondary_dimension")
        if not secondary_dimension:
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
        dimension_name = secondary_dimension
        
        for value in new_values:
            # Create a copy of the parent tile's config
            parent_config_dict = parent_tile.config.copy()
            
            # Update the filters to include the dimension filter 
            if "filters" not in parent_config_dict:
                parent_config_dict["filters"] = {}
            parent_config_dict["filters"][dimension_name] = value
            
            # Create the derived tile with the embedded config
            derived_tile = Tile(
                name=f"{parent_tile.name} - {value}",
                description=f"Derived from {parent_tile.name} for {dimension_name}={value}",
                config=parent_config_dict,
                refresh_interval=parent_tile.refresh_interval,
                product_name=parent_tile.product_name,  # Copy product_name from parent
                is_derived=True,
                parent_tile_id=str(parent_tile.id),
                dimension_value=value,
                created_by=parent_tile.created_by,
                metadata=parent_tile.metadata.copy() if parent_tile.metadata else {},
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

@router.get("/examples/reference-tile", response_model=Tile)
async def get_reference_tile_example():
    """
    Get an example tile with reference metrics
    
    This endpoint returns a sample tile with three reference metrics:
    - Yesterday's value (past observation with 1 day ago)
    - 7-day moving average
    - Target value (90% of target)
    
    You can use this as a template for creating tiles with reference metrics.
    """
    # Create an example tile with reference metrics
    sample_tile = Tile(
        name="Example Tile with References",
        description="This tile demonstrates reference metrics functionality",
        config={
            "table_name": "example_metrics",
            "catalog": "iceberg",
            "db_schema": "foundation",
            "value_column": "value",
            "date_column": "date",
            "aggregation": "sum",
            "time_resolution": "day",
            "unit": "%"
        },
        reference_metrics=[
            ReferenceMetric(
                type=ReferenceMetricType.PAST_OBSERVATION,
                name="Yesterday",
                params={"days_ago": 1}
            ),
            ReferenceMetric(
                type=ReferenceMetricType.MOVING_AVERAGE,
                name="7-day Average",
                params={"window_size": 7}
            )
        ],
        # Set target directly on the tile instead of in reference_metrics
        target_value=90.0,
        tags=["example", "reference"]
    )
    
    return sample_tile

@router.get("/examples/dashboard-with-references", response_model=Dashboard)
async def get_dashboard_with_references_example():
    """
    Get an example dashboard with reference metrics
    
    This endpoint returns a sample dashboard that shows how to configure reference metrics
    that will be applied to all tiles that support them.
    
    You can use this as a template for creating dashboards with reference metrics.
    """
    # First, create some sample tiles that support different reference metrics
    sample_tile1 = Tile(
        name="Example Tile 1",
        description="Supports previous day and moving average",
        config={
            "table_name": "example_metrics1",
            "catalog": "iceberg",
            "db_schema": "foundation",
            "value_column": "value",
            "date_column": "date",
            "aggregation": "sum",
            "time_resolution": "day",
            "unit": "%"
        },
        supported_reference_metrics=[
            ReferenceMetricType.PREVIOUS_DAY,
            ReferenceMetricType.MOVING_AVERAGE
        ],
        tags=["example"]
    )
    
    sample_tile2 = Tile(
        name="Example Tile 2",
        description="Supports previous week and target",
        config={
            "table_name": "example_metrics2",
            "catalog": "iceberg",
            "db_schema": "foundation",
            "value_column": "value", 
            "date_column": "date",
            "aggregation": "avg",
            "time_resolution": "day",
            "unit": "$"
        },
        supported_reference_metrics=[
            ReferenceMetricType.PREVIOUS_WEEK,
            ReferenceMetricType.TARGET
        ],
        # Set target directly on the tile
        target_value=95.0,
        tags=["example"]
    )
    
    # Save the tiles to get their IDs
    tile1 = await engine.save(sample_tile1)
    tile2 = await engine.save(sample_tile2)
    
    # Create a dashboard with global reference metrics
    # Each tile will use only the metrics it supports
    sample_dashboard = Dashboard(
        name="Example Dashboard with References",
        description="This dashboard demonstrates how to configure reference metrics",
        tile_ids=[str(tile1.id), str(tile2.id)],
        reference_metrics=[
            # These reference metrics will be applied to all tiles that support them
            ReferenceMetric(
                type=ReferenceMetricType.PREVIOUS_DAY,
                name="Yesterday",
                params={}
            ),
            ReferenceMetric(
                type=ReferenceMetricType.MOVING_AVERAGE,
                name="7-day Average",
                params={"window_size": 7}
            ),
            ReferenceMetric(
                type=ReferenceMetricType.PREVIOUS_WEEK,
                name="Last Week",
                params={}
            )
            # Target values are set directly on tiles, not in dashboard reference_metrics
        ],
        is_public=True,
        tags=["example", "reference"]
    )
    
    dashboard = await engine.save(sample_dashboard)
    return dashboard

def calculate_reference_value(
    metric_type: ReferenceMetricType,
    current_value: Optional[float],
    reference_value: Optional[float],
    has_error: bool = False
) -> Optional[ReferenceValue]:
    """Helper function to calculate reference values and change percentages consistently"""
    if reference_value is None or (has_error and metric_type != ReferenceMetricType.TARGET):
        return None
    
    # Calculate change percentage between current and reference values
    change_percentage = None
    if not has_error and current_value is not None and reference_value != 0:
        change_percentage = ((current_value - reference_value) / abs(reference_value)) * 100
    
    # Create and return the reference value object
    return ReferenceValue(
        value=reference_value,
        change_percentage=change_percentage
    )

# User account endpoints
@router.get("/user/info", response_model=Dict[str, Any])
async def get_user_info(user: dict = Depends(get_current_user)):
    """
    Get information about the current user including available organizations
    
    Returns user ID and all organizations (accounts) the user belongs to.
    This allows the UI to provide a dropdown for organization selection.
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=400, detail="Invalid user token - missing subject identifier")
        
        # Get all organizations (accounts) for the user with details
        organizations = []
        try:
            user_uuid = UUID(user_id)
            organizations = await postgres_service.get_organizations_for_user(user_uuid)
            logger.info(f"Found {len(organizations)} organizations (accounts) for user {user_id}")
        except Exception as e:
            logger.error(f"Error retrieving organizations for user {user_id}: {e}")
        
        # Return user info with organizations
        return {
            "user_id": user_id,
            "organizations": organizations
        }
    except Exception as e:
        logger.error(f"Error retrieving user info: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")