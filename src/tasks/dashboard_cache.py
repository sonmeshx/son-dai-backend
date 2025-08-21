"""Background tasks for dashboard cache management"""

import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import Optional
from services.dashboard_service import DashboardService
from services.cache import metric_cache
from services.trino_runner import TrinoRunner
from async_mongo_client import engine
from odmantic import AIOEngine
from models.dashboard_models import Dashboard, Tile
from bson import ObjectId
from config import config

logger = logging.getLogger(__name__)

# Global TrinoRunner instance for cache tasks
_trino_runner: Optional[TrinoRunner] = None
_dashboard_service: Optional[DashboardService] = None


def get_dashboard_service() -> DashboardService:
    """Get or create the dashboard service with shared Trino runner"""
    global _trino_runner, _dashboard_service
    if _dashboard_service is None:
        logger.info("Creating dashboard service for cache tasks")
        _trino_runner = TrinoRunner(query_timeout=config.trino_query_timeout)
        _dashboard_service = DashboardService(_trino_runner)
    return _dashboard_service


async def refresh_dashboard_cache(dashboard_id: Optional[str] = None):
    """
    Refresh cache for all dashboards or a specific dashboard

    Args:
        dashboard_id: Optional dashboard ID to refresh only that dashboard
    """
    if not config.enable_cache_prepopulation:
        logger.info("Cache pre-population is disabled in config")
        return

    try:
        logger.info(
            f"Starting dashboard cache refresh task for {'specific dashboard' if dashboard_id else 'all dashboards'}"
        )

        # Get shared service instance
        dashboard_service = get_dashboard_service()

        # Clear expired entries first
        await metric_cache.clear_expired()

        # If specific dashboard, refresh just that one
        if dashboard_id:
            try:
                dashboard = await engine.find_one(
                    Dashboard, Dashboard.id == ObjectId(dashboard_id)
                )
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
                result = await dashboard_service.pre_populate_dashboard(
                    dashboard, tiles
                )
                logger.info(
                    f"Refreshed cache for dashboard {dashboard.name}: {result['populated_tiles']}/{result['total_tiles']} tiles populated"
                )
            except Exception as e:
                logger.error(f"Error processing dashboard {dashboard_id}: {e}")

        # Otherwise refresh all dashboards
        else:
            results = await dashboard_service.pre_populate_all_dashboards()
            total_tiles = sum(r["total_tiles"] for r in results)
            populated_tiles = sum(r["populated_tiles"] for r in results)
            logger.info(
                f"Refreshed cache for all dashboards: {populated_tiles}/{total_tiles} tiles populated"
            )

    except Exception as e:
        logger.error(f"Error in dashboard cache refresh task: {e}")


async def start_periodic_cache_refresh():
    """Start a periodic task to refresh the dashboard cache using interval from config"""
    if not config.enable_cache_prepopulation:
        logger.info("Cache pre-population is disabled in config")
        return

    interval_seconds = config.cache_prepopulation_interval
    logger.info(
        f"Starting periodic dashboard cache refresh every {interval_seconds} seconds"
    )

    while True:
        try:
            await refresh_dashboard_cache()
        except Exception as e:
            logger.error(f"Error in periodic cache refresh: {e}")

        # Wait for next refresh
        await asyncio.sleep(interval_seconds)


async def cleanup_cache_tasks():
    """Cleanup resources used by cache tasks"""
    global _trino_runner, _dashboard_service
    if _trino_runner is not None:
        await _trino_runner.close()
        _trino_runner = None
        _dashboard_service = None
        logger.info("Closed Trino connection for cache tasks")


# This function can be called from the main application startup
async def start_cache_tasks():
    """Start all cache-related background tasks"""
    if not config.enable_cache_prepopulation:
        logger.info("Cache pre-population is disabled in config")
        return

    # Start in background
    asyncio.create_task(start_periodic_cache_refresh())
    logger.info("Dashboard cache tasks started")
