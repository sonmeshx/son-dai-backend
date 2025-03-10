from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from models.dashboard import MetricConfig, TimeResolution, Tile, Dashboard
from src.services.trino_runner import TrinoRunner
from odmantic import AIOEngine
from services.cache import metric_cache
from async_mongo_client import engine
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)

class DashboardService:
    def __init__(self, trino_runner: TrinoRunner):
        self.trino_runner = trino_runner

    async def get_aggregated_value(self, config: MetricConfig, date: datetime, use_cache: bool = True, refresh_cache: bool = False) -> Optional[float]:
        """
        Get aggregated value for a tile configuration at a specific date
        
        Args:
            config: The metric configuration to use
            date: The date to get data for
            use_cache: Whether to use the cache (default: True)
            refresh_cache: Whether to force a refresh of the cache (default: False)
        
        Returns:
            The aggregated value or None if not available
        """
        # Try to get from cache first (unless refresh is forced)
        if use_cache and not refresh_cache:
            cached_value = await metric_cache.get(config, date)
            if cached_value is not None:
                logger.debug(f"Using cached value for {config.table_config.table_name} on {date}")
                return cached_value
        
        # If not in cache or refresh forced, query from Trino
        logger.debug(f"Querying value for {config.table_config.table_name} on {date}")
        value = await self._query_aggregated_value(config, date)
        
        # Cache the result if needed
        if value is not None and use_cache:
            # Use refresh_interval from config if available, otherwise use 1 hour default
            ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
            await metric_cache.set(config, date, value, ttl_seconds)
            
        return value

    async def _query_aggregated_value(self, config: MetricConfig, date: datetime) -> Optional[float]:
        """Query aggregated value from Trino without using cache"""
        # Build the SQL query based on time resolution
        date_filter = self._get_date_filter(config.time_resolution, date, config.table_config.date_column)
        
        # Build the aggregation query
        query = f"""
        SELECT {config.table_config.aggregation.value}({config.table_config.value_column}) as value
        FROM {config.table_config.table_name}
        WHERE {date_filter}
        """
        
        # Add additional filters if any
        if config.table_config.filters:
            filter_conditions = []
            for key, value in config.table_config.filters.items():
                filter_conditions.append(f"{key} = '{value}'")
            query += " AND " + " AND ".join(filter_conditions)
        
        # Execute query
        try:
            success, result = await self.trino_runner.execute_query(query)
            if not success:
                logger.error(f"Error executing query: {result}")
                return None
                
            if not result or not result[0]:
                return None
                
            return float(result[0]['value'])
        except Exception as e:
            logger.error(f"Error executing query: {e}")
            return None

    def _get_date_filter(self, time_resolution: TimeResolution, date: datetime, date_column: str) -> str:
        """Generate date filter based on time resolution"""
        if time_resolution == TimeResolution.DAY:
            return f"DATE({date_column}) = DATE '{date.date()}'"
        elif time_resolution == TimeResolution.WEEK:
            return f"DATE_TRUNC('week', {date_column}) = DATE_TRUNC('week', DATE '{date.date()}')"
        elif time_resolution == TimeResolution.MONTH:
            return f"DATE_TRUNC('month', {date_column}) = DATE_TRUNC('month', DATE '{date.date()}')"
        else:
            raise ValueError(f"Unsupported time resolution: {time_resolution}")
    
    async def pre_populate_dashboard(self, dashboard: Dashboard, tiles: List[Tile], date: datetime) -> Dict[str, Any]:
        """
        Pre-populate cache for all tiles in a dashboard
        
        Args:
            dashboard: The dashboard to pre-populate
            tiles: List of tiles in the dashboard
            date: The date to pre-populate for
            
        Returns:
            Dictionary with statistics about the pre-population
        """
        logger.info(f"Pre-populating cache for dashboard {dashboard.name} ({dashboard.id})")
        
        stats = {
            "total_tiles": len(tiles),
            "populated_tiles": 0,
            "errors": 0,
            "dashboard_id": str(dashboard.id),
            "dashboard_name": dashboard.name,
            "date": date.isoformat()
        }
        
        for tile in tiles:
            try:
                # Force refresh of the cache for this tile
                value = await self.get_aggregated_value(
                    tile.config, 
                    date, 
                    use_cache=True, 
                    refresh_cache=True
                )
                
                # Also pre-compute historical value if date allows
                if date.day > 1:
                    historical_date = None
                    if tile.config.time_resolution == TimeResolution.DAY:
                        historical_date = date.replace(day=date.day - 1)
                    elif tile.config.time_resolution == TimeResolution.WEEK:
                        historical_date = date.replace(day=date.day - 7)
                    elif tile.config.time_resolution == TimeResolution.MONTH:
                        historical_date = date.replace(month=date.month - 1)
                    
                    if historical_date:
                        await self.get_aggregated_value(
                            tile.config, 
                            historical_date, 
                            use_cache=True, 
                            refresh_cache=True
                        )
                
                # Count as populated if we got a value
                if value is not None:
                    stats["populated_tiles"] += 1
                else:
                    stats["errors"] += 1
                    
            except Exception as e:
                logger.error(f"Error pre-populating tile {tile.name} ({tile.id}): {e}")
                stats["errors"] += 1
        
        logger.info(f"Pre-population complete: {stats['populated_tiles']}/{stats['total_tiles']} tiles populated")
        return stats
    
    async def pre_populate_all_dashboards(self) -> List[Dict[str, Any]]:
        """
        Pre-populate cache for all dashboards
        
        Returns:
            List of statistics dictionaries for each dashboard
        """
        logger.info("Pre-populating cache for all dashboards")
        
        # Get all dashboards
        dashboards = await engine.find(Dashboard)
        
        results = []
        today = datetime.now()
        
        for dashboard in dashboards:
            # Get all tiles for this dashboard
            tiles = []
            for tile_id in dashboard.tile_ids:
                try:
                    tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                    if tile:
                        tiles.append(tile)
                except Exception as e:
                    logger.error(f"Error finding tile {tile_id}: {e}")
            
            # Pre-populate the dashboard
            stats = await self.pre_populate_dashboard(dashboard, tiles, today)
            results.append(stats)
        
        return results 