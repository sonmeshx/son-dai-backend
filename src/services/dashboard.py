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
        # Check if this is a derived tile query
        if config.table_config.secondary_dimension and config.table_config.derived_values:
            return await self.get_derived_values(config, date, use_cache, refresh_cache)
        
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
        # Check if this is a tile with secondary dimensions for derived tiles
        if config.table_config.secondary_dimension and config.table_config.derived_values:
            # Use the multi-dimensional query instead
            results = await self._query_derived_values(config, date)
            # Return the "main" aggregation (no filter on secondary dimension)
            return results.get("__main__", (None, None))
        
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

    async def _query_derived_values(self, config: MetricConfig, date: datetime) -> Dict[str, tuple[Optional[float], Optional[float]]]:
        """
        Query aggregated values for multiple derived tiles in a single operation
        
        Args:
            config: The metric configuration with secondary dimension
            date: The date to get data for
            
        Returns:
            Dictionary of {dimension_value: (value, quality_score)} for each derived value
            including a special "__main__" key for the main aggregation without dimensional filter
        """
        logger.info(f"Querying derived values for {config.table_config.table_name} using dimension {config.table_config.secondary_dimension}")
        
        # Build the SQL query based on time resolution
        date_filter = self._get_date_filter(config.time_resolution, date, config.table_config.date_column)
        
        # Build the aggregation query with GROUP BY
        secondary_dim = config.table_config.secondary_dimension
        query = f"""
        SELECT 
            {secondary_dim},
            CAST({config.table_config.aggregation.value}({config.table_config.value_column}) AS DOUBLE) as value
        FROM {config.table_config.catalog}.{config.table_config.db_schema}.{config.table_config.table_name}
        WHERE {date_filter}
        """
        
        # Add additional filters if any
        if config.table_config.filters:
            filter_conditions = []
            for key, value in config.table_config.filters.items():
                filter_conditions.append(f"{key} = '{value}'")
            query += " AND " + " AND ".join(filter_conditions)
        
        # Add GROUP BY
        query += f"\nGROUP BY {secondary_dim}"
        
        # Also get the main aggregation (without grouping by secondary dimension)
        main_query = f"""
        SELECT 
            CAST({config.table_config.aggregation.value}({config.table_config.value_column}) AS DOUBLE) as value
        FROM {config.table_config.catalog}.{config.table_config.db_schema}.{config.table_config.table_name}
        WHERE {date_filter}
        """
        
        # Add additional filters if any 
        if config.table_config.filters:
            main_query += " AND " + " AND ".join(filter_conditions)
        
        # Quality query remains the same
        quality_table = f"{config.table_config.catalog}.{config.table_config.db_schema}._{config.table_config.table_name}{config.table_config.quality_table_suffix}"
        quality_query = f"""
        SELECT CAST(success_percent AS DOUBLE) as quality_score
        FROM {quality_table}
        WHERE created_at = (
            SELECT MAX(created_at)
            FROM {quality_table}
        )
        """
        
        # Execute queries and process results
        try:
            # First get the quality score (shared by all derived tiles)
            quality_score = None
            success, quality_result = await self.trino_runner.execute_query(quality_query)
            if success and quality_result and len(quality_result) > 0:
                try:
                    quality_score_val = quality_result[0].get('quality_score')
                    if quality_score_val is not None:
                        quality_score = float(quality_score_val)
                except (TypeError, ValueError) as e:
                    logger.error(f"Could not convert quality score to float: {quality_score_val} - {e}")
            
            # Get main value (without dimensional filter)
            main_value = None
            success, main_result = await self.trino_runner.execute_query(main_query)
            if success and main_result and len(main_result) > 0:
                try:
                    main_value_val = main_result[0].get('value')
                    if main_value_val is not None:
                        main_value = float(main_value_val)
                except (TypeError, ValueError) as e:
                    logger.error(f"Could not convert main value to float: {main_value_val} - {e}")
            
            # Initialize results with the main value
            results = {"__main__": (main_value, quality_score)}
            
            # Get dimensional values
            success, dim_results = await self.trino_runner.execute_query(query)
            if not success:
                logger.error(f"Error executing dimensional query: {dim_results}")
                return results
                
            if not dim_results or len(dim_results) == 0:
                logger.debug(f"No data found for {config.table_config.table_name} on {date}")
                return results
            
            # Process each dimension value
            for row in dim_results:
                dim_value = row.get(secondary_dim)
                if dim_value is None:
                    continue
                    
                value = row.get('value')
                if value is None:
                    continue
                    
                try:
                    float_value = float(value)
                    results[str(dim_value)] = (float_value, quality_score)
                except (TypeError, ValueError) as e:
                    logger.error(f"Could not convert value to float for dimension {dim_value}: {value} - {e}")
            
            return results
        except Exception as e:
            logger.error(f"Error executing derived value queries: {e}")
            return {"__main__": (None, None)}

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

    async def get_derived_values(self, config: MetricConfig, date: datetime, use_cache: bool = True, refresh_cache: bool = False) -> tuple[Optional[float], Optional[float]]:
        """
        Get aggregated values for a tile with derived values
        
        For derived tiles, we cache the entire result set with all dimension values
        and return just the main value for the base tile.
        
        Args:
            config: The metric configuration to use
            date: The date to get data for
            use_cache: Whether to use the cache (default: True)
            refresh_cache: Whether to force a refresh of the cache (default: False)
            
        Returns:
            Tuple of (value, quality_score) for the main aggregation (no dimension filter)
        """
        # Define a cache key for the derived values
        cache_key = f"derived_{config.id}_{date.isoformat()}"
        
        # Try to get from cache first (unless refresh is forced)
        if use_cache and not refresh_cache:
            cached_values = await metric_cache.get_raw(cache_key)
            if cached_values is not None:
                logger.debug(f"Using cached derived values for {config.table_config.table_name} on {date}")
                # Return the main value (without dimension filter)
                return cached_values.get("__main__", (None, None))
        
        # If not in cache or refresh forced, query from Trino
        logger.info(f"Querying derived values for {config.table_config.table_name} on {date}")
        derived_values = await self._query_derived_values(config, date)
        
        # Cache the entire result set if needed
        if derived_values and "__main__" in derived_values and derived_values["__main__"][0] is not None and use_cache:
            # Use refresh_interval from config if available, otherwise use 1 hour default
            ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
            await metric_cache.set_raw(cache_key, derived_values, ttl_seconds)
        
        # Return the main value
        return derived_values.get("__main__", (None, None))

    async def get_derived_tile_value(self, config: MetricConfig, date: datetime, dimension_value: str, use_cache: bool = True, refresh_cache: bool = False) -> tuple[Optional[float], Optional[float]]:
        """
        Get value for a specific derived tile based on the dimension value
        
        Args:
            config: The metric configuration to use
            date: The date to get data for
            dimension_value: The specific value of the secondary dimension to filter by
            use_cache: Whether to use the cache (default: True)
            refresh_cache: Whether to force a refresh of the cache (default: False)
            
        Returns:
            Tuple of (value, quality_score) for the specific dimension value
        """
        # Get all derived values (this will use cache if available)
        cache_key = f"derived_{config.id}_{date.isoformat()}"
        derived_values = None
        
        # Try to get from cache first if not forcing refresh
        if use_cache and not refresh_cache:
            derived_values = await metric_cache.get_raw(cache_key)
        
        # If not in cache or refresh forced, query from Trino
        if derived_values is None or refresh_cache:
            derived_values = await self._query_derived_values(config, date)
            
            # Cache the results if we got data
            if derived_values and "__main__" in derived_values and derived_values["__main__"][0] is not None and use_cache:
                # Use refresh_interval from config if available, otherwise use 1 hour default
                ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
                await metric_cache.set_raw(cache_key, derived_values, ttl_seconds)
        
        # Return the value for the specific dimension
        if dimension_value in derived_values:
            return derived_values[dimension_value]
        
        # If specific dimension value not found, return None values
        logger.warning(f"No data found for dimension value '{dimension_value}' in {config.table_config.table_name}")
        return None, None

    async def get_aggregated_values_with_history(self, config: MetricConfig, current_date: datetime, historical_date: Optional[datetime] = None, use_cache: bool = True, refresh_cache: bool = False) -> tuple[tuple[Optional[float], Optional[float]], tuple[Optional[float], Optional[float]]]:
        """
        Get both current and historical aggregated values in a single operation
        
        Args:
            config: The metric configuration to use
            current_date: The current date to get data for
            historical_date: The historical date to get data for (optional)
            use_cache: Whether to use the cache (default: True)
            refresh_cache: Whether to force a refresh of the cache (default: False)
            
        Returns:
            Tuple containing:
            - Tuple of (current_value, current_quality_score)
            - Tuple of (historical_value, historical_quality_score)
        """
        # Check if we can use cached values
        current_result = None
        historical_result = None
        
        # Try to get current value from cache if allowed
        if use_cache and not refresh_cache:
            current_result = await metric_cache.get(config, current_date)
            
            # Try to get historical value from cache if available
            if historical_date:
                historical_result = await metric_cache.get(config, historical_date)
        
        # If both values are in cache, return them
        if current_result is not None and (historical_result is not None or historical_date is None):
            return current_result, historical_result or (None, None)
            
        # Check if this is a derived tile
        if config.table_config.secondary_dimension and config.table_config.derived_values:
            # For derived tiles, we need special handling
            if refresh_cache or current_result is None:
                current_derived_values = await self._query_derived_values(config, current_date)
                current_result = current_derived_values.get("__main__", (None, None))
                
                # Cache the current values if needed
                if use_cache and current_result[0] is not None:
                    ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
                    cache_key = f"derived_{config.id}_{current_date.isoformat()}"
                    await metric_cache.set_raw(cache_key, current_derived_values, ttl_seconds)
            
            if historical_date and (refresh_cache or historical_result is None):
                historical_derived_values = await self._query_derived_values(config, historical_date)
                historical_result = historical_derived_values.get("__main__", (None, None))
                
                # Cache the historical values if needed
                if use_cache and historical_result[0] is not None:
                    ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
                    cache_key = f"derived_{config.id}_{historical_date.isoformat()}"
                    await metric_cache.set_raw(cache_key, historical_derived_values, ttl_seconds)
            
            return current_result, historical_result or (None, None)
            
        # For regular tiles, we can query both values at once
        if (refresh_cache or current_result is None or (historical_date and historical_result is None)):
            # Query both values in a single operation
            results = await self._query_aggregated_values_with_history(config, current_date, historical_date)
            
            # Extract current and historical values from results
            current_value, current_quality = results.get("current", (None, None))
            historical_value, historical_quality = results.get("historical", (None, None))
            
            # Cache the values if needed
            if use_cache and current_value is not None:
                ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
                await metric_cache.set(config, current_date, (current_value, current_quality), ttl_seconds)
                
            if use_cache and historical_date and historical_value is not None:
                ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
                await metric_cache.set(config, historical_date, (historical_value, historical_quality), ttl_seconds)
                
            # Update our results
            if current_result is None:
                current_result = (current_value, current_quality)
            if historical_result is None and historical_date:
                historical_result = (historical_value, historical_quality)
        
        return current_result, historical_result or (None, None)
            
    async def _query_aggregated_values_with_history(self, config: MetricConfig, current_date: datetime, historical_date: Optional[datetime] = None) -> Dict[str, tuple[Optional[float], Optional[float]]]:
        """
        Query current and historical values in a single Trino query
        
        Args:
            config: The metric configuration to use
            current_date: The current date to get data for
            historical_date: The historical date to get data for (optional)
            
        Returns:
            Dictionary containing:
            - 'current': (current_value, current_quality_score)
            - 'historical': (historical_value, historical_quality_score)
        """
        # Build the current date filter
        current_date_filter = self._get_date_filter(config.time_resolution, current_date, config.table_config.date_column)
        
        # Prepare query parts
        base_select = f"CAST({config.table_config.aggregation.value}({config.table_config.value_column}) AS DOUBLE) as value"
        from_clause = f"FROM {config.table_config.catalog}.{config.table_config.db_schema}.{config.table_config.table_name}"
        filter_conditions = []
        
        if config.table_config.filters:
            for key, value in config.table_config.filters.items():
                filter_conditions.append(f"{key} = '{value}'")
        
        filter_clause = " AND ".join(filter_conditions) if filter_conditions else ""
        
        # Build the combined query for current value
        current_query = f"SELECT {base_select}, 'current' as period {from_clause} WHERE {current_date_filter}"
        if filter_clause:
            current_query += f" AND {filter_clause}"
            
        # If historical date is provided, add it to the query
        if historical_date:
            historical_date_filter = self._get_date_filter(config.time_resolution, historical_date, config.table_config.date_column)
            historical_query = f"SELECT {base_select}, 'historical' as period {from_clause} WHERE {historical_date_filter}"
            if filter_clause:
                historical_query += f" AND {filter_clause}"
                
            # Combine current and historical queries with UNION ALL
            query = f"{current_query} UNION ALL {historical_query}"
        else:
            # Just use the current query
            query = current_query
        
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
        
        # Initialize results
        results = {
            "current": (None, None),
            "historical": (None, None)
        }
        
        try:
            # Execute data queries
            success, data_results = await self.trino_runner.execute_query(query)
            
            if not success:
                logger.error(f"Error executing combined query: {data_results}")
                return results
                
            # Process data results
            for row in data_results:
                if "period" not in row or "value" not in row:
                    continue
                    
                period = row["period"]
                value = row["value"]
                
                if value is None:
                    continue
                    
                try:
                    value = float(value)
                    if period == "current":
                        results["current"] = (value, None)  # Set quality score later
                    elif period == "historical":
                        results["historical"] = (value, None)  # Set quality score later
                except (TypeError, ValueError) as e:
                    logger.error(f"Could not convert value to float for {period}: {value} - {e}")
            
            # Get quality score (shared by both current and historical)
            success, quality_result = await self.trino_runner.execute_query(quality_query)
            if success and quality_result and len(quality_result) > 0:
                try:
                    quality_score = quality_result[0].get("quality_score")
                    if quality_score is not None:
                        quality_score = float(quality_score)
                        
                        # Update quality scores in results
                        if results["current"][0] is not None:
                            results["current"] = (results["current"][0], quality_score)
                        if results["historical"][0] is not None:
                            results["historical"] = (results["historical"][0], quality_score)
                except (TypeError, ValueError) as e:
                    logger.error(f"Could not convert quality score to float: {quality_score} - {e}")
            
            return results
            
        except Exception as e:
            logger.error(f"Error executing combined queries: {e}")
            return results 