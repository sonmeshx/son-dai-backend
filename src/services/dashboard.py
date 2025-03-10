from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from models.dashboard import MetricConfig, TimeResolution, Tile, Dashboard
from services.trino_runner import TrinoRunner
from odmantic import AIOEngine
from services.cache import metric_cache
from async_mongo_client import engine
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)

class DashboardService:
    def __init__(self, trino_runner: TrinoRunner):
        self.trino_runner = trino_runner

    async def get_aggregated_value(self, config: MetricConfig, date: datetime, use_cache: bool = True, refresh_cache: bool = False) -> tuple[Optional[float], Optional[float]]:
        """
        Get aggregated value and quality score for a tile configuration at a specific date
        
        Args:
            config: The metric configuration to use
            date: The date to get data for
            use_cache: Whether to use the cache (default: True)
            refresh_cache: Whether to force a refresh of the cache (default: False)
        
        Returns:
            Tuple of (value, quality_score) where both can be None if not available
        """
        # Try to get from cache first (unless refresh is forced)
        if use_cache and not refresh_cache:
            cached_value = await metric_cache.get(config, date)
            if cached_value is not None:
                logger.debug(f"Using cached value for {config.table_config.table_name} on {date}")
                return cached_value
        
        # If not in cache or refresh forced, query from Trino
        logger.debug(f"Querying value for {config.table_config.table_name} on {date}")
        value, quality_score = await self._query_aggregated_value(config, date)
        
        # Cache the result if needed
        if value is not None and use_cache:
            # Use refresh_interval from config if available, otherwise use 1 hour default
            ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
            await metric_cache.set(config, date, (value, quality_score), ttl_seconds)
            
        return value, quality_score

    async def _query_aggregated_value(self, config: MetricConfig, date: datetime) -> tuple[Optional[float], Optional[float]]:
        """Query aggregated value and quality score from Trino without using cache"""
        # Build the SQL query based on time resolution
        date_filter = self._get_date_filter(config.time_resolution, date, config.table_config.date_column)
        
        # Build the aggregation query
        query = f"""
        SELECT CAST({config.table_config.aggregation.value}({config.table_config.value_column}) AS DOUBLE) as value
        FROM {config.table_config.catalog}.{config.table_config.db_schema}.{config.table_config.table_name}
        WHERE {date_filter}
        """
        
        # Add additional filters if any
        if config.table_config.filters:
            filter_conditions = []
            for key, value in config.table_config.filters.items():
                filter_conditions.append(f"{key} = '{value}'")
            query += " AND " + " AND ".join(filter_conditions)
        
        # Build quality query
        quality_table = f"{config.table_config.catalog}.{config.table_config.db_schema}._{config.table_config.table_name}{config.table_config.quality_table_suffix}"
        quality_query = f"""
        SELECT CAST(success_percent AS DOUBLE) as quality_score
        FROM {quality_table}
        WHERE created_at = (
            SELECT MAX(created_at)
            FROM {quality_table}
        )
        """
        
        # Execute queries
        try:
            # Get value
            success, result = await self.trino_runner.execute_query(query)
            if not success:
                logger.error(f"Error executing value query: {result}")
                return None, None
                
            # Handle empty result set or NULL value
            if not result or len(result) == 0:
                logger.debug(f"No data found for {config.table_config.table_name} on {date}")
                return None, None
                
            value = result[0].get('value')
            if value is None:
                logger.debug(f"NULL value returned for {config.table_config.table_name} on {date}")
                return None, None
                
            try:
                value = float(value)
            except (TypeError, ValueError) as e:
                logger.error(f"Could not convert value to float: {value} - {e}")
                return None, None
            
            # Get quality score
            success, quality_result = await self.trino_runner.execute_query(quality_query)
            if not success:
                logger.error(f"Error executing quality query: {quality_result}")
                return value, None
                
            # Handle empty quality result set or NULL quality score
            if not quality_result or len(quality_result) == 0:
                logger.debug(f"No quality data found for {config.table_config.table_name}")
                return value, None
                
            quality_score = quality_result[0].get('quality_score')
            if quality_score is None:
                logger.debug(f"NULL quality score returned for {config.table_config.table_name}")
                return value, None
                
            try:
                quality_score = float(quality_score)
            except (TypeError, ValueError) as e:
                logger.error(f"Could not convert quality score to float: {quality_score} - {e}")
                return value, None
            
            return value, quality_score
        except Exception as e:
            logger.error(f"Error executing queries: {e}")
            return None, None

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
            "missing_data": 0,  # Counter for tiles with no data (not an error)
            "errors": 0,
            "dashboard_id": str(dashboard.id),
            "dashboard_name": dashboard.name,
            "date": date.isoformat()
        }
        
        for tile in tiles:
            try:
                # Force refresh of the cache for this tile
                value, quality_score = await self.get_aggregated_value(
                    tile.config, 
                    date, 
                    use_cache=True, 
                    refresh_cache=True
                )
                
                # Count as populated if we got a value
                if value is not None:
                    stats["populated_tiles"] += 1
                else:
                    # This is not an error, just missing data
                    stats["missing_data"] += 1
                    logger.info(f"No data available for tile {tile.name} ({tile.id}) on {date}")
                
                # Also pre-compute historical value if date allows
                if date.day > 1:
                    historical_date = None
                    if tile.config.time_resolution == TimeResolution.DAY:
                        historical_date = date - timedelta(days=1)
                    elif tile.config.time_resolution == TimeResolution.WEEK:
                        historical_date = date - timedelta(days=7)
                    elif tile.config.time_resolution == TimeResolution.MONTH:
                        # Use the first day of the previous month
                        if date.month == 1:
                            historical_date = date.replace(year=date.year-1, month=12, day=1)
                        else:
                            historical_date = date.replace(month=date.month-1, day=1)
                    
                    if historical_date:
                        await self.get_aggregated_value(
                            tile.config, 
                            historical_date, 
                            use_cache=True, 
                            refresh_cache=True
                        )
                
            except Exception as e:
                logger.error(f"Error pre-populating tile {tile.name} ({tile.id}): {e}")
                stats["errors"] += 1
        
        logger.info(f"Pre-population complete: {stats['populated_tiles']}/{stats['total_tiles']} tiles populated, {stats['missing_data']} missing data, {stats['errors']} errors")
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