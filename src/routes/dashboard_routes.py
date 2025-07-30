from fastapi import APIRouter, HTTPException, Depends, Query
from models.dashboard_models import Dashboard, Tile, PopulatedDashboard, TimeResolution, TileConfig, PopulatedTileData, PopulatedDashboardTile, DashboardWithTiles, TimePeriod, ReferenceMetricType, ReferenceMetric, ReferenceValue, TileChartData, DateVisibility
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
import logging
from auth import get_current_user

logger = logging.getLogger(__name__)

# Service dependencies
_trino_runner: Optional[TrinoRunner] = None
_dashboard_service: Optional[DashboardService] = None
_llm_query_service = None

def get_dashboard_service() -> DashboardService:
    """Get or create the dashboard service with shared Trino runner"""
    global _trino_runner, _dashboard_service
    if _dashboard_service is None:
        logger.info("Creating dashboard service")
        _trino_runner = TrinoRunner(query_timeout=config.trino_query_timeout)
        _dashboard_service = DashboardService(_trino_runner)
    return _dashboard_service

def get_llm_query_service():
    """Get or create the LLM query service"""
    global _llm_query_service, _dashboard_service
    if _llm_query_service is None:
        from services.data_product_service import DataProductService
        from services.llm_query_service import LLMQueryService
        
        dashboard_service = get_dashboard_service()
        data_product_service = DataProductService()
        _llm_query_service = LLMQueryService(dashboard_service, data_product_service)
        
    return _llm_query_service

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
    """
    # Assign user and org ID
    organization = user.get("organization_id")
    if not organization:
        raise HTTPException(400, "User must belong to organization to create dashboard")
    dashboard.organization_id = organization
    dashboard.created_by = user.get("sub")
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
        user_org_ids = await user_service.get_user_organization_ids(user, user.get("access_token"))
        
        if not user_org_ids:
            logger.warning(f"No organizations found for user {user.get('sub')}")
            return []
            
        # If specific organization_id is provided, check if user belongs to it
        if organization_id:
            if organization_id in user_org_ids:
                # Filter by specific organization
                dashboards = await engine.find(Dashboard, Dashboard.organization_id == organization_id)
                logger.info(f"Found {len(dashboards)} dashboards for specified organization {organization_id}")
            else:
                # User does not belong to this organization, return empty list
                logger.warning(f"User {user.get('sub')} attempted to access organization {organization_id} but does not belong to it")
                return []
        else:
            # Filter by all user's organizations
            dashboards = await engine.find(Dashboard, Dashboard.organization_id.in_(user_org_ids))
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
    user_org_ids = await user_service.get_user_organization_ids(user, user.get("access_token"))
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
            user_org_ids = await user_service.get_user_organization_ids(user, user.get("access_token"))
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
        user_org_ids = await user_service.get_user_organization_ids(user, user.get("access_token"))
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

# @router.post("/dashboards/{dashboard_id}/cache/populate", response_model=Dict[str, Any])
# async def populate_dashboard_cache(
#     dashboard_id: str,
#     date: Optional[datetime] = None,
#     dashboard_service: DashboardService = Depends(get_dashboard_service_dep)
# ):
#     """Pre-populate cache for a specific dashboard to improve performance"""
#     try:
#         # Get the dashboard
#         dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
#         if not dashboard:
#             raise HTTPException(status_code=404, detail="Dashboard not found")
        
#         # Get all tiles in this dashboard
#         tiles = []
#         for tile_id in dashboard.tile_ids:
#             try:
#                 tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
#                 if tile:
#                     tiles.append(tile)
#             except (ValueError, InvalidId) as e:
#                 logger.warning(f"Invalid tile ID format: {tile_id} - {e}")
#             except Exception as e:
#                 logger.error(f"Error finding tile {tile_id}: {e}")
        
#         # Use provided date or current date
#         if date is None:
#             date = datetime.now()
        
#         # Pre-populate cache
#         return await dashboard_service.pre_populate_dashboard(dashboard, tiles, date)
#     except (InvalidId, ValueError):
#         raise HTTPException(status_code=400, detail="Invalid dashboard ID format")
#     except Exception as e:
#         logger.error(f"Error populating cache: {str(e)}")
#         raise HTTPException(status_code=500, detail=str(e))

@router.post("/dashboards/cache/clear")
async def clear_all_cache():
    """Clear the entire cache for all dashboards"""
    from services.cache import metric_cache
    
    # Get a count of cache entries before clearing
    dashboard_count = 0
    metric_count = 0
    
    async with metric_cache._lock:
        for key in list(metric_cache._cache.keys()):
            if key.startswith("dashboard:"):
                dashboard_count += 1
            else:
                metric_count += 1
    
    # Clear all caches
    await metric_cache.clear()
    
    logger.info(f"Cleared cache: {dashboard_count} dashboard caches and {metric_count} metric caches")
    return {
        "message": "Cache cleared successfully",
        "dashboards_cleared": dashboard_count,
        "metrics_cleared": metric_count
    }

@router.post("/dashboards/cache/clear-expired")
async def clear_expired_cache():
    """Clear only expired cache entries"""
    from services.cache import metric_cache
    removed = await metric_cache.clear_expired()
    return {"message": f"Cleared {removed} expired cache entries"}

@router.post("/dashboards/{dashboard_id}/cache/clear")
async def clear_dashboard_cache(dashboard_id: str):
    """Clear cache for a specific dashboard only"""
    from services.cache import metric_cache
    
    dashboard_cache_key = f"dashboard:{dashboard_id}"
    
    # Check if the dashboard cache exists
    cache_exists = False
    async with metric_cache._lock:
        if dashboard_cache_key in metric_cache._cache:
            del metric_cache._cache[dashboard_cache_key]
            cache_exists = True
    
    logger.info(f"Cleared cache for dashboard {dashboard_id}")
    return {
        "message": f"Cache for dashboard {dashboard_id} cleared successfully",
        "cache_found": cache_exists
    }

# Tile endpoints
@router.post("/tiles", response_model=Tile)
async def create_tile(tile: Tile):
    """
    Create a new dashboard tile.
    Reference metrics are defined directly in the `reference_metrics` list.
    - TARGET requires `params`: {"value": float}
    - PREDICTION requires `params`: {"prediction_table_name": str, 
      "prediction_date_column": str, "prediction_value_column": str, 
      "days_ahead": Optional[int]}
    - MOVING_AVERAGE requires `params`: {"window_size": int}
    """
    # Validate reference metric types and their specific requirements
    for metric in tile.reference_metrics:
        if not isinstance(metric.type, ReferenceMetricType):
             raise HTTPException(
                status_code=400,
                detail=f"Invalid reference metric type in list: {metric.type}"
            )
        
        # TARGET validation
        if metric.type == ReferenceMetricType.TARGET:
             if "value" not in metric.params or not isinstance(metric.params.get("value"), (int, float)):
                raise HTTPException(
                    status_code=400,
                    detail=f"TARGET reference metric '{metric.name}' must have a numeric 'value' in its 'params' dictionary."
                )
                
        # PREDICTION validation (check params)
        elif metric.type == ReferenceMetricType.PREDICTION:
            required_keys = ["prediction_table_name", "prediction_date_column", "prediction_value_column"]
            missing_keys = [key for key in required_keys if key not in metric.params]
            if missing_keys:
                raise HTTPException(
                    status_code=400,
                    detail=f"PREDICTION reference metric '{metric.name}' is missing required keys in 'params': {', '.join(missing_keys)}"
                )
            # Check types (basic check)
            for key in required_keys:
                 if not isinstance(metric.params.get(key), str):
                     raise HTTPException(
                        status_code=400,
                        detail=f"PREDICTION reference metric '{metric.name}' has non-string value for param '{key}'."
                    )
            if "days_ahead" in metric.params and not isinstance(metric.params.get("days_ahead"), int):
                 raise HTTPException(
                    status_code=400,
                    detail=f"PREDICTION reference metric '{metric.name}' has non-integer 'days_ahead' param: {metric.params.get('days_ahead')}"
                )
            if "metadata_table" in metric.params and not isinstance(metric.params.get("metadata_table"), str):
                raise HTTPException(
                    status_code=400,
                    detail=f"PREDICTION reference metric '{metric.name}' has non-string 'metadata_table' param: {metric.params.get('metadata_table')}"
                )
                
        # MOVING_AVERAGE validation
        elif metric.type == ReferenceMetricType.MOVING_AVERAGE:
            if "window_size" not in metric.params or not isinstance(metric.params.get("window_size"), int):
                raise HTTPException(
                    status_code=400,
                    detail=f"MOVING_AVERAGE reference metric '{metric.name}' must have an integer 'window_size' in its 'params' dictionary."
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
    Update an existing dashboard tile.
    Reference metrics are defined directly in the `reference_metrics` list.
    - TARGET requires `params`: {"value": float}
    - PREDICTION requires `params`: {"prediction_table_name": str, 
      "prediction_date_column": str, "prediction_value_column": str, 
      "days_ahead": Optional[int]}
    - MOVING_AVERAGE requires `params`: {"window_size": int}
    """
    try:
        obj_id = ObjectId(tile_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    
    # Validate reference metric types and their specific requirements in the update
    for metric in tile_update.reference_metrics:
        if not isinstance(metric.type, ReferenceMetricType):
             raise HTTPException(
                status_code=400,
                detail=f"Invalid reference metric type in list: {metric.type}"
            )

        # TARGET validation
        if metric.type == ReferenceMetricType.TARGET:
            if "value" not in metric.params or not isinstance(metric.params.get("value"), (int, float)):
                raise HTTPException(
                    status_code=400,
                    detail=f"TARGET reference metric '{metric.name}' must have a numeric 'value' in its 'params' dictionary."
                )
        
        # PREDICTION validation (check params)
        elif metric.type == ReferenceMetricType.PREDICTION:
            required_keys = ["prediction_table_name", "prediction_date_column", "prediction_value_column"]
            missing_keys = [key for key in required_keys if key not in metric.params]
            if missing_keys:
                raise HTTPException(
                    status_code=400,
                    detail=f"PREDICTION reference metric '{metric.name}' is missing required keys in 'params': {', '.join(missing_keys)}"
                )
            # Check types (basic check)
            for key in required_keys:
                 if not isinstance(metric.params.get(key), str):
                     raise HTTPException(
                        status_code=400,
                        detail=f"PREDICTION reference metric '{metric.name}' has non-string value for param '{key}'."
                    )
            if "days_ahead" in metric.params and not isinstance(metric.params.get("days_ahead"), int):
                 raise HTTPException(
                    status_code=400,
                    detail=f"PREDICTION reference metric '{metric.name}' has non-integer 'days_ahead' param: {metric.params.get('days_ahead')}"
                )
            if "metadata_table" in metric.params and not isinstance(metric.params.get("metadata_table"), str):
                raise HTTPException(
                    status_code=400,
                    detail=f"PREDICTION reference metric '{metric.name}' has non-string 'metadata_table' param: {metric.params.get('metadata_table')}"
                )

        # MOVING_AVERAGE validation
        elif metric.type == ReferenceMetricType.MOVING_AVERAGE:
            if "window_size" not in metric.params or not isinstance(metric.params.get("window_size"), int):
                raise HTTPException(
                    status_code=400,
                    detail=f"MOVING_AVERAGE reference metric '{metric.name}' must have an integer 'window_size' in its 'params' dictionary."
                )

    tile = await engine.find_one(Tile, Tile.id == obj_id)
    if not tile:
        raise HTTPException(status_code=404, detail="Tile not found")
        
    # Update fields using model_dump
    update_data = tile_update.model_dump(exclude_unset=True, exclude={"id"})
    for field, value in update_data.items():
        setattr(tile, field, value)
        
    tile.updated_at = datetime.now(UTC)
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
    use_cache: bool = True,
    refresh_cache: bool = False,
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep)
):
    """
    Get data for a derived tile based on a specific dimension value.
    Determines the latest date automatically.
    
    Args:
        tile_id: ID of the base tile
        dimension_value: Value of the secondary dimension to filter by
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
        
        # Determine the latest common date for this tile (can reuse the service method)
        # We pass the single tile in a list
        final_date = await dashboard_service._get_latest_common_date([tile], tile_id)
        
        # Clone the config and add dimension filter
        modified_config = tile.config.copy()
        if "filters" not in modified_config:
            modified_config["filters"] = {}
        # Only add the filter if it's not already part of the base config
        # (Though derived tile creation usually adds it)
        if modified_config["filters"].get(secondary_dimension) != dimension_value:
             modified_config["filters"][secondary_dimension] = dimension_value
        
        # Get current value for the determined final_date
        current_value, current_quality, error = await dashboard_service.get_aggregated_value(
            modified_config, 
            final_date, 
            use_cache,
            refresh_cache
        )
        
        # Calculate reference metrics based on the tile's definition and final_date
        reference_values_list = [] # Initialize as list
        for ref_metric in tile.reference_metrics:
            ref_value = await dashboard_service._calculate_single_reference_metric(
                tile, ref_metric, modified_config, final_date, current_value
            )
            if ref_value is not None:
                reference_values_list.append(ReferenceValue(
                    name=ref_metric.name, 
                    type=ref_metric.type,
                    value=ref_value,
                ))

        # Create populated tile data
        return PopulatedTileData(
            value=current_value,
            quality_score=current_quality,
            error=error,
            reference_values=reference_values_list, # Pass the list
            effective_date=final_date, # Use the date data was fetched for
            metadata={
                # Include relevant metadata if needed
                # "effective_date": final_date.isoformat(), # No longer needed in metadata
                "cached": use_cache and not refresh_cache,
                "dimension": secondary_dimension,
                "dimension_value": dimension_value
            },
            # last_refresh=datetime.now(UTC) # REMOVED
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
    use_cache: bool = True, 
    refresh_cache: bool = False,
    date_visibility: DateVisibility = DateVisibility.SHOW_ALL,
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep),
    user: dict = Depends(get_current_user)
):
    """
    Populate dashboard data for a specific dashboard.
    Data is fetched based on each tile's individual configuration (time resolution).
    The dashboard shows the latest available data for each tile.
    
    Args:
        dashboard_id: The ID of the dashboard to populate.
        use_cache: Whether to use cached data (default: True).
        refresh_cache: Whether to force refresh the cache (default: False).
        date_visibility: Whether to show future dates (default: show_all).
        dashboard_service: Injected DashboardService dependency.
        user: Authenticated user information.
    """
    logger.info(f"Populating dashboard {dashboard_id} data. Use cache: {use_cache}, Refresh cache: {refresh_cache}, Date visibility: {date_visibility}")
    
    try:
        # Get the dashboard definition
        obj_id = ObjectId(dashboard_id)
        dashboard = await engine.find_one(Dashboard, Dashboard.id == obj_id)
        
        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")
            
        # --- Authorization Check --- 
        if dashboard.organization_id: # Only check if dashboard belongs to an org
            # Get the user's organization IDs
            user_org_ids = await user_service.get_user_organization_ids(user, user.get("access_token"))
            
            # Check if the dashboard's organization is in the user's list
            if dashboard.organization_id not in user_org_ids:
                logger.warning(f"User {user.get('sub')} attempted to access dashboard {dashboard_id} in org {dashboard.organization_id} but does not belong.")
                raise HTTPException(
                    status_code=403, 
                    detail="User does not belong to the dashboard's organization"
                )
        
        # Call the service method to populate data
        populated = await dashboard_service.populate_dashboard(
            dashboard,
            use_cache=use_cache,
            refresh_cache=refresh_cache,
            hide_future=(date_visibility == DateVisibility.HIDE_FUTURE)
        )
        
        return populated

    except (InvalidId, ValueError) as e:
        logger.error(f"Invalid dashboard ID format: {dashboard_id} - {e}")
        raise HTTPException(status_code=400, detail="Invalid dashboard ID format")
    except HTTPException as http_exc:
        raise http_exc
    except Exception as e:
        logger.error(f"Error populating dashboard {dashboard_id}: {e}", exc_info=True)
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
            metadata=parent_tile.metadata.copy() if parent_tile.metadata else None,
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
    Get an example tile with reference metrics defined directly on the tile.
    Demonstrates TARGET, MOVING_AVERAGE, and PREDICTION types.
    """
    sample_tile = Tile(
        name="Example Tile with All References",
        description="Demonstrates TARGET, MOVING_AVG, and PREDICTION metrics",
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
                type=ReferenceMetricType.TARGET,
                name="Target 90%",
                params={"value": 90.0}
            ),
            ReferenceMetric(
                type=ReferenceMetricType.MOVING_AVERAGE,
                name="7-day Average",
                params={"window_size": 7}
            ),
            ReferenceMetric(
                type=ReferenceMetricType.PREDICTION,
                name="Tomorrow's Forecast",
                params={
                    "days_ahead": 1, 
                    "prediction_table_name": "forecast_table", 
                    "prediction_date_column": "forecast_date",
                    "prediction_value_column": "predicted_value"
                 }
            ),
            ReferenceMetric(
                type=ReferenceMetricType.PREDICTION,
                name="Next Week's Forecast",
                params={
                    "days_ahead": 7, 
                    "prediction_table_name": "forecast_table_weekly", 
                    "prediction_date_column": "forecast_week_start_date",
                    "prediction_value_column": "predicted_weekly_value"
                }
            )
        ],
        tags=["example", "reference", "prediction"]
    )
    
    return sample_tile

@router.get("/examples/dashboard-with-references", response_model=Dashboard)
async def get_dashboard_with_references_example():
    """
    Get an example dashboard layout.
    Reference metrics are now defined within each Tile, not on the Dashboard itself.
    This endpoint returns the dashboard structure; tiles need separate creation.
    """
    # Create example tile configurations first (optional, could be predefined)
    tile1_config = {
        "name": "Example Metric A",
        "config": {"table_name": "table_a", "value_column": "col_a", "date_column": "dt"},
        "reference_metrics": [
            ReferenceMetric(type=ReferenceMetricType.PREVIOUS_DAY, name="Day Ago"),
            ReferenceMetric(type=ReferenceMetricType.TARGET, name="Goal", params={"value": 100})
        ]
    }
    tile2_config = {
        "name": "Example Metric B",
        "config": {"table_name": "table_b", "value_column": "col_b", "date_column": "dt"},
        "reference_metrics": [
            ReferenceMetric(type=ReferenceMetricType.PREVIOUS_WEEK, name="Week Ago")
        ]
    }
    
    # Assume these tiles exist or create them (for a real scenario)
    # For this example, we just need their IDs
    # tile1 = await engine.save(Tile(**tile1_config)) # Example creation
    # tile2 = await engine.save(Tile(**tile2_config)) # Example creation
    example_tile_id_1 = "60c72b2f9b1e8a3f4c8e4a3a" # Placeholder ID
    example_tile_id_2 = "60c72b2f9b1e8a3f4c8e4a3b" # Placeholder ID

    sample_dashboard = Dashboard(
        name="Example Dashboard with Tile References",
        description="Demonstrates dashboard structure. Reference metrics configured per tile.",
        tile_ids=[example_tile_id_1, example_tile_id_2],
        # reference_metrics=[], # REMOVED from dashboard
        is_public=True,
        tags=["example"]
    )
    
    return sample_dashboard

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
            organizations = await postgres_service.get_organizations_for_user(user_id)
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
    
@router.get("/tiles/{tile_id}/data", response_model=PopulatedDashboardTile)
async def get_single_tile_populated_data(
    tile_id: str,
    use_cache: bool = True,
    refresh_cache: bool = False,
    date_visibility: DateVisibility = DateVisibility.SHOW_ALL,
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep),
    user: dict = Depends(get_current_user),
):
    """
    Get populated data for a single tile, including its main value and reference metrics.
    Shows the latest available data for the tile.
    
    Args:
        tile_id: ID of the tile to get data for
        use_cache: Whether to use cached data (default: True)
        refresh_cache: Whether to force refresh the cache (default: False)
        date_visibility: Whether to show future dates (default: show_all)
    """
    try:
        # 1. Fetch Tile
        tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")

        # 2. Authorization Check
        if tile.organization_id:
            user_org_ids = await user_service.get_user_organization_ids(user, user.get("access_token"))
            if tile.organization_id not in user_org_ids:
                raise HTTPException(
                    status_code=403,
                    detail="User does not belong to the tile's organization"
                )

        # 3. Call Service Method
        populated_tile_data = await dashboard_service.get_populated_tile_data(
            tile,
            use_cache=use_cache,
            refresh_cache=refresh_cache,
            hide_future=(date_visibility == DateVisibility.HIDE_FUTURE)
        )
        return populated_tile_data

    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    except HTTPException as http_exc:
        raise http_exc
    except Exception as e:
        logger.error(f"Error getting populated data for tile {tile_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error fetching tile data")

@router.get("/tiles/{tile_id}/chart-data", response_model=TileChartData)
async def get_tile_chart_data_endpoint(
    tile_id: str,
    days_historical: Optional[int] = 30,
    days_prediction: Optional[int] = 30,
    date_visibility: DateVisibility = DateVisibility.SHOW_ALL,
    dashboard_service: DashboardService = Depends(get_dashboard_service_dep),
    user: dict = Depends(get_current_user),
):
    """
    Get historical and prediction data for rendering a tile chart.
    Fetches the last 'days_historical' (default 30) days of data based on latest available date.
    Fetches 'days_prediction' (default 30) days of future predictions if date_visibility allows.
    
    Args:
        tile_id: ID of the tile to get chart data for
        days_historical: Number of historical days to fetch (default: 30)
        days_prediction: Number of prediction days to fetch (default: 30)
        date_visibility: Whether to show future dates (default: show_all)
    """
    try:
        # 1. Fetch Tile
        tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")

        # 2. Authorization Check
        if tile.organization_id:
            user_org_ids = await user_service.get_user_organization_ids(user, user.get("access_token"))
            if tile.organization_id not in user_org_ids:
                raise HTTPException(
                    status_code=403,
                    detail="User does not belong to the tile's organization"
                )

        # 3. Call Service Method
        chart_data = await dashboard_service.get_tile_chart_data(
            tile,
            days_historical=days_historical,
            days_prediction=days_prediction,
            hide_future=(date_visibility == DateVisibility.HIDE_FUTURE)
        )
        return chart_data

    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid tile ID format")
    except HTTPException as http_exc:
        raise http_exc
    except Exception as e:
        logger.error(f"Error getting chart data for tile {tile_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error fetching chart data")

@router.get("/search/dashboards")
async def search_dashboards(
    query: str = Query(..., description="Natural language search query"),
    user: dict = Depends(get_current_user)
):
    """
    Search dashboards using natural language query
    """
    try:
        # Get user's organization IDs
        user_org_ids = await user_service.get_user_organization_ids(user)
        
        # Filter at the database level with organization IDs
        llm_service = get_llm_query_service()
        results = await llm_service.search_dashboards(query, organization_ids=user_org_ids)
        
        return results
    except Exception as e:
        logger.error(f"Error searching dashboards: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")

@router.get("/search/tiles")
async def search_tiles(
    query: str = Query(..., description="Natural language search query"),
    user: dict = Depends(get_current_user)
):
    """
    Search tiles using natural language query
    """
    try:
        # Get user's organization IDs
        user_org_ids = await user_service.get_user_organization_ids(user)
        
        # Filter at the database level with organization IDs
        llm_service = get_llm_query_service()
        results = await llm_service.search_tiles(query, organization_ids=user_org_ids)
        
        return results
    except Exception as e:
        logger.error(f"Error searching tiles: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")

@router.get("/search/products")
async def search_data_products(
    query: str = Query(..., description="Natural language search query"),
    user: dict = Depends(get_current_user)
):
    """
    Search data products using natural language query
    """
    try:
        # Get user's organization IDs
        user_org_ids = await user_service.get_user_organization_ids(user)
        
        # Filter at the database level with organization IDs
        llm_service = get_llm_query_service()
        results = await llm_service.search_data_products(query, organization_ids=user_org_ids)
        
        return results
    except Exception as e:
        logger.error(f"Error searching data products: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")
