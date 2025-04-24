from datetime import datetime, timedelta, UTC, date
from typing import Optional, List, Dict, Any, Union, Tuple, Set
from models.dashboard_models import (
    TileConfig, TimeResolution, Tile, Dashboard, PopulatedDashboard, TileChartDataPoint, TileChartData,
    PopulatedTileData, PopulatedDashboardTile, ReferenceMetric, 
    ReferenceMetricType, ChangeDirection, ReferenceValue
)
from services.trino_runner import TrinoRunner
from odmantic import AIOEngine
from services.cache import metric_cache
from async_mongo_client import engine
from bson import ObjectId
import logging
import statistics
import asyncio

logger = logging.getLogger(__name__)

class DashboardService:
    def __init__(self, trino_runner: TrinoRunner):
        self.trino_runner = trino_runner

    async def get_aggregated_value(
        self, 
        config: Dict[str, Any], 
        date: datetime, 
        use_cache: bool = True, 
        refresh_cache: bool = False,
        skip_quality: bool = False
    ) -> Tuple[Optional[float], Optional[float], Optional[str]]:
        """
        Get an aggregated value for a specific date based on the tile configuration
        
        Args:
            config: Tile configuration (table, columns, filters, etc.)
            date: The date to get the value for
            use_cache: Whether to use the cache
            refresh_cache: Whether to force a refresh of the cache
            skip_quality: Whether to skip querying for quality score (for historical values)
            
        Returns:
            Tuple of (value, quality_score, error)
        """
        try:
            # Convert config dict to TileConfig object for cache methods
            if use_cache and not refresh_cache:
                # Try to get from cache if enabled
                if isinstance(config, dict):
                    from models.dashboard_models import TileConfig
                    # Convert required fields to the expected format
                    time_resolution = config.get("time_resolution", "day")
                    aggregation = config.get("aggregation", "sum")
                    
                    # Create a minimal TileConfig for caching
                    tile_config = TileConfig(
                        table_name=config.get("table_name", ""),
                        value_column=config.get("value_column", ""),
                        date_column=config.get("date_column", ""),
                        aggregation=aggregation,
                        time_resolution=time_resolution,
                        filters=config.get("filters", {}),
                        product_name=config.get("product_name", ""),
                    )
                    
                    # Get from cache
                    cached_result = await metric_cache.get(tile_config, date)
                    if cached_result:
                        logger.debug(f"Cache hit for {tile_config.table_name} on {date}")
                        # Convert from (value, quality) to (value, quality, error)
                        value, quality = cached_result
                        return (value, quality, None)
            
            # Extract parameters from config
            table_name = config.get("table_name")
            catalog = config.get("catalog", "iceberg")
            db_schema = config.get("db_schema", "foundation")
            date_column = config.get("date_column")
            value_column = config.get("value_column")
            aggregation = config.get("aggregation", "sum")
            filters = config.get("filters", {})
            
            # Get the date filter based on time_resolution
            time_resolution = config.get("time_resolution", "day")
            if isinstance(time_resolution, str):
                # Convert string to enum if needed
                time_resolution = TimeResolution(time_resolution)
                
            date_filter = self._get_date_filter(time_resolution, date, date_column)
            
            # Build and execute the query
            result = await self._execute_value_query(
                catalog, 
                db_schema, 
                table_name, 
                date_filter, 
                value_column, 
                aggregation, 
                filters
            )
            
            # Extract the value from the result
            value = None
            if result and len(result) > 0 and "value" in result[0]:
                value = result[0]["value"]
                if value is not None:
                    try:
                        value = float(value)
                    except (TypeError, ValueError):
                        logger.error(f"Could not convert value to float: {value}")
                        value = None
                        
            quality_score = None
            
            # Only get quality if not skipped
            if not skip_quality and value is not None:
                # Get quality score if available
                quality_table_suffix = config.get("quality_table_suffix", "_validations")
                quality_table = f"_{table_name}{quality_table_suffix}"
                quality_score = await self._get_quality_score(
                    catalog, 
                    db_schema, 
                    quality_table, 
                    date_filter
                )
            
            # Cache the result
            if use_cache and value is not None:
                # Create a TileConfig for caching
                if isinstance(config, dict):
                    from models.dashboard_models import TileConfig
                    # Create minimal TileConfig
                    tile_config = TileConfig(
                        table_name=table_name,
                        value_column=value_column,
                        date_column=date_column,
                        aggregation=aggregation,
                        time_resolution=time_resolution,
                        filters=filters,
                        product_name=config.get("product_name", ""),
                    )
                    
                    # Store in cache - metric_cache.set expects a tuple of (value, quality)
                    await metric_cache.set(tile_config, date, (value, quality_score))
                
            return (value, quality_score, None)
            
        except Exception as e:
            logger.error(f"Error getting aggregated value: {str(e)}")
            return (None, None, str(e))

    async def _execute_value_query(
        self,
        catalog: str,
        db_schema: str,
        table_name: str,
        date_filter: str,
        value_column: str,
        aggregation: str,
        filters: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Execute a query to get an aggregated value
        
        Args:
            catalog: The catalog name (e.g., 'iceberg')
            db_schema: The database schema name
            table_name: The table name
            date_filter: The date filter condition
            value_column: The column to aggregate
            aggregation: The aggregation function (e.g., 'sum', 'avg')
            filters: Additional filters to apply
            
        Returns:
            List of query results
        """
        # Build filter conditions
        filter_conditions = [date_filter]
        
        # Add additional filters
        for key, value in filters.items():
            filter_conditions.append(f"{key} = '{value}'")
        
        # Combine all filters
        where_clause = " AND ".join(filter_conditions)
        
        # Build the query
        query = f"""
        SELECT CAST({aggregation}({value_column}) AS DOUBLE) as value
        FROM {catalog}.{db_schema}.{table_name}
        WHERE {where_clause}
        """
        
        # Execute the query
        success, results = await self.trino_runner.execute_query(query)
        
        if not success:
            logger.error(f"Error executing value query: {results}")
            return []
            
        # Log the results for debugging
        logger.debug(f"Query results for {table_name}: {results}")
            
        return results

    async def _get_quality_score(
        self,
        catalog: str,
        db_schema: str,
        quality_table: str,
        date_filter: str
    ) -> Optional[float]:
        """
        Get the quality score for a table
        
        Args:
            catalog: The catalog name (e.g., 'iceberg')
            db_schema: The database schema name
            quality_table: The quality table name
            date_filter: The date filter condition (not used - we always get the latest)
            
        Returns:
            The quality score as a float between 0 and 100, or None if not available
        """
        try:
            # Build the quality query - only use the latest regardless of date
            # This avoids running the quality query for every date we're querying
            query = f"""
            SELECT CAST(success_percent AS DOUBLE) as quality_score
            FROM {catalog}.{db_schema}.{quality_table}
            WHERE created_at = (
                SELECT MAX(created_at)
                FROM {catalog}.{db_schema}.{quality_table}
            )
            """
            
            # Execute the query
            success, results = await self.trino_runner.execute_query(query)
            
            if not success or not results:
                logger.warning(f"No quality score found for {quality_table}")
                return None
                
            # Get the quality score from the first result
            quality_score = results[0].get("quality_score")
            if quality_score is None:
                return None
                
            try:
                return float(quality_score)
            except (TypeError, ValueError) as e:
                logger.error(f"Could not convert quality score to float: {quality_score} - {e}")
                return None
                
        except Exception as e:
            logger.error(f"Error getting quality score for {quality_table}: {e}")
            return None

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
    
    async def pre_populate_dashboard(self, dashboard: Dashboard, tiles: List[Tile]) -> Dict[str, Any]:
        """
        Pre-populate cache for all tiles in a dashboard.
        Uses the current date implicitly.
        
        Args:
            dashboard: The dashboard to pre-populate
            tiles: List of tiles in the dashboard
            
        Returns:
            Dictionary with statistics about the pre-population
        """
        # Use current date/time
        date = datetime.now(UTC)
        logger.info(f"Pre-populating cache for dashboard {dashboard.name} ({dashboard.id}) for date {date.isoformat()}")
        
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
            stats = await self.pre_populate_dashboard(dashboard, tiles)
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

    async def get_aggregated_values_with_history(
        self, 
        config: Dict[str, Any], 
        current_date: datetime, 
        historical_date: datetime = None, 
        use_cache: bool = True, 
        refresh_cache: bool = False,
        skip_historical_quality: bool = False
    ) -> Tuple[Tuple[Optional[float], Optional[float], Optional[str]], Optional[Tuple[Optional[float], Optional[float], Optional[str]]]]:
        """
        Get two aggregated values: one for current date and one for historical date
        
        Args:
            config: Tile configuration dictionary
            current_date: Current date to query
            historical_date: Historical date to query (e.g., previous day/week/month)
            use_cache: Whether to use cache
            refresh_cache: Whether to force refresh cache
            skip_historical_quality: Whether to skip quality check for historical values
            
        Returns:
            Tuple of (current_result, historical_result)
            Where each result is (value, quality_score, error)
        """
        # Get current value
        current_result = await self.get_aggregated_value(
            config, 
            current_date, 
            use_cache, 
            refresh_cache
        )
        
        # Get historical value if a date is provided
        historical_result = None
        if historical_date:
            historical_result = await self.get_aggregated_value(
                config,
                historical_date,
                use_cache=True,  # Always use cache for historical values
                refresh_cache=False,  # Never force refresh for historical values
                skip_quality=skip_historical_quality  # Optionally skip quality check
            )
        
        return (current_result, historical_result)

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
        
        # Build quality query - only get the latest quality score regardless of date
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
                        use_cache=True,
                        skip_quality=True
                    )
                    
                    if hist_error is None and hist_value is not None:
                        reference_values[ref_metric.name] = hist_value
                    
                elif ref_metric.type == ReferenceMetricType.MOVING_AVERAGE:
                    # Calculate moving average using a single Trino query
                    try:
                        window_size = int(ref_metric.params.get("window_size", 7))
                        if window_size <= 0:
                            logger.warning(f"Invalid window_size {window_size} for moving average on tile {tile.id}. Must be > 0.")
                            return None

                        # Determine date range (ends yesterday, goes back window_size days)
                        end_date = (current_date - timedelta(days=1))
                        start_date = (end_date - timedelta(days=window_size - 1))
                        
                        # Extract config needed for query
                        catalog = config.get("catalog", "iceberg")
                        db_schema = config.get("db_schema", "foundation")
                        table_name = config.get("table_name")
                        date_column = config.get("date_column")
                        value_column = config.get("value_column")
                        filters = config.get("filters", {})
                        # Use aggregation from tile config (e.g., SUM, AVG applied daily)
                        daily_aggregation = config.get("aggregation", "sum") 

                        if not all([table_name, date_column, value_column, daily_aggregation]):
                            logger.error(f"Tile {tile.id} config missing required fields for moving average query.")
                            return None

                        # Build filter clause
                        filter_conditions = [
                            f"CAST(\"{date_column}\" AS DATE) BETWEEN DATE '{start_date.strftime('%Y-%m-%d')}' AND DATE '{end_date.strftime('%Y-%m-%d')}'"
                        ]
                        if filters:
                            for key, value in filters.items():
                                # Basic quoting/escaping, adjust if needed for complex values
                                filter_conditions.append(f"\"{key}\" = '{str(value).replace("'", "''")}'") 
                        filter_clause = " AND ".join(filter_conditions)

                        # Construct the single query
                        # Note: Assumes date_column can be cast to DATE. Adjust if it's already DATE.
                        # Using double quotes for identifiers assuming standard SQL/Trino behavior
                        query = f"""
                        SELECT CAST(AVG(daily_value) AS DOUBLE) as moving_average
                        FROM (
                            SELECT 
                                CAST({daily_aggregation}(\"{value_column}\") AS DOUBLE) as daily_value
                            FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
                            WHERE {filter_clause}
                            GROUP BY CAST(\"{date_column}\" AS DATE)
                        ) daily_aggregates
                        """
                        logger.debug(f"Executing Moving Average query for tile {tile.id}:\n{query}")

                        # Execute the query
                        success, results = await self.trino_runner.execute_query(query)

                        if success and results and len(results) > 0:
                            moving_avg = results[0].get('moving_average')
                            if moving_avg is not None:
                                 logger.debug(f"Moving average for tile {tile.id} ({window_size} days) = {moving_avg}")
                                 return float(moving_avg)
                            else:
                                 logger.warning(f"Moving average query for tile {tile.id} returned NULL.")
                        elif not success:
                             logger.error(f"Moving average query failed for tile {tile.id}. Error: {results}")
                        else:
                            logger.warning(f"Moving average query for tile {tile.id} returned no results.")
                            
                            # Return None if query failed or returned no/null data
                            # Ensure return_value remains None if moving_avg is None or query fails
                            return None 

                    except Exception as e:
                         logger.error(f"Error calculating moving average for tile {tile.id}, metric '{ref_metric.name}': {e}")
                         return None

                # --- RESTORE PREDICTION BLOCK --- 
                elif ref_metric.type == ReferenceMetricType.PREDICTION:
                    # Get prediction details from params
                    pred_table = ref_metric.params.get("prediction_table_name")
                    pred_date_col = ref_metric.params.get("prediction_date_column")
                    pred_value_col = ref_metric.params.get("prediction_value_column")

                    if not pred_table or not pred_date_col or not pred_value_col:
                        logger.warning(f"Tile {tile.id}, metric '{ref_metric.name}': PREDICTION type missing required params (prediction_table_name, prediction_date_column, prediction_value_column)")
                        return None

                    # Get horizon from params, default to 1 day ahead - needed for warning log
                    try:
                        days_ahead = int(ref_metric.params.get("days_ahead", 1))
                    except (ValueError, TypeError):
                        # Don't need to log warning here again if default is used
                        days_ahead = 1
                    
                    # Calculate prediction date: effective_date + 1 day 
                    prediction_date = current_date + timedelta(days=1)
                    logger.debug(f"Tile {tile.id}, metric '{ref_metric.name}': Calculating prediction date based on effective_date {current_date.isoformat()} + 1 day = {prediction_date.isoformat()}")
                    # Log a warning if days_ahead param was set but is being ignored for date calculation
                    if "days_ahead" in ref_metric.params and days_ahead != 1:
                         logger.warning(f"Tile {tile.id}, metric '{ref_metric.name}': 'days_ahead' parameter ({days_ahead}) is ignored. Prediction is always fetched for effective_date + 1 day.")

                    # Construct config, inheriting catalog/schema from main tile config if available
                    pred_config = {
                        "table_name": pred_table,
                        "date_column": pred_date_col,
                        "value_column": pred_value_col,
                        "time_resolution": "day", 
                        "catalog": config.get("catalog", "iceberg"), 
                        "db_schema": config.get("db_schema", "foundation"),
                    }
                    
                    # Get prediction value
                    pred_value, _, pred_error = await self.get_aggregated_value(
                        pred_config,
                        prediction_date,
                        use_cache=True, 
                        skip_quality=True 
                    )
                    
                    # Return value if successful, log errors
                    if pred_error is None:
                         # Even if value is None (no prediction found for that date), return it
                        reference_values[ref_metric.name] = pred_value 
                    elif pred_error:
                         logger.error(f"Tile {tile.id}, metric '{ref_metric.name}': Error fetching prediction: {pred_error}")
                # --- END RESTORED BLOCK --- 

            except Exception as e:
                logger.error(f"Error calculating reference metric {ref_metric.name}: {e}")
        
        return reference_values

    async def _get_latest_common_date(self, tiles: List[Tile], dashboard_id: str) -> datetime:
        """
        Find the latest date for which all main tile data tables likely have data.
        Uses a UNION ALL query to get MAX(date) from the main config tables.
        Ignores prediction tables.
        Returns the minimum of those maximum dates.
        Falls back to yesterday if no common date can be determined.
        """
        unique_tables: Set[Tuple[str, str, str, str]] = set()
        cfg = None

        # 1. Gather unique table configurations from MAIN tile config ONLY
        for tile in tiles:
            try:
                # From main config
                cfg = tile.config
                if cfg and cfg.get("table_name") and cfg.get("date_column"):
                    catalog = cfg.get("catalog", "iceberg")
                    schema = cfg.get("db_schema", "foundation")
                    table = cfg.get("table_name")
                    date_col = cfg.get("date_column")
                    unique_tables.add((catalog, schema, table, date_col))
                # --- REMOVED logic to check reference_metrics for prediction tables --- 

            except Exception as e:
                logger.error(f"Error processing tile config for date finding (tile_id: {tile.id}): {e}")

        if not unique_tables:
            logger.warning(f"No tables found to determine latest common date for dashboard {dashboard_id}. Falling back to yesterday.")
            return (datetime.now(UTC) - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

        # 2. Build UNION ALL Query parts
        union_parts = []
        for catalog, schema, table, date_col in unique_tables:
             # ... (Safety check) ...
             if not all(c.isalnum() or c in ('_', '-') for c in table) or \
                not all(c.isalnum() or c in ('_', '-') for c in date_col):
                  logger.warning(f"Skipping potentially unsafe table/column for date query: {catalog}.{schema}.{table}.{date_col}")
                  continue
             # Cast to DATE for consistent comparison, handle potential timestamp columns
             union_parts.append(f"SELECT MAX(CAST(\"{date_col}\" AS DATE)) as max_date FROM \"{catalog}\".\"{schema}\".\"{table}\"")

        if not union_parts:
             # ... (Fallback logic) ...
             return (datetime.now(UTC) - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

        # Wrap the UNION ALL in a SELECT MIN()
        subquery = "\nUNION ALL\n".join(union_parts)
        full_query = f"SELECT MIN(max_date) as final_common_date FROM ({subquery}) all_max_dates"
        
        logger.debug(f"Executing Min(Max) date query for dashboard {dashboard_id}:")
        logger.debug(f"{full_query}")

        # 3. Execute Query
        success, results = await self.trino_runner.execute_query(full_query)

        # 4. Determine Final Date
        fallback_date = (datetime.now(UTC) - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        final_date = fallback_date 

        if success and results and len(results) > 0:
            min_max_date_val = results[0].get('final_common_date')
            if min_max_date_val is not None:
                try:
                    # Handle datetime, date, or string from Trino
                    # Check string first
                    if isinstance(min_max_date_val, str):
                        try:
                            parsed_date = datetime.fromisoformat(min_max_date_val.replace(' ', 'T')).replace(tzinfo=UTC)
                        except ValueError:
                            try:
                                parsed_date = datetime.strptime(min_max_date_val, '%Y-%m-%d').replace(tzinfo=UTC)
                            except ValueError:
                                logger.warning(f"Could not parse date string from Min(Max) query: {min_max_date_val}")
                    # Check datetime (important: check before date as datetime is subclass of date)
                    elif isinstance(min_max_date_val, datetime):
                        parsed_date = min_max_date_val.replace(tzinfo=UTC) if min_max_date_val.tzinfo is None else min_max_date_val
                    # Check date
                    elif isinstance(min_max_date_val, date):
                         parsed_date = datetime.combine(min_max_date_val, datetime.min.time(), tzinfo=UTC)
                    
                    if parsed_date:
                        final_date = parsed_date
                        logger.info(f"Determined latest common date for dashboard {dashboard_id} as: {final_date.isoformat()}")
                    else:
                         logger.warning(f"Could not interpret final_common_date value: {min_max_date_val} (type: {type(min_max_date_val)}). Using fallback: {fallback_date.isoformat()}")
                except Exception as parse_err:
                      logger.error(f"Error parsing final_common_date value {min_max_date_val}: {parse_err}. Using fallback: {fallback_date.isoformat()}")
            else:
                logger.warning(f"Min(Max) date query for dashboard {dashboard_id} returned NULL. Using fallback: {fallback_date.isoformat()}")
        else:
            logger.error(f"Min(Max) date query failed for dashboard {dashboard_id}. Error: {results}. Using fallback: {fallback_date.isoformat()}")

        return final_date.replace(hour=0, minute=0, second=0, microsecond=0)

    async def populate_dashboard(self, dashboard: Dashboard, use_cache: bool = True, refresh_cache: bool = False) -> PopulatedDashboard:
        """Populate dashboard with data for all tiles, using the latest common date determined by querying max dates."""
        populated_tiles_final = []
        errors = []
        # Remove old date finding logic
        # tile_results_by_date = {} 
        # max_days_back = 7

        logger.info(f"Populating dashboard {dashboard.id}. Determining latest common date.")

        # Get all tile objects first
        tiles = []
        for tile_id in dashboard.tile_ids:
            try:
                tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                if tile:
                    tiles.append(tile)
                else:
                    logger.warning(f"Tile {tile_id} not found for dashboard {dashboard.id}")
            except Exception as e:
                logger.error(f"Error fetching tile {tile_id}: {e}")
                errors.append(f"Error fetching tile {tile_id}: {str(e)}")

        # Determine the date to use
        final_date = await self._get_latest_common_date(tiles, str(dashboard.id))
        
        # Store results for the final date to avoid re-fetching if needed later (though not strictly necessary now)
        final_results = {} 
        # Store prediction tasks and results
        prediction_tasks_map: Dict[str, List[asyncio.Task]] = {}
        prediction_dates_map: Dict[str, List[date]] = {}
        prediction_results_map: Dict[str, List[Tuple[Optional[float], Optional[float], Optional[str]]]] = {}

        # --- First pass: Fetch main value and reference metrics (excluding predictions) --- 
        for tile in tiles:
            tile_id_str = str(tile.id)
            try:
                # Fetch the data for the final determined date
                value, quality_score, error = await self.get_aggregated_value(
                    tile.config, 
                    final_date, 
                    use_cache=use_cache,
                    refresh_cache=refresh_cache 
                )
                final_results[tile_id_str] = (value, quality_score, error) # Store main result

                # --- Calculate Reference Metrics (excluding predictions now) --- 
                reference_values = [] # Initialize as list
                
                # Calculate reference metrics DEFINED ON THE TILE
                for ref_metric in tile.reference_metrics: # Iterate tile's metrics
                    # Skip prediction type here, will be handled later
                    if ref_metric.type == ReferenceMetricType.PREDICTION:
                        continue 

                    ref_value = await self._calculate_single_reference_metric(
                        tile, ref_metric, tile.config, final_date, value 
                    )
                    reference_values.append(ReferenceValue(
                        name=ref_metric.name, 
                        type=ref_metric.type, # Add the type
                        value=ref_value,
                    ))

                # --- Prepare Prediction Fetching Tasks (if applicable) --- 
                prediction_config = None
                prediction_ref_metric = None
                for ref_metric in tile.reference_metrics:
                    if ref_metric.type == ReferenceMetricType.PREDICTION:
                        pred_table = ref_metric.params.get("prediction_table_name")
                        pred_date_col = ref_metric.params.get("prediction_date_column")
                        pred_value_col = ref_metric.params.get("prediction_value_column")
                        if pred_table and pred_date_col and pred_value_col:
                            prediction_config = {
                                "table_name": pred_table,
                                "date_column": pred_date_col,
                                "value_column": pred_value_col,
                                "time_resolution": "day",
                                "catalog": tile.config.get("catalog", "iceberg"),
                                "db_schema": tile.config.get("db_schema", "foundation"),
                            }
                            prediction_ref_metric = ref_metric # Store the metric config itself
                            break # Assuming only one prediction config per tile for now
                        else:
                            logger.warning(f"Tile {tile_id_str}, metric '{ref_metric.name}': Skipping PREDICTION due to missing params.")
                
                if prediction_config:
                    logger.info(f"Preparing 10 day prediction fetch for tile {tile_id_str}")
                    tile_prediction_tasks = []
                    tile_prediction_dates = []
                    for i in range(1, 11): # 1 to 10 days ahead
                        prediction_target_date = final_date.date() + timedelta(days=i)
                        prediction_dt = datetime.combine(prediction_target_date, datetime.min.time(), tzinfo=UTC)
                        tile_prediction_dates.append(prediction_target_date)
                        task = self.get_aggregated_value(
                            prediction_config, 
                            prediction_dt, 
                            use_cache=True, # Use cache for predictions
                            skip_quality=True
                        )
                        tile_prediction_tasks.append(task)
                    
                    prediction_tasks_map[tile_id_str] = tile_prediction_tasks
                    prediction_dates_map[tile_id_str] = tile_prediction_dates

                # Store intermediate results (without predictions yet)
                populated_data = PopulatedTileData(
                    value=value,
                    quality_score=quality_score,
                    reference_values=reference_values,
                    error=error,
                    effective_date=final_date,
                    prediction_series=[], # Initialize empty
                    metadata={} 
                )
                product_name = tile.product_name or tile.config.get("product_name")
                unit = tile.config.get("unit", "")
                change_direction = tile.change_direction 
                populated_tile = PopulatedDashboardTile(
                    tile_id=tile_id_str,
                    name=tile.name,
                    product_name=product_name,
                    unit=unit,
                    data=populated_data,
                    change_direction=change_direction,
                )
                populated_tiles_final.append(populated_tile)

            except Exception as e:
                # Handle errors during main value/reference metric fetching
                error_msg = f"Error processing tile {tile.id} (main data): {str(e)}"
                logger.error(error_msg, exc_info=True)
                errors.append(error_msg)
                populated_tiles_final.append(PopulatedDashboardTile(
                    tile_id=tile_id_str,
                    name=tile.name if tile else "Unknown Tile",
                    data=PopulatedTileData(error=error_msg)
                ))
        
        # --- Second pass: Gather and process prediction results --- 
        if prediction_tasks_map:
            all_prediction_tasks = [task for tasks in prediction_tasks_map.values() for task in tasks]
            logger.info(f"Gathering results for {len(all_prediction_tasks)} prediction tasks...")
            try:
                all_prediction_results = await asyncio.gather(*all_prediction_tasks, return_exceptions=True)
                logger.info("Finished gathering prediction results.")
                
                # Map results back to tiles
                current_index = 0
                for tile_id_str, tasks in prediction_tasks_map.items():
                    num_tasks = len(tasks)
                    results_for_tile = all_prediction_results[current_index : current_index + num_tasks]
                    prediction_results_map[tile_id_str] = []
                    for result in results_for_tile:
                         if isinstance(result, Exception):
                              logger.error(f"Error fetching prediction for tile {tile_id_str}: {result}")
                              prediction_results_map[tile_id_str].append((None, None, str(result)))
                         else:
                              prediction_results_map[tile_id_str].append(result)
                    current_index += num_tasks

            except Exception as gather_err:
                logger.error(f"Error gathering prediction results: {gather_err}", exc_info=True)
                # Mark all predictions as errored if gather fails
                for tile_id_str in prediction_tasks_map:
                    prediction_results_map[tile_id_str] = [(None, None, "Failed to gather prediction results")] * len(prediction_tasks_map[tile_id_str])

        # --- Third pass: Update populated_tiles_final with prediction series --- 
        for i, populated_tile in enumerate(populated_tiles_final):
            tile_id_str = populated_tile.tile_id
            if tile_id_str in prediction_results_map:
                prediction_series = []
                dates_for_tile = prediction_dates_map.get(tile_id_str, [])
                results_for_tile = prediction_results_map.get(tile_id_str, [])
                
                for date_idx, target_date in enumerate(dates_for_tile):
                    if date_idx < len(results_for_tile):
                        value, _, error = results_for_tile[date_idx]
                        if error:
                            # Optionally log error here again or just skip/add null point
                            logger.debug(f"Prediction error for tile {tile_id_str} on {target_date}: {error}")
                            prediction_series.append(TileChartDataPoint(date=target_date, value=None))
                        else:
                             # value can be None if prediction wasn't found for that date
                            prediction_series.append(TileChartDataPoint(date=target_date, value=value))
                    else:
                        # Should not happen if logic is correct, but handle defensively
                        prediction_series.append(TileChartDataPoint(date=target_date, value=None))
                
                # Update the existing PopulatedTileData object
                populated_tiles_final[i].data.prediction_series = prediction_series


        # Construct the final PopulatedDashboard object
        # Explicitly handle datetime fields from the ODMantic model
        dashboard_created_at = dashboard.created_at if hasattr(dashboard, 'created_at') and isinstance(dashboard.created_at, datetime) else None
        dashboard_updated_at = dashboard.updated_at if hasattr(dashboard, 'updated_at') and isinstance(dashboard.updated_at, datetime) else None

        populated_dashboard = PopulatedDashboard(
             id=str(dashboard.id),
             name=dashboard.name,
             description=dashboard.description,
             imageUrl=dashboard.imageUrl,
             tiles=populated_tiles_final,
             tile_ids=[str(tid) for tid in dashboard.tile_ids], 
             is_public=dashboard.is_public,
             created_by=dashboard.created_by,
             metadata=dashboard.metadata.copy() if dashboard.metadata else {},
             created_at=dashboard_created_at, # Use explicitly handled value
             updated_at=dashboard_updated_at, # Use explicitly handled value
             organization_id=dashboard.organization_id,
             tags=dashboard.tags.copy() if dashboard.tags else [],
             last_refresh=datetime.now(UTC), # This is generated now, should be fine
             error=errors[0] if errors else None
         )
        
        return populated_dashboard

    async def _calculate_single_reference_metric(self, tile: Tile, ref_metric: ReferenceMetric, config: Dict[str, Any], current_date: datetime, current_value: Optional[float]) -> Optional[float]:
        """
        Calculate a single reference metric value defined on a tile.
        
        Args:
            tile: The Tile object this reference metric belongs to
            ref_metric: The reference metric configuration
            config: The tile configuration
            current_date: The current date
            current_value: The current value of the metric
            
        Returns:
            The calculated reference value or None if it couldn't be calculated
        """
        metric_type = ref_metric.type
        metric_name = ref_metric.name
        tile_id = tile.id
        return_value = None # Default return value
        try:
            if metric_type == ReferenceMetricType.TARGET:
                # Target value is static and provided directly
                target_val = ref_metric.params.get("value") 
                if target_val is not None:
                    try:
                        return_value = float(target_val)
                    except (ValueError, TypeError):
                         logger.warning(f"Invalid target value... Tile {tile_id}, Metric {metric_name}")
                else:
                     logger.warning(f"Target metric defined but no value... Tile {tile_id}, Metric {metric_name}")
            
            elif metric_type == ReferenceMetricType.PREVIOUS_DAY:
                # Past observation needs historical data
                historical_date = current_date - timedelta(days=1)
                hist_value, _, hist_error = await self.get_aggregated_value(
                    config, historical_date, use_cache=True, skip_quality=True
                )
                if hist_error is None and hist_value is not None:
                    return_value = hist_value
                
            elif metric_type == ReferenceMetricType.PREVIOUS_WEEK:
                # Past observation needs historical data
                historical_date = current_date - timedelta(days=7)
                hist_value, _, hist_error = await self.get_aggregated_value(
                    config, historical_date, use_cache=True, skip_quality=True
                )
                if hist_error is None and hist_value is not None:
                    return_value = hist_value
                
            elif metric_type == ReferenceMetricType.PREVIOUS_MONTH:
                # Past observation needs historical data
                if current_date.month == 1:
                    historical_date = current_date.replace(year=current_date.year-1, month=12, day=min(current_date.day, 31))
                else:
                    last_day = 31 if current_date.month in [1, 3, 5, 7, 8, 10, 12] else 30
                    if current_date.month == 3: 
                        last_day = 29 if (current_date.year % 4 == 0 and (current_date.year % 100 != 0 or current_date.year % 400 == 0)) else 28
                    historical_date = current_date.replace(month=current_date.month-1, day=min(current_date.day, last_day))
                
                hist_value, _, hist_error = await self.get_aggregated_value(
                    config, historical_date, use_cache=True, skip_quality=True
                )
                if hist_error is None and hist_value is not None:
                    return_value = hist_value
                
            elif metric_type == ReferenceMetricType.MOVING_AVERAGE:
                # Calculate moving average using a single Trino query
                try:
                    window_size = int(ref_metric.params.get("window_size", 7))
                    if window_size <= 0:
                        logger.warning(f"Invalid window_size {window_size} for moving average on tile {tile.id}. Must be > 0.")
                        return None

                    # Determine date range (ends yesterday, goes back window_size days)
                    end_date = (current_date - timedelta(days=1))
                    start_date = (end_date - timedelta(days=window_size - 1))
                    
                    # Extract config needed for query
                    catalog = config.get("catalog", "iceberg")
                    db_schema = config.get("db_schema", "foundation")
                    table_name = config.get("table_name")
                    date_column = config.get("date_column")
                    value_column = config.get("value_column")
                    filters = config.get("filters", {})
                    # Use aggregation from tile config (e.g., SUM, AVG applied daily)
                    daily_aggregation = config.get("aggregation", "sum") 

                    if not all([table_name, date_column, value_column, daily_aggregation]):
                        logger.error(f"Tile {tile.id} config missing required fields for moving average query.")
                        return None

                    # Build filter clause
                    filter_conditions = [
                        f"CAST(\"{date_column}\" AS DATE) BETWEEN DATE '{start_date.strftime('%Y-%m-%d')}' AND DATE '{end_date.strftime('%Y-%m-%d')}'"
                    ]
                    if filters:
                        for key, value in filters.items():
                            # Basic quoting/escaping, adjust if needed for complex values
                            filter_conditions.append(f"\"{key}\" = '{str(value).replace("'", "''")}'") 
                    filter_clause = " AND ".join(filter_conditions)

                    # Construct the single query
                    # Note: Assumes date_column can be cast to DATE. Adjust if it's already DATE.
                    # Using double quotes for identifiers assuming standard SQL/Trino behavior
                    query = f"""
                    SELECT CAST(AVG(daily_value) AS DOUBLE) as moving_average
                    FROM (
                        SELECT 
                            CAST({daily_aggregation}(\"{value_column}\") AS DOUBLE) as daily_value
                        FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
                        WHERE {filter_clause}
                        GROUP BY CAST(\"{date_column}\" AS DATE)
                    ) daily_aggregates
                    """
                    logger.debug(f"Executing Moving Average query for tile {tile.id}:\n{query}")

                    # Execute the query
                    success, results = await self.trino_runner.execute_query(query)

                    if success and results and len(results) > 0:
                        moving_avg = results[0].get('moving_average')
                        if moving_avg is not None:
                             logger.debug(f"Moving average for tile {tile.id} ({window_size} days) = {moving_avg}")
                             return_value = float(moving_avg)
                        else:
                             logger.warning(f"Moving average query for tile {tile.id} returned NULL.")
                    elif not success:
                         logger.error(f"Moving average query failed for tile {tile.id}. Error: {results}")
                    else:
                        logger.warning(f"Moving average query for tile {tile.id} returned no results.")
                        
                        # Return None if query failed or returned no/null data
                        # Ensure return_value remains None if moving_avg is None or query fails
                        if return_value is None:
                            return None 

                except Exception as e:
                     logger.error(f"Error calculating moving average for tile {tile.id}, metric '{metric_name}': {e}")
                     return None

            # --- RESTORE PREDICTION BLOCK --- 
            elif metric_type == ReferenceMetricType.PREDICTION:
                # Get prediction details from params
                pred_table = ref_metric.params.get("prediction_table_name")
                pred_date_col = ref_metric.params.get("prediction_date_column")
                pred_value_col = ref_metric.params.get("prediction_value_column")

                if not pred_table or not pred_date_col or not pred_value_col:
                    logger.warning(f"Tile {tile.id}, metric '{ref_metric.name}': PREDICTION type missing required params (prediction_table_name, prediction_date_column, prediction_value_column)")
                    return None

                # Get horizon from params, default to 1 day ahead - needed for warning log
                try:
                    days_ahead = int(ref_metric.params.get("days_ahead", 1))
                except (ValueError, TypeError):
                    # Don't need to log warning here again if default is used
                    days_ahead = 1
                
                # Calculate prediction date: effective_date + 1 day 
                prediction_date = current_date + timedelta(days=1)
                logger.debug(f"Tile {tile.id}, metric '{ref_metric.name}': Calculating prediction date based on effective_date {current_date.isoformat()} + 1 day = {prediction_date.isoformat()}")
                # Log a warning if days_ahead param was set but is being ignored for date calculation
                if "days_ahead" in ref_metric.params and days_ahead != 1:
                     logger.warning(f"Tile {tile.id}, metric '{ref_metric.name}': 'days_ahead' parameter ({days_ahead}) is ignored. Prediction is always fetched for effective_date + 1 day.")

                # Construct config, inheriting catalog/schema from main tile config if available
                pred_config = {
                    "table_name": pred_table,
                    "date_column": pred_date_col,
                    "value_column": pred_value_col,
                    "time_resolution": "day", 
                    "catalog": config.get("catalog", "iceberg"), 
                    "db_schema": config.get("db_schema", "foundation"),
                }
                
                # Get prediction value
                pred_value, _, pred_error = await self.get_aggregated_value(
                    pred_config,
                    prediction_date,
                    use_cache=True, 
                    skip_quality=True 
                )
                
                # Return value if successful, log errors
                if pred_error is None:
                     # Even if value is None (no prediction found for that date), return it
                    return_value = pred_value 
                elif pred_error:
                     logger.error(f"Tile {tile.id}, metric '{ref_metric.name}': Error fetching prediction: {pred_error}")
            # --- END RESTORED BLOCK --- 

            # Log the value being returned before exiting the try block
            logger.debug(f"_calculate_single_reference_metric Tile={tile_id}, Metric='{metric_name}', Type={metric_type} -> Returning: {return_value} (Type: {type(return_value)})" )
            return return_value
            
        except Exception as e:
            logger.error(f"Error calculating reference metric {metric_name} for tile {tile_id}: {e}")
            # Ensure we log what's returned in case of top-level exception
            logger.debug(f"_calculate_single_reference_metric Tile={tile_id}, Metric='{metric_name}', Type={metric_type} -> Returning None due to error.")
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

    async def _query_derived_values(self, config: Union[Dict[str, Any], TileConfig], date: datetime) -> Dict[str, tuple[Optional[float], Optional[float], Optional[str]]]:
        """
        Query values for a derived tile (with multiple dimensions)
        
        Args:
            config: The tile configuration to use (as a dictionary or TileConfig)
            date: The date to query for
            
        Returns:
            Dictionary with dimension values as keys and (value, quality_score, error) tuples as values
        """
        # Convert to dict if it's a TileConfig
        if not isinstance(config, dict):
            config = config.dict()
            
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
            # Only get the latest quality score regardless of date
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
        

    async def _query_historical_range(self, tile_config: Dict[str, Any], start_date: date, end_date: date) -> Dict[date, float]:
        """Queries aggregated daily values for a given date range."""
        results_map: Dict[date, float] = {}
        try:
            catalog = tile_config.get("catalog", "iceberg")
            db_schema = tile_config.get("db_schema", "foundation")
            table_name = tile_config.get("table_name")
            date_column = tile_config.get("date_column")
            value_column = tile_config.get("value_column")
            filters = tile_config.get("filters", {})
            daily_aggregation = tile_config.get("aggregation", "sum")

            if not all([table_name, date_column, value_column, daily_aggregation]):
                logger.error(f"Tile config missing required fields for historical range query.")
                return results_map

            # Build filter clause
            filter_conditions = [
                f"CAST(\"{date_column}\" AS DATE) BETWEEN DATE '{start_date.strftime('%Y-%m-%d')}' AND DATE '{end_date.strftime('%Y-%m-%d')}'"
            ]
            if filters:
                for key, value in filters.items():
                    filter_conditions.append(f"\"{key}\" = '{str(value).replace("'", "''")}'")
            filter_clause = " AND ".join(filter_conditions)

            # Construct the query to get daily aggregates
            query = f"""
            SELECT
                CAST(\"{date_column}\" AS DATE) as metric_date,
                CAST({daily_aggregation}(\"{value_column}\") AS DOUBLE) as daily_value
            FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
            WHERE {filter_clause}
            GROUP BY CAST(\"{date_column}\" AS DATE)
            ORDER BY metric_date
            """
            logger.debug(f"Executing Historical Range query:\n{query}")

            success, results = await self.trino_runner.execute_query(query)

            if success and results:
                for row in results:
                    metric_date = row.get('metric_date')
                    daily_value = row.get('daily_value')
                    if metric_date and daily_value is not None:
                         # Ensure metric_date is a date object
                        if isinstance(metric_date, str):
                            try:
                                metric_date = date.fromisoformat(metric_date)
                            except ValueError: continue # Skip if date is invalid
                        elif isinstance(metric_date, datetime):
                             metric_date = metric_date.date()
                        elif not isinstance(metric_date, date):
                            continue # Skip if not a date type

                        results_map[metric_date] = float(daily_value)
            elif not success:
                 logger.error(f"Historical range query failed. Error: {results}")

        except Exception as e:
            logger.error(f"Error querying historical range: {e}", exc_info=True)

        return results_map

    async def get_tile_chart_data(self, tile: Tile, days_historical: int = 30, days_prediction: int = 10) -> TileChartData:
        """Fetches historical and prediction data for a tile chart."""
        chart_data = TileChartData()

        # 1. Determine Date for Historical Data
        # Use the latest common date as the end date for historical series
        hist_end_date = await self._get_latest_common_date([tile], str(tile.id))
        hist_start_date = hist_end_date - timedelta(days=days_historical - 1) # Inclusive range

        # 2. Fetch Historical Data (using single query)
        logger.info(f"Fetching {days_historical} days historical data for tile {tile.id} ending {hist_end_date.date()}")
        historical_values = await self._query_historical_range(
            tile.config, hist_start_date.date(), hist_end_date.date()
        )
        # Convert to list of objects, ensuring all dates in range are present (even if null)
        current_date = hist_start_date.date()
        while current_date <= hist_end_date.date():
             chart_data.data.append(TileChartDataPoint(
                 date=current_date,
                 value=historical_values.get(current_date) # Will be None if missing
             ))
             current_date += timedelta(days=1)


        # 3. Fetch Prediction Data (using range query)
        prediction_config = None
        for metric in tile.reference_metrics:
             if metric.type == ReferenceMetricType.PREDICTION:
                  pred_table = metric.params.get("prediction_table_name")
                  pred_date_col = metric.params.get("prediction_date_column")
                  pred_value_col = metric.params.get("prediction_value_column")
                  if pred_table and pred_date_col and pred_value_col:
                        prediction_config = {
                            "table_name": pred_table,
                            "date_column": pred_date_col,
                            "value_column": pred_value_col,
                            # Assume prediction tables have daily granularity and pre-aggregated values
                            "time_resolution": "day", 
                            "aggregation": "sum", 
                            "catalog": tile.config.get("catalog", "iceberg"),
                            "db_schema": tile.config.get("db_schema", "foundation"),
                            "filters": {} # Assume no extra filters needed
                        }
                        break # Use the first valid prediction config found
                  else:
                       logger.warning(f"Skipping prediction metric '{metric.name}' due to missing params in get_tile_chart_data.")

        if prediction_config:
            pred_start_date = hist_end_date.date() + timedelta(days=1)
            pred_end_date = pred_start_date + timedelta(days=days_prediction -1) # days_prediction includes start day
            logger.info(f"Fetching {days_prediction} days prediction data for tile {tile.id} from {pred_start_date} to {pred_end_date}")
            
            prediction_values = await self._query_historical_range(
                prediction_config, pred_start_date, pred_end_date
            )
            
            # Populate prediction list, only including dates with values
            # Sort by date to ensure correct order
            for pred_date in sorted(prediction_values.keys()):
                 value = prediction_values.get(pred_date)
                 if value is not None:
                      chart_data.prediction.append(TileChartDataPoint(
                          date=pred_date,
                          value=value
                      ))
        else:
             logger.info(f"No valid prediction configuration found for tile {tile.id}, skipping prediction fetch.")

        return chart_data        

    # --- Add new method for single tile data ---
    async def get_populated_tile_data(self, tile: Tile, use_cache: bool = True, refresh_cache: bool = False) -> PopulatedDashboardTile:
        """Fetches the main value and calculates reference metrics for a single tile."""
        tile_id_str = str(tile.id)
        logger.info(f"Populating single tile data for tile ID: {tile_id_str}")

        try:
            # 1. Determine Date
            final_date = await self._get_latest_common_date([tile], tile_id_str)

            # 2. Fetch Main Value
            value, quality_score, error = await self.get_aggregated_value(
                tile.config,
                final_date,
                use_cache=use_cache,
                refresh_cache=refresh_cache
            )

            # 3. Calculate Reference Metrics (including predictions now)
            reference_values = []
            for ref_metric in tile.reference_metrics:
                ref_value = await self._calculate_single_reference_metric(
                    tile, ref_metric, tile.config, final_date, value
                )
                reference_values.append(ReferenceValue(
                    name=ref_metric.name,
                    type=ref_metric.type,
                    value=ref_value, 
                ))
            
            # 4. Construct PopulatedTileData (without prediction_series)
            populated_data = PopulatedTileData(
                value=value,
                quality_score=quality_score,
                reference_values=reference_values,
                error=error,
                effective_date=final_date,
                metadata={} # Add specific metadata if needed
            )

            # 5. Construct PopulatedDashboardTile (Response)
            product_name = tile.product_name or tile.config.get("product_name")
            unit = tile.config.get("unit", "")
            change_direction = tile.change_direction

            populated_tile = PopulatedDashboardTile(
                tile_id=tile_id_str,
                name=tile.name,
                product_name=product_name,
                unit=unit,
                data=populated_data,
                change_direction=change_direction,
                metadata=tile.metadata.copy() if tile.metadata else {}
            )
            return populated_tile

        except Exception as e:
            error_msg = f"Error populating single tile {tile_id_str}: {str(e)}"
            logger.error(error_msg, exc_info=True)
            # Return a populated tile structure with the error
            return PopulatedDashboardTile(
                tile_id=tile_id_str,
                name=tile.name if tile else "Unknown Tile",
                data=PopulatedTileData(error=error_msg)
            )        