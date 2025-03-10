"""Background tasks for dashboard cache management"""
import asyncio
import logging
from datetime import datetime
from typing import Optional
from services.dashboard import DashboardService
from services.cache import metric_cache
from src.services.trino_runner import TrinoRunner
from async_mongo_client import engine
from models.dashboard import Dashboard, Tile
from bson import ObjectId

logger = logging.getLogger(__name__)

async def refresh_dashboard_cache(dashboard_id: Optional[str] = None):
    """
    Refresh cache for all dashboards or a specific dashboard
    
    Args:
        dashboard_id: Optional dashboard ID to refresh only that dashboard
    """
    try:
        logger.info(f"Starting dashboard cache refresh task for {'specific dashboard' if dashboard_id else 'all dashboards'}")
        
        # Get services
        trino_runner = TrinoRunner()
        dashboard_service = DashboardService(trino_runner)
        
        try:
            # Clear expired entries first
            await metric_cache.clear_expired()
            
            # If specific dashboard, refresh just that one
            if dashboard_id:
                try:
                    dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
                    if not dashboard:
                        logger.error(f"Dashboard not found with ID: {dashboard_id}")
                        return
                    
                    # Get tiles
                    tiles = []
                    for tile_id in dashboard.tile_ids:
                        try:
                            tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                            if tile:
                                tiles.append(tile)
                        except Exception as e:
                            logger.error(f"Error finding tile {tile_id}: {e}")
                    
                    # Refresh dashboard
                    result = await dashboard_service.pre_populate_dashboard(dashboard, tiles, datetime.now())
                    logger.info(f"Refreshed cache for dashboard {dashboard.name}: {result['populated_tiles']}/{result['total_tiles']} tiles populated")
                except Exception as e:
                    logger.error(f"Error processing dashboard {dashboard_id}: {e}")
            
            # Otherwise refresh all dashboards
            else:
                results = await dashboard_service.pre_populate_all_dashboards()
                total_tiles = sum(r["total_tiles"] for r in results)
                populated_tiles = sum(r["populated_tiles"] for r in results)
                logger.info(f"Refreshed cache for all dashboards: {populated_tiles}/{total_tiles} tiles populated")
        
        finally:
            # Clean up
            await trino_runner.close()
    
    except Exception as e:
        logger.error(f"Error in dashboard cache refresh task: {e}")

async def start_periodic_cache_refresh(interval_seconds: int = 3600):
    """
    Start a periodic task to refresh the dashboard cache
    
    Args:
        interval_seconds: How often to refresh the cache (default: 1 hour)
    """
    logger.info(f"Starting periodic dashboard cache refresh every {interval_seconds} seconds")
    
    while True:
        try:
            await refresh_dashboard_cache()
        except Exception as e:
            logger.error(f"Error in periodic cache refresh: {e}")
        
        # Wait for next refresh
        await asyncio.sleep(interval_seconds)

# This function can be called from the main application startup
async def start_cache_tasks():
    """Start all cache-related background tasks"""
    # Start in background
    # TODO enable this
    # asyncio.create_task(start_periodic_cache_refresh())
    # logger.info("Dashboard cache tasks started") 