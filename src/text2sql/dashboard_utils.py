from typing import List, Optional, Dict, Any
from bson import ObjectId
from async_mongo_client import engine, sync_find_one
from models.dashboard_models import Dashboard, Tile
from postgres.product import get_products_for_tables
import asyncpg
import logging
import time
from config import config
import asyncio
import inspect
import sys

logger = logging.getLogger(__name__)

# Cache for dashboard products to avoid repeated database lookups
# Format: {dashboard_id: {"products": products_list, "timestamp": cache_time}}
_dashboard_products_cache = {}
DASHBOARD_CACHE_TTL = 300  # 5 minutes in seconds

async def get_dashboard_tables(dashboard_id: str) -> List[str]:
    """
    Get all table names from tiles in a dashboard
    
    Args:
        dashboard_id: ID of the dashboard
        
    Returns:
        List of table names used by the dashboard tiles
        
    Raises:
        Exception: Any critical errors will be propagated up to the caller
    """
    # Get the dashboard using sync_find_one to avoid event loop issues
    try:
        dashboard = sync_find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if not dashboard:
            logger.warning(f"Dashboard not found: {dashboard_id}")
            return []
        
        logger.info(f"Getting tables for dashboard '{dashboard.name}' (ID: {dashboard_id})")
        
        # Get all tiles in this dashboard
        table_names = []
        processed_tiles = 0
        skipped_tiles = 0
        
        for tile_id in dashboard.tile_ids:
            try:
                # Use sync_find_one for tile lookup as well to avoid event loop issues
                tile = sync_find_one(Tile, Tile.id == ObjectId(tile_id))
                if not tile:
                    logger.warning(f"Tile not found: {tile_id}")
                    skipped_tiles += 1
                    continue
                
                processed_tiles += 1
                
                # Extract table_name from tile config
                if tile.config and "table_name" in tile.config:
                    table_name = tile.config["table_name"]
                    
                    # Handle case where table_name includes catalog and schema
                    if "." in table_name:
                        parts = table_name.split(".")
                        if len(parts) == 3:  # catalog.schema.table pattern
                            table_name = parts[2]
                    
                    if table_name not in table_names:
                        table_names.append(table_name)
                        logger.debug(f"Added table '{table_name}' from tile '{tile.name}'")
                else:
                    logger.warning(f"Tile {tile_id} has no table_name in its config")
                
            except Exception as e:
                # Non-critical error processing a single tile - log and continue
                logger.error(f"Error processing tile {tile_id}: {e}")
                skipped_tiles += 1
                
        logger.info(f"Dashboard '{dashboard.name}': Found {len(table_names)} unique tables from {processed_tiles} tiles (skipped {skipped_tiles} tiles)")
        logger.info(f"Dashboard '{dashboard.name}': Tables: {', '.join(table_names)}")
        return table_names
    
    except Exception as e:
        logger.error(f"Error in get_dashboard_tables: {e}")
        # Return empty list to avoid breaking the application
        return []

async def get_dashboard_products(dashboard_id: str, pg_conn: asyncpg.Connection) -> List[Any]:
    """
    Get products for all tables used in a dashboard
    
    Args:
        dashboard_id: ID of the dashboard
        pg_conn: PostgreSQL connection
        
    Returns:
        List of Product instances for the dashboard tables
        
    Raises:
        Exception: Any errors encountered will be propagated up to the caller
    """
    global _dashboard_products_cache
    
    # Check if we have a recent cache for this dashboard
    current_time = time.time()
    if dashboard_id in _dashboard_products_cache:
        cache_entry = _dashboard_products_cache[dashboard_id]
        # Check if cache is still valid
        if current_time - cache_entry["timestamp"] < DASHBOARD_CACHE_TTL:
            logger.info(f"Using cached products for dashboard {dashboard_id}")
            return cache_entry["products"]
    
    # Get the dashboard info for better logging using the sync wrapper to avoid event loop issues
    dashboard_name = "Unknown"
    try:
        # Use a safer approach with sync_find_one
        dashboard = sync_find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
        if dashboard:
            dashboard_name = dashboard.name
    except Exception as e:
        # Just log this error as it's only for logging purposes, not critical
        logger.warning(f"Unable to get dashboard name for {dashboard_id}: {e}")
    
    # Get table names from dashboard tiles
    table_names = await get_dashboard_tables(dashboard_id)
    
    if not table_names:
        logger.warning(f"No tables found for dashboard '{dashboard_name}' (ID: {dashboard_id})")
        return []
    
    # Get products for these tables
    products = await get_products_for_tables(pg_conn, table_names)
    logger.info(f"Found {len(products)} products for dashboard '{dashboard_name}' (ID: {dashboard_id})")
    
    # Log the actual table names that had matching products
    if products:
        found_tables = [p.table_name for p in products]
        logger.info(f"Found products for tables: {', '.join(found_tables)}")
        
        # Check if any tables didn't have matching products
        missing_tables = [t for t in table_names if t not in found_tables]
        if missing_tables:
            logger.warning(f"No products found for tables: {', '.join(missing_tables)}")
    else:
        logger.warning(f"No products found for any of the dashboard tables: {', '.join(table_names)}")
    
    # Cache the products
    _dashboard_products_cache[dashboard_id] = {
        "products": products, 
        "timestamp": current_time
    }
    
    return products

async def get_products_by_dashboard(dashboard_id: Optional[str] = None) -> List[Any]:
    """
    Get products for a dashboard or all products if no dashboard is specified.
    This is a convenience function that handles database connection creation and cleanup.
    
    Args:
        dashboard_id: Optional ID of the dashboard to get products for
        
    Returns:
        List of Product instances for the dashboard tables or all products
        
    Raises:
        Exception: Any errors encountered during the process will be propagated
    """
    
    if not dashboard_id:
        logger.info("No dashboard_id provided, returning all products")
        # Create a connection to PostgreSQL
        conn = None
        try:
            conn = await asyncpg.connect(config.postgres_dsn)
            # Get all products
            from postgres.product import get_all_products_by_mesh_id
            products = await get_all_products_by_mesh_id(conn)
            logger.info(f"Found {len(products)} total products")
            return products
        finally:
            # Ensure connection is closed even if an error occurs
            if conn:
                await conn.close()
    
    # For a specific dashboard, use the dashboard products cache
    conn = None
    try:
        # Create a connection to PostgreSQL
        conn = await asyncpg.connect(config.postgres_dsn)
        
        # Get products for the dashboard
        products = await get_dashboard_products(dashboard_id, conn)
        
        return products
    finally:
        # Ensure connection is closed even if an error occurs
        if conn:
            await conn.close()

def clear_dashboard_cache(dashboard_id: Optional[str] = None):
    """
    Clear the dashboard products cache
    
    Args:
        dashboard_id: Optional specific dashboard ID to clear, or None to clear all
    """
    global _dashboard_products_cache
    
    if dashboard_id:
        if dashboard_id in _dashboard_products_cache:
            del _dashboard_products_cache[dashboard_id]
            logger.info(f"Cleared cache for dashboard {dashboard_id}")
    else:
        _dashboard_products_cache = {}
        logger.info("Cleared entire dashboard products cache") 