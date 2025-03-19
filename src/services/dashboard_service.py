from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Union, Tuple
from models.dashboard_models import TileConfig, TimeResolution, Tile, Dashboard, PopulatedDashboard, PopulatedTileData, PopulatedDashboardTile, ReferenceMetric, ReferenceMetricType
from services.trino_runner import TrinoRunner
from odmantic import AIOEngine
from services.cache import metric_cache
from async_mongo_client import engine
from bson import ObjectId
import logging
import statistics

logger = logging.getLogger(__name__)

class DashboardService:
    def __init__(self, trino_runner: TrinoRunner):
        self.trino_runner = trino_runner

    async def get_aggregated_value(self, config: Dict[str, Any], date: datetime, use_cache: bool = True, refresh_cache: bool = False) -> tuple[Optional[float], Optional[float], Optional[str]]:
        """
        Get a single aggregated value for a metric
        
        Args:
            config: The metric configuration to use (as a dictionary)
            date: The date to get data for
            use_cache: Whether to use the cache (default: True)
            refresh_cache: Whether to force a refresh of the cache (default: False)
            
        Returns:
            Tuple containing:
            - The aggregated value (float or None if error)
            - The quality score (float or None if not available)
            - An error message (string or None if no error)
        """
        
        logger.debug(f"Getting aggregated value for {config.get('table_name')} on {date}")
        
        # If we can use cached values and not forcing a refresh, check cache
        if use_cache and not refresh_cache:
            # Generate a cache ID for this config
            cache_id = self._get_config_cache_id(config)
            cached_result = await metric_cache.get_raw(f"{cache_id}_{date.isoformat()}")
            if cached_result:
                # Return cached value with no error
                value, quality_score = cached_result
                return value, quality_score, None
        
        # Check if this is a derived tile
        secondary_dimension = config.get("secondary_dimension")
        derived_values = config.get("derived_values", [])
        
        if secondary_dimension and derived_values:
            # For derived tiles, get all values and return the main one
            derived_values = await self._query_derived_values(config, date)
            main_result = derived_values.get("__main__", (None, None, None))
            
            # Cache if needed
            if use_cache and main_result[0] is not None:
                # Generate a cache ID for this config
                cache_id = self._get_config_cache_id(config)
                cache_key = f"{cache_id}_{date.isoformat()}"
                options = config.get("options", {})
                ttl_seconds = options.get("refresh_interval", 3600) if options else 3600
                await metric_cache.set_raw(cache_key, (main_result[0], main_result[1]), ttl_seconds)
                
            return main_result
        
        try:
            # Build the SQL query based on time resolution
            time_resolution = config.get("time_resolution", "day")
            date_column = config.get("date_column", "")
            date_filter = self._get_date_filter(time_resolution, date, date_column)
            
            # Build the aggregation query
            table_name = config.get("table_name", "")
            catalog = config.get("catalog", "iceberg")
            db_schema = config.get("db_schema", "foundation")
            value_column = config.get("value_column", "")
            aggregation = config.get("aggregation", "sum")
            
            query = f"""
            SELECT CAST({aggregation}({value_column}) AS DOUBLE) as value
            FROM {catalog}.{db_schema}.{table_name}
            WHERE {date_filter}
            """
            
            # Add additional filters if any
            filters = config.get("filters", {})
            if filters:
                filter_conditions = []
                for key, value in filters.items():
                    filter_conditions.append(f"{key} = '{value}'")
                query += " AND " + " AND ".join(filter_conditions)
            
            # Build quality query
            quality_table_suffix = config.get("quality_table_suffix", "_validations")
            quality_table = f"{catalog}.{db_schema}._{table_name}{quality_table_suffix}"
            quality_query = f"""
            SELECT CAST(success_percent AS DOUBLE) as quality_score
            FROM {quality_table}
            WHERE created_at = (
                SELECT MAX(created_at)
                FROM {quality_table}
            )
            """
            
            # Execute queries
            success, value_result = await self.trino_runner.execute_query(query)
            if not success:
                error_msg = f"Error executing query: {value_result}"
                logger.error(error_msg)
                return None, None, f"Error querying data for {table_name}"
            
            # Process value result
            value = None
            if value_result and len(value_result) > 0:
                try:
                    value_val = value_result[0].get('value')
                    if value_val is not None:
                        value = float(value_val)
                except (TypeError, ValueError) as e:
                    error_msg = f"Could not convert value to float: {value_val} - {e}"
                    logger.error(error_msg)
                    return None, None, "Invalid data format in query result"
            
            # Get quality score
            quality_score = None
            success, quality_result = await self.trino_runner.execute_query(quality_query)
            
            if not success:
                logger.warning(f"Error getting quality score: {quality_result}")
                # Still return the main value
                
                # Cache the value if requested
                if use_cache and value is not None:
                    # Generate a cache ID for this config
                    cache_id = self._get_config_cache_id(config)
                    options = config.get("options", {})
                    ttl_seconds = options.get("refresh_interval", 3600) if options else 3600
                    await metric_cache.set_raw(f"{cache_id}_{date.isoformat()}", (value, quality_score), ttl_seconds)
                    
                return value, quality_score, None
            
            # Process quality result
            if quality_result and len(quality_result) > 0:
                try:
                    quality_val = quality_result[0].get('quality_score')
                    if quality_val is not None:
                        quality_score = float(quality_val)
                except (TypeError, ValueError) as e:
                    logger.warning(f"Could not convert quality score to float: {quality_val} - {e}")
                    # Just log warning, don't affect main return value
            
            # Cache the value if requested
            if use_cache and value is not None:
                # Generate a cache ID for this config
                cache_id = self._get_config_cache_id(config)
                options = config.get("options", {})
                ttl_seconds = options.get("refresh_interval", 3600) if options else 3600
                await metric_cache.set_raw(f"{cache_id}_{date.isoformat()}", (value, quality_score), ttl_seconds)
            
            return value, quality_score, None
            
        except Exception as e:
            error_msg = f"Error executing aggregated value query: {e}"
            logger.error(error_msg)
            return None, None, "Database error occurred while retrieving metrics"

    async def _query_derived_values(self, config: Dict[str, Any], date: datetime) -> Dict[str, tuple[Optional[float], Optional[float], Optional[str]]]:
        """
        Query values for a derived tile (with multiple dimensions)
        
        Args:
            config: The tile configuration to use (as a dictionary)
            date: The date to query for
            
        Returns:
            Dictionary with dimension values as keys and (value, quality_score, error) tuples as values
        """
        # Get configuration values with defaults
        time_resolution = config.get("time_resolution", "day")
        date_column = config.get("date_column", "")
        value_column = config.get("value_column", "")
        aggregation = config.get("aggregation", "sum")
        catalog = config.get("catalog", "iceberg")
        db_schema = config.get("db_schema", "foundation")
        table_name = config.get("table_name", "")
        quality_table_suffix = config.get("quality_table_suffix", "_validations")
        filters = config.get("filters", {}).copy()
        secondary_dimension = config.get("secondary_dimension", "")
        derived_values = config.get("derived_values", [])
        
        if not secondary_dimension or not derived_values:
            return {"__main__": (None, None, "Tile configuration missing derived dimensions")}
        
        # Build the date filter
        date_filter = self._get_date_filter(time_resolution, date, date_column)
        
        # Prepare the base query parts
        from_clause = f"FROM {catalog}.{db_schema}.{table_name}"
        
        # Create filter conditions
        filter_conditions = [date_filter]  # Start with date filter
        
        for key, value in filters.items():
            # Skip the secondary dimension, we'll handle it differently
            if key != secondary_dimension:
                filter_conditions.append(f"{key} = '{value}'")
        
        filter_clause = " AND ".join(filter_conditions)
        
        # Build a query that gets the aggregation for each value of the dimension
        query = f"""
        SELECT 
            {secondary_dimension},
            CAST({aggregation}({value_column}) AS DOUBLE) as value
        {from_clause}
        WHERE {filter_clause}
        GROUP BY {secondary_dimension}
        """
        
        # Initialize results with all derived values
        results = {"__main__": (None, None, None)}  # For the overall total
        for value in derived_values:
            results[value] = (None, None, None)
        
        try:
            # Execute the query
            success, query_results = await self.trino_runner.execute_query(query)
            
            if not success:
                error_msg = f"Error executing derived query: {query_results}"
                logger.error(error_msg)
                # Set error for all values
                for value in results:
                    results[value] = (None, None, f"Error querying derived data for {table_name}")
                return results
            
            # Process results
            # First get a total (for __main__)
            total_value = 0.0
            count = 0
            
            for row in query_results:
                if secondary_dimension not in row or "value" not in row:
                    continue
                    
                dim_value = str(row[secondary_dimension])
                value = row["value"]
                
                if value is None:
                    continue
                    
                try:
                    value = float(value)
                    # Add to total
                    total_value += value
                    count += 1
                    
                    # Store individual value if it's in our derived values
                    if dim_value in results:
                        results[dim_value] = (value, None, None)  # Set quality score later
                except (TypeError, ValueError) as e:
                    error_msg = f"Could not convert value to float for {dim_value}: {value} - {e}"
                    logger.error(error_msg)
                    if dim_value in results:
                        results[dim_value] = (None, None, "Invalid data format in query result")
            
            # Set the main total if we have any values
            if count > 0:
                results["__main__"] = (total_value, None, None)  # Set quality score later
            
            # Get quality score (shared by all)
            quality_table = f"{catalog}.{db_schema}._{table_name}{quality_table_suffix}"
            quality_query = f"""
            SELECT CAST(success_percent AS DOUBLE) as quality_score
            FROM {quality_table}
            WHERE created_at = (
                SELECT MAX(created_at)
                FROM {quality_table}
            )
            """
            
            success, quality_result = await self.trino_runner.execute_query(quality_query)
            
            if success and quality_result and len(quality_result) > 0:
                try:
                    quality_score = quality_result[0].get("quality_score")
                    if quality_score is not None:
                        quality_score = float(quality_score)
                        
                        # Update quality scores for values we have
                        for key, (value, _, error) in results.items():
                            if value is not None:
                                results[key] = (value, quality_score, error)
                except (TypeError, ValueError) as e:
                    error_msg = f"Could not convert quality score to float: {quality_score} - {e}"
                    logger.error(error_msg)
                    
                    # Note the quality score error, but keep the values
                    for key, (value, _, error) in results.items():
                        if value is not None and not error:
                            results[key] = (value, None, "Invalid quality score format")
            
            return results
            
        except Exception as e:
            error_msg = f"Error executing derived queries: {e}"
            logger.error(error_msg)
            # Set error for all values
            for value in results:
                results[value] = (None, None, "Database error occurred while retrieving metrics")
            return results

    def _get_date_filter(self, time_resolution: Union[str, TimeResolution], date: datetime, date_column: str) -> str:
        """Generate date filter based on time resolution"""
        # Handle string or enum input for time_resolution
        resolution_value = time_resolution
        if isinstance(time_resolution, TimeResolution):
            resolution_value = time_resolution.value
        
        if resolution_value == "day":
            return f"DATE({date_column}) = DATE '{date.date()}'"
        elif resolution_value == "week":
            return f"DATE_TRUNC('week', {date_column}) = DATE_TRUNC('week', DATE '{date.date()}')"
        elif resolution_value == "month":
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
                value, quality_score, error = await self.get_aggregated_value(
                    tile.config, 
                    date, 
                    use_cache=True, 
                    refresh_cache=True
                )
                
                # Check if there was an error from Trino
                if error is not None:
                    # Count as an error
                    stats["errors"] += 1
                    logger.error(f"Error in tile {tile.name} ({tile.id}): {error}")
                # Count as populated if we got a value without error
                elif value is not None:
                    stats["populated_tiles"] += 1
                else:
                    # This is not an error, just missing data
                    stats["missing_data"] += 1
                    logger.info(f"No data available for tile {tile.name} ({tile.id}) on {date}")
                
                # Also pre-compute historical value if date allows
                if date.day > 1:
                    historical_date = None
                    # Get time_resolution from config as dictionary value
                    time_resolution = tile.config.get("time_resolution", "day")
                    
                    if time_resolution == "day" or time_resolution == TimeResolution.DAY:
                        historical_date = date - timedelta(days=1)
                    elif time_resolution == "week" or time_resolution == TimeResolution.WEEK:
                        historical_date = date - timedelta(days=7)
                    elif time_resolution == "month" or time_resolution == TimeResolution.MONTH:
                        # Use the first day of the previous month
                        if date.month == 1:
                            historical_date = date.replace(year=date.year-1, month=12, day=1)
                        else:
                            historical_date = date.replace(month=date.month-1, day=1)
                    
                    if historical_date:
                        hist_value, hist_quality, hist_error = await self.get_aggregated_value(
                            tile.config, 
                            historical_date, 
                            use_cache=True, 
                            refresh_cache=True
                        )
                        
                        # Log any errors from historical data retrieval, but don't count in stats
                        if hist_error is not None:
                            logger.warning(f"Error retrieving historical data for tile {tile.name} ({tile.id}): {hist_error}")
                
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

    async def get_derived_values(self, config: TileConfig, date: datetime, use_cache: bool = True, refresh_cache: bool = False) -> tuple[Optional[float], Optional[float], Optional[str]]:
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
            Tuple of (value, quality_score, error) for the main aggregation (no dimension filter)
        """
        # Define a cache key for the derived values
        cache_key = f"derived_{config.id}_{date.isoformat()}"
        
        # Try to get from cache first (unless refresh is forced)
        if use_cache and not refresh_cache:
            cached_values = await metric_cache.get_raw(cache_key)
            if cached_values is not None:
                logger.debug(f"Using cached derived values for {config.table_name} on {date}")
                # Return the main value (without dimension filter)
                return cached_values.get("__main__", (None, None, None))
        
        # If not in cache or refresh forced, query from Trino
        logger.info(f"Querying derived values for {config.table_name} on {date}")
        derived_values = await self._query_derived_values(config, date)
        
        # Cache the entire result set if needed (only if no error)
        main_value, main_quality, main_error = derived_values.get("__main__", (None, None, None))
        if use_cache and main_value is not None and main_error is None:
            # Use refresh_interval from config if available, otherwise use 1 hour default
            ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
            await metric_cache.set_raw(cache_key, derived_values, ttl_seconds)
        
        # Return the main value
        return derived_values.get("__main__", (None, None, None))

    async def get_derived_tile_value(self, config: TileConfig, date: datetime, dimension_value: str, use_cache: bool = True, refresh_cache: bool = False) -> tuple[Optional[float], Optional[float], Optional[str]]:
        """
        Get value for a specific derived tile based on the dimension value
        
        Args:
            config: The metric configuration to use
            date: The date to get data for
            dimension_value: The specific value of the secondary dimension to filter by
            use_cache: Whether to use the cache (default: True)
            refresh_cache: Whether to force a refresh of the cache (default: False)
            
        Returns:
            Tuple of (value, quality_score, error) for the specific dimension value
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
            
            # Cache the results if we got data without errors
            main_value, main_quality, main_error = derived_values.get("__main__", (None, None, None))
            if use_cache and main_value is not None and main_error is None:
                # Use refresh_interval from config if available, otherwise use 1 hour default
                ttl_seconds = config.options.get("refresh_interval", 3600) if config.options else 3600
                await metric_cache.set_raw(cache_key, derived_values, ttl_seconds)
        
        # Return the value for the specific dimension
        if dimension_value in derived_values:
            return derived_values[dimension_value]
        
        # If specific dimension value not found, return None values with error
        error_msg = f"No data found for dimension value '{dimension_value}' in {config.table_name}"
        logger.warning(error_msg)
        return None, None, error_msg

    async def get_aggregated_values_with_history(self, config: Dict[str, Any], current_date: datetime, historical_date: Optional[datetime] = None, use_cache: bool = True, refresh_cache: bool = False) -> tuple[tuple[Optional[float], Optional[float], Optional[str]], tuple[Optional[float], Optional[float], Optional[str]]]:
        """
        Get both current and historical aggregated values in a single operation
        
        Args:
            config: The metric configuration to use (as a dictionary)
            current_date: The current date to get data for
            historical_date: The historical date to get data for (optional)
            use_cache: Whether to use the cache (default: True)
            refresh_cache: Whether to force a refresh of the cache (default: False)
            
        Returns:
            Tuple containing:
            - Tuple of (current_value, current_quality_score, current_error)
            - Tuple of (historical_value, historical_quality_score, historical_error)
        """
        # Check if we can use cached values
        current_result = None
        historical_result = None
        
        # Create a cache-friendly ID for this config
        cache_id = self._get_config_cache_id(config)
        
        # Try to get current value from cache if allowed
        if use_cache and not refresh_cache:
            current_result = await metric_cache.get_raw(f"{cache_id}_{current_date.isoformat()}")
            if current_result is not None:
                current_result = current_result + (None,)  # Add None error to cached result
            
            # Try to get historical value from cache if available
            if historical_date:
                historical_result = await metric_cache.get_raw(f"{cache_id}_{historical_date.isoformat()}")
                if historical_result is not None:
                    historical_result = historical_result + (None,)  # Add None error to cached result
        
        # If both values are in cache, return them
        if current_result is not None and (historical_result is not None or historical_date is None):
            return current_result, historical_result or (None, None, None)
            
        # Check if this is a derived tile
        secondary_dimension = config.get("secondary_dimension")
        derived_values = config.get("derived_values", [])
        
        if secondary_dimension and derived_values:
            # For derived tiles, we need special handling
            if refresh_cache or current_result is None:
                current_derived_values = await self._query_derived_values(config, current_date)
                current_value, current_quality, current_error = current_derived_values.get("__main__", (None, None, None))
                current_result = (current_value, current_quality, current_error)
                
                # Cache the current values if needed
                if use_cache and current_value is not None:
                    options = config.get("options", {})
                    ttl_seconds = options.get("refresh_interval", 3600) if options else 3600
                    cache_key = f"derived_{cache_id}_{current_date.isoformat()}"
                    await metric_cache.set_raw(cache_key, current_derived_values, ttl_seconds)
            
            if historical_date and (refresh_cache or historical_result is None):
                historical_derived_values = await self._query_derived_values(config, historical_date)
                historical_value, historical_quality, historical_error = historical_derived_values.get("__main__", (None, None, None))
                historical_result = (historical_value, historical_quality, historical_error)
                
                # Cache the historical values if needed
                if use_cache and historical_value is not None:
                    options = config.get("options", {})
                    ttl_seconds = options.get("refresh_interval", 3600) if options else 3600
                    cache_key = f"derived_{cache_id}_{historical_date.isoformat()}"
                    await metric_cache.set_raw(cache_key, historical_derived_values, ttl_seconds)
            
            return current_result, historical_result
            
        # For regular tiles, we can query both values at once
        if (refresh_cache or current_result is None or (historical_date and historical_result is None)):
            # Query both values in a single operation
            results = await self._query_aggregated_values_with_history(config, current_date, historical_date)
            
            # Extract current and historical values from results
            current_value, current_quality, current_error = results.get("current", (None, None, None))
            historical_value, historical_quality, historical_error = results.get("historical", (None, None, None))
            
            # Cache the values if needed (only if no errors)
            if use_cache and current_value is not None and current_error is None:
                options = config.get("options", {})
                ttl_seconds = options.get("refresh_interval", 3600) if options else 3600
                await metric_cache.set_raw(f"{cache_id}_{current_date.isoformat()}", (current_value, current_quality), ttl_seconds)
                
            if use_cache and historical_date and historical_value is not None and historical_error is None:
                options = config.get("options", {})
                ttl_seconds = options.get("refresh_interval", 3600) if options else 3600
                await metric_cache.set_raw(f"{cache_id}_{historical_date.isoformat()}", (historical_value, historical_quality), ttl_seconds)
                
            # Update our results
            if current_result is None:
                current_result = (current_value, current_quality, current_error)
            if historical_result is None and historical_date:
                historical_result = (historical_value, historical_quality, historical_error)
        
        return current_result, historical_result
        
    def _get_config_cache_id(self, config: Dict[str, Any]) -> str:
        """Generate a cache ID for a config dict"""
        # Include the most important identifying properties
        table = config.get("table_name", "")
        catalog = config.get("catalog", "")
        schema = config.get("db_schema", "")
        date_col = config.get("date_column", "")
        value_col = config.get("value_column", "")
        agg = config.get("aggregation", "")
        
        # Include filters in the ID if present
        filters_str = ""
        filters = config.get("filters", {})
        if filters:
            # Sort by key to ensure consistent IDs
            for k in sorted(filters.keys()):
                filters_str += f"_{k}_{filters[k]}"
        
        return f"{catalog}_{schema}_{table}_{date_col}_{value_col}_{agg}{filters_str}"

    async def _query_aggregated_values_with_history(self, config: Dict[str, Any], current_date: datetime, historical_date: Optional[datetime] = None) -> Dict[str, tuple[Optional[float], Optional[float], Optional[str]]]:
        """
        Query current and historical values in a single Trino query
        
        Args:
            config: The metric configuration to use (as a dictionary)
            current_date: The current date to get data for
            historical_date: The historical date to get data for (optional)
            
        Returns:
            Dictionary containing:
            - 'current': (current_value, current_quality_score, current_error)
            - 'historical': (historical_value, historical_quality_score, historical_error)
        """
        # Get configuration values with defaults
        time_resolution = config.get("time_resolution", "day")
        date_column = config.get("date_column", "")
        value_column = config.get("value_column", "")
        aggregation = config.get("aggregation", "sum")
        catalog = config.get("catalog", "iceberg")
        db_schema = config.get("db_schema", "foundation")
        table_name = config.get("table_name", "")
        quality_table_suffix = config.get("quality_table_suffix", "_validations")
        filters = config.get("filters", {})
        
        # Build the current date filter
        current_date_filter = self._get_date_filter(time_resolution, current_date, date_column)
        
        # Prepare query parts
        base_select = f"CAST({aggregation}({value_column}) AS DOUBLE) as value"
        from_clause = f"FROM {catalog}.{db_schema}.{table_name}"
        filter_conditions = []
        
        if filters:
            for key, value in filters.items():
                filter_conditions.append(f"{key} = '{value}'")
        
        filter_clause = " AND ".join(filter_conditions) if filter_conditions else ""
        
        # Build the combined query for current value
        current_query = f"SELECT {base_select}, 'current' as period {from_clause} WHERE {current_date_filter}"
        if filter_clause:
            current_query += f" AND {filter_clause}"
            
        # If historical date is provided, add it to the query
        if historical_date:
            historical_date_filter = self._get_date_filter(time_resolution, historical_date, date_column)
            historical_query = f"SELECT {base_select}, 'historical' as period {from_clause} WHERE {historical_date_filter}"
            if filter_clause:
                historical_query += f" AND {filter_clause}"
                
            # Combine current and historical queries with UNION ALL
            query = f"{current_query} UNION ALL {historical_query}"
        else:
            # Just use the current query
            query = current_query
        
        # Build quality query
        quality_table = f"{catalog}.{db_schema}._{table_name}{quality_table_suffix}"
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
            "current": (None, None, None),
            "historical": (None, None, None)
        }
        
        try:
            # Execute data queries
            success, data_results = await self.trino_runner.execute_query(query)
            
            if not success:
                error_msg = f"Error executing combined query: {data_results}"
                logger.error(error_msg)
                # Set error for both current and historical
                simplified_error = f"Error querying data for {table_name}"
                results["current"] = (None, None, simplified_error)
                results["historical"] = (None, None, simplified_error)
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
                        results["current"] = (value, None, None)  # Set quality score later
                    elif period == "historical":
                        results["historical"] = (value, None, None)  # Set quality score later
                except (TypeError, ValueError) as e:
                    error_msg = f"Could not convert value to float for {period}: {value} - {e}"
                    logger.error(error_msg)
                    if period == "current":
                        results["current"] = (None, None, "Invalid data format in query result")
                    elif period == "historical":
                        results["historical"] = (None, None, "Invalid data format in query result")
            
            # Get quality score (shared by both current and historical)
            success, quality_result = await self.trino_runner.execute_query(quality_query)
            
            if not success:
                error_msg = f"Error executing quality query: {quality_result}"
                logger.error(error_msg)
                
                # Only set errors for quality query if we have values
                if results["current"][0] is not None:
                    # Keep value but add the error
                    results["current"] = (results["current"][0], None, "Error retrieving data quality information")
                
                if results["historical"][0] is not None:
                    # Keep value but add the error
                    results["historical"] = (results["historical"][0], None, "Error retrieving data quality information")
                
                return results
                
            # Process quality results
            if success and quality_result and len(quality_result) > 0:
                try:
                    quality_score = quality_result[0].get("quality_score")
                    if quality_score is not None:
                        quality_score = float(quality_score)
                        
                        # Update quality scores in results
                        if results["current"][0] is not None:
                            results["current"] = (results["current"][0], quality_score, results["current"][2])
                        if results["historical"][0] is not None:
                            results["historical"] = (results["historical"][0], quality_score, results["historical"][2])
                except (TypeError, ValueError) as e:
                    error_msg = f"Could not convert quality score to float: {quality_score} - {e}"
                    logger.error(error_msg)
                    
                    # Note the quality score error, but keep the values
                    if results["current"][0] is not None:
                        results["current"] = (results["current"][0], None, "Invalid quality score format")
                    if results["historical"][0] is not None:
                        results["historical"] = (results["historical"][0], None, "Invalid quality score format")
            
            return results
            
        except Exception as e:
            error_msg = f"Error executing combined queries: {e}"
            logger.error(error_msg)
            # Set error for both current and historical
            return {
                "current": (None, None, "Database error occurred while retrieving metrics"),
                "historical": (None, None, "Database error occurred while retrieving metrics")
            } 

    async def calculate_reference_metrics(self, tile: Tile, config: Dict[str, Any], current_date: datetime, current_value: Optional[float]) -> Dict[str, Optional[float]]:
        """
        Calculate reference metric values for a tile
        
        Args:
            tile: The tile to calculate reference metrics for
            config: The tile configuration (as a dictionary)
            current_date: The current date
            current_value: The current value of the metric
            
        Returns:
            Dictionary mapping reference metric names to their values
        """
        if not tile.reference_metrics:
            return {}
            
        reference_values = {}
        
        for ref_metric in tile.reference_metrics:
            try:
                if ref_metric.type == ReferenceMetricType.TARGET:
                    # Target value is static and provided directly
                    reference_values[ref_metric.name] = ref_metric.value
                    
                elif ref_metric.type == ReferenceMetricType.PAST_OBSERVATION:
                    # Past observation needs historical data
                    days_ago = ref_metric.params.get("days_ago", 1)
                    historical_date = current_date - timedelta(days=days_ago)
                    
                    # Get the historical value
                    hist_value, _, hist_error = await self.get_aggregated_value(
                        config,
                        historical_date,
                        use_cache=True
                    )
                    
                    if hist_error is None and hist_value is not None:
                        reference_values[ref_metric.name] = hist_value
                    
                elif ref_metric.type == ReferenceMetricType.MOVING_AVERAGE:
                    # Moving average needs data for multiple days
                    window_size = ref_metric.params.get("window_size", 7)
                    values = []
                    
                    # Collect values for the window
                    for i in range(1, window_size + 1):
                        hist_date = current_date - timedelta(days=i)
                        hist_value, _, hist_error = await self.get_aggregated_value(
                            config,
                            hist_date,
                            use_cache=True
                        )
                        
                        if hist_error is None and hist_value is not None:
                            values.append(hist_value)
                    
                    # Calculate moving average if we have enough data
                    if values:
                        reference_values[ref_metric.name] = statistics.mean(values)
            
            except Exception as e:
                logger.error(f"Error calculating reference metric {ref_metric.name}: {e}")
        
        return reference_values

    async def populate_dashboard(self, dashboard: Dashboard, date: datetime) -> PopulatedDashboard:
        """Populate dashboard with data for all tiles"""
        populated_tiles = []
        errors = []
        
        # Get all tiles for this dashboard
        tiles = []
        for tile_id in dashboard.tile_ids:
            try:
                tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                if tile:
                    tiles.append(tile)
            except Exception as e:
                logger.error(f"Error finding tile {tile_id}: {e}")
                errors.append(f"Error finding tile {tile_id}: {str(e)}")

        for tile in tiles:
            try:
                tile_id_str = str(tile.id)
                
                # Get aggregated value and history
                value, quality_score, error = await self.get_aggregated_value(
                    tile.config, date
                )
                
                # Get historical value for comparison if available
                historical_date = self._get_historical_date(date, tile.config.get("time_resolution", "day"))
                hist_value = None
                if historical_date:
                    hist_value, _, _ = await self.get_aggregated_value(
                        tile.config, historical_date
                    )
                
                # Calculate reference metrics based on dashboard configuration for this tile
                reference_values = {}
                
                # For each reference metric defined at the dashboard level
                for ref_metric in dashboard.reference_metrics:
                    # Only apply if the tile supports this reference metric type
                    if ref_metric.type in tile.supported_reference_metrics:
                        # Calculate the reference metric value
                        ref_value = await self._calculate_single_reference_metric(
                            ref_metric, tile.config, date, value
                        )
                        if ref_value is not None:
                            reference_values[ref_metric.name] = ref_value
                    # Don't log warnings - it's normal for a dashboard to define reference metrics that only some tiles support

                # Create populated tile data
                populated_data = PopulatedTileData(
                    value=value,
                    history=hist_value,
                    quality_score=quality_score,
                    reference_values=reference_values,
                    error=error
                )

                # Get product name and unit from config dictionary
                product_name = tile.config.get("product_name")
                unit = tile.config.get("unit", "")

                # Create populated tile with additional metadata
                populated_tile = PopulatedDashboardTile(
                    tile_id=tile_id_str,
                    name=tile.name,
                    description=tile.description,
                    product_name=product_name,
                    unit=unit,
                    data=populated_data,
                    supported_reference_metrics=tile.supported_reference_metrics
                )
                populated_tiles.append(populated_tile)

            except Exception as e:
                error_msg = f"Error populating tile {tile.id}: {str(e)}"
                logger.error(error_msg)
                errors.append(error_msg)

        return PopulatedDashboard(
            id=str(dashboard.id),
            name=dashboard.name,
            description=dashboard.description,
            tiles=populated_tiles,
            error=errors[0] if errors else None,
            organization_id=dashboard.organization_id
        )

    async def _calculate_single_reference_metric(self, ref_metric: ReferenceMetric, config: Dict[str, Any], current_date: datetime, current_value: Optional[float]) -> Optional[float]:
        """
        Calculate a single reference metric value
        
        Args:
            ref_metric: The reference metric configuration
            config: The tile configuration
            current_date: The current date
            current_value: The current value of the metric
            
        Returns:
            The calculated reference value or None if it couldn't be calculated
        """
        try:
            if ref_metric.type == ReferenceMetricType.TARGET:
                # Target value is static and provided directly
                return ref_metric.value
            
            elif ref_metric.type == ReferenceMetricType.PREVIOUS_DAY:
                # Previous day (yesterday)
                historical_date = current_date - timedelta(days=1)
                hist_value, _, hist_error = await self.get_aggregated_value(
                    config, historical_date, use_cache=True
                )
                if hist_error is None and hist_value is not None:
                    return hist_value
                
            elif ref_metric.type == ReferenceMetricType.PREVIOUS_WEEK:
                # Same day last week
                historical_date = current_date - timedelta(days=7)
                hist_value, _, hist_error = await self.get_aggregated_value(
                    config, historical_date, use_cache=True
                )
                if hist_error is None and hist_value is not None:
                    return hist_value
                
            elif ref_metric.type == ReferenceMetricType.PREVIOUS_MONTH:
                # Same date last month
                if current_date.month == 1:
                    historical_date = current_date.replace(year=current_date.year-1, month=12, day=min(current_date.day, 31))
                else:
                    # Get the last day of the previous month to avoid issues with different month lengths
                    last_day = 31 if current_date.month in [1, 3, 5, 7, 8, 10, 12] else 30
                    if current_date.month == 3:  # Special case for February
                        last_day = 29 if (current_date.year % 4 == 0 and (current_date.year % 100 != 0 or current_date.year % 400 == 0)) else 28
                    historical_date = current_date.replace(month=current_date.month-1, day=min(current_date.day, last_day))
                
                hist_value, _, hist_error = await self.get_aggregated_value(
                    config, historical_date, use_cache=True
                )
                if hist_error is None and hist_value is not None:
                    return hist_value
                
            elif ref_metric.type == ReferenceMetricType.MOVING_AVERAGE:
                # Moving average over n days
                window_size = ref_metric.params.get("window_size", 7)
                values = []
                
                # Collect values for the window
                for i in range(1, window_size + 1):
                    hist_date = current_date - timedelta(days=i)
                    hist_value, _, hist_error = await self.get_aggregated_value(
                        config, hist_date, use_cache=True
                    )
                    
                    if hist_error is None and hist_value is not None:
                        values.append(hist_value)
                
                # Calculate moving average if we have enough data
                if values:
                    return statistics.mean(values)
            
            return None
            
        except Exception as e:
            logger.error(f"Error calculating reference metric {ref_metric.name}: {e}")
            return None

    def _get_historical_date(self, current_date: datetime, time_resolution: Union[str, TimeResolution]) -> Optional[datetime]:
        """
        Get the appropriate historical date based on time resolution
        
        Args:
            current_date: The current date
            time_resolution: The time resolution (day, week, month)
            
        Returns:
            The historical date to compare against, or None if not applicable
        """
        # Handle string or enum input for time_resolution
        resolution_value = time_resolution
        if isinstance(time_resolution, TimeResolution):
            resolution_value = time_resolution.value
            
        if resolution_value == "day":
            return current_date - timedelta(days=1)
        elif resolution_value == "week":
            return current_date - timedelta(days=7)
        elif resolution_value == "month":
            # Use the first day of the previous month
            if current_date.month == 1:
                return current_date.replace(year=current_date.year-1, month=12, day=1)
            else:
                return current_date.replace(month=current_date.month-1, day=1)
        else:
            return None 