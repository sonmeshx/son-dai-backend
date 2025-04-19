from datetime import datetime, timedelta, UTC
from typing import Optional, List, Dict, Any, Union, Tuple
from models.dashboard_models import (
    TileConfig, TimeResolution, Tile, Dashboard, PopulatedDashboard, 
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
                            config, hist_date, use_cache=True
                        )
                        
                        if hist_error is None and hist_value is not None:
                            values.append(hist_value)
                    
                    # Calculate moving average if we have enough data
                    if values:
                        reference_values[ref_metric.name] = statistics.mean(values)

                elif ref_metric.type == ReferenceMetricType.PREDICTION:
                    # Prediction value from the prediction table for tomorrow
                    if tile.prediction_table:
                        prediction_date = current_date + timedelta(days=1)
                        
                        # Construct a config-like dict for the prediction query
                        # Do not apply filters or aggregation from the main tile config
                        pred_config = {
                            "table_name": tile.prediction_table.table_name,
                            "date_column": tile.prediction_table.date_column,
                            "value_column": tile.prediction_table.value_column,
                            "time_resolution": "day", # Assume daily predictions
                            "catalog": config.get("catalog", "iceberg"), # Inherit catalog/schema if possible
                            "db_schema": config.get("db_schema", "foundation"),
                        }
                        
                        # Get prediction value - skip cache and quality
                        pred_value, _, pred_error = await self.get_aggregated_value(
                            pred_config,
                            prediction_date,
                            use_cache=True, # Enable caching for prediction values
                            skip_quality=True
                        )
                        
                        if pred_error is None and pred_value is not None:
                            reference_values[ref_metric.name] = pred_value
                    else:
                        logger.warning(f"Tile {tile.id} requested prediction metric but has no prediction_table configured.")
            
            except Exception as e:
                logger.error(f"Error calculating reference metric {ref_metric.name}: {e}")
        
        return reference_values

    async def _calculate_change_percentage(self, current_value: float, reference_value: float, change_direction: ChangeDirection) -> float:
        """
        Calculate the percentage change between current and reference value
        
        Args:
            current_value: The current value
            reference_value: The reference value to compare against
            change_direction: Whether higher values are better or worse
            
        Returns:
            The percentage change (positive means improvement based on change_direction)
        """
        if reference_value == 0:
            # Avoid division by zero
            # If current is also 0, then no change (0%)
            # If current is not 0, then 100% change
            raw_change = 0 if current_value == 0 else 100
        else:
            # Calculate raw percentage change
            raw_change = ((current_value - reference_value) / reference_value) * 100
            
        # Adjust sign based on change direction
        if change_direction == ChangeDirection.NEGATIVE:
            # For metrics like "errors" where lower is better, invert the sign
            # so positive percentage means improvement
            return -raw_change
        else:
            # For positive or neutral metrics, higher values are better or neutral
            return raw_change

    async def populate_dashboard(self, dashboard: Dashboard, use_cache: bool = True, refresh_cache: bool = False) -> PopulatedDashboard:
        """Populate dashboard with data for all tiles, finding the latest available common date within the last 7 days."""
        populated_tiles_final = []
        errors = []
        final_date = None
        tile_results_by_date = {} # Cache results during date search: {date: {tile_id: (value, quality, error)}}
        max_days_back = 7

        logger.info(f"Populating dashboard {dashboard.id}. Searching for latest complete date within {max_days_back} days.")

        # Get all tile objects first
        tiles = []
        for tile_id in dashboard.tile_ids:
            try:
                tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                if tile:
                    tiles.append(tile)
                else:
                    logger.warning(f"Tile {tile_id} not found for dashboard {dashboard.id}")
                    # Add a placeholder error tile if needed, or just skip
            except Exception as e:
                logger.error(f"Error fetching tile {tile_id}: {e}")
                errors.append(f"Error fetching tile {tile_id}: {str(e)}")

        # --- Find the latest date with complete data --- 
        for days_back in range(max_days_back):
            attempt_date = (datetime.now(UTC) - timedelta(days=days_back)).replace(hour=0, minute=0, second=0, microsecond=0)
            logger.debug(f"Attempting date: {attempt_date.isoformat()} for dashboard {dashboard.id}")
            
            is_complete = True
            current_date_results = {} # {tile_id: (value, quality, error)}
            tile_results_by_date[attempt_date] = current_date_results

            for tile in tiles:
                tile_id_str = str(tile.id)
                try:
                    # Fetch value for this specific tile and date
                    value, quality_score, error = await self.get_aggregated_value(
                        tile.config, 
                        attempt_date, 
                        use_cache=use_cache, # Use cache during search
                        refresh_cache=refresh_cache # Respect refresh flag
                    )
                    current_date_results[tile_id_str] = (value, quality_score, error)

                    # Check for incompleteness (None value AND None error)
                    if value is None and error is None:
                        logger.debug(f"Incomplete data for tile {tile_id_str} on {attempt_date.isoformat()}")
                        is_complete = False
                        # No need to check other tiles for this date, move to previous day
                        break 
                except Exception as e:
                    # Treat unexpected errors during fetch as incomplete for safety
                    logger.error(f"Unexpected error fetching tile {tile_id_str} for date {attempt_date.isoformat()}: {e}")
                    current_date_results[tile_id_str] = (None, None, f"Internal error fetching data: {str(e)}")
                    is_complete = False
                    break
            
            if is_complete:
                logger.info(f"Found complete data for dashboard {dashboard.id} on date: {attempt_date.isoformat()}")
                final_date = attempt_date
                break # Found the date, exit the loop

        # If loop finished without finding a complete date
        if final_date is None:
            final_date = (datetime.now(UTC) - timedelta(days=max_days_back - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
            logger.warning(f"Could not find complete data within {max_days_back} days for dashboard {dashboard.id}. Using latest attempted date: {final_date.isoformat()}")
        
        # --- Populate tiles using the final determined date --- 
        final_results = tile_results_by_date.get(final_date, {}) # Get results for the final date

        for tile in tiles:
            tile_id_str = str(tile.id)
            try:
                # Get the result for this tile on the final date
                # If not found in cache (e.g., loop exited early), fetch it again
                if tile_id_str not in final_results:
                     value, quality_score, error = await self.get_aggregated_value(
                        tile.config, 
                        final_date, 
                        use_cache=use_cache,
                        refresh_cache=refresh_cache 
                    )
                else:
                    value, quality_score, error = final_results[tile_id_str]
                
                # --- Calculate Reference Metrics based on final_date --- 
                reference_values = {}
                
                # Calculate dashboard-level reference metrics
                for ref_metric in dashboard.reference_metrics:
                    if ref_metric.type in tile.supported_reference_metrics:
                        ref_value = await self._calculate_single_reference_metric(
                            tile, ref_metric, tile.config, final_date, value # Use final_date
                        )
                        if ref_value is not None:
                            change_percentage = None
                            if value is not None and ref_value != 0:
                                change_percentage = await self._calculate_change_percentage(
                                    value, ref_value, tile.change_direction if hasattr(tile, "change_direction") else ChangeDirection.POSITIVE
                                )
                            reference_values[ref_metric.name] = ReferenceValue(
                                value=ref_value,
                                change_percentage=change_percentage
                            )

                # Handle direct target value on the tile if supported
                if ReferenceMetricType.TARGET in tile.supported_reference_metrics and tile.target_value is not None:
                     target_value = tile.target_value
                     change_percentage = None
                     if value is not None and target_value != 0:
                        change_percentage = await self._calculate_change_percentage(
                            value, target_value, tile.change_direction if hasattr(tile, "change_direction") else ChangeDirection.POSITIVE
                        )
                     reference_values[ReferenceMetricType.TARGET.value] = ReferenceValue( # Use TARGET enum value as key
                         value=target_value,
                         change_percentage=change_percentage
                     )
                     
                # Create populated tile data
                populated_data = PopulatedTileData(
                    value=value,
                    quality_score=quality_score,
                    reference_values=reference_values,
                    error=error,
                    last_refresh=datetime.now(UTC) # Indicate when this specific population happened
                )

                # Get product name and unit from config dictionary
                product_name = tile.product_name or tile.config.get("product_name")
                unit = tile.config.get("unit", "")
                change_direction = tile.change_direction if hasattr(tile, "change_direction") else ChangeDirection.POSITIVE

                # Create populated tile with additional metadata
                populated_tile = PopulatedDashboardTile(
                    tile_id=tile_id_str,
                    name=tile.name,
                    product_name=product_name,
                    unit=unit,
                    data=populated_data,
                    supported_reference_metrics=tile.supported_reference_metrics,
                    target_value=tile.target_value,
                    change_direction=change_direction,
                    metadata=tile.metadata # Include tile metadata
                )
                populated_tiles_final.append(populated_tile)

            except Exception as e:
                error_msg = f"Error populating tile {tile.id} for date {final_date.isoformat()}: {str(e)}"
                logger.error(error_msg)
                errors.append(error_msg)
                # Optionally add a placeholder tile with the error
                populated_tiles_final.append(PopulatedDashboardTile(
                    tile_id=tile_id_str,
                    name=tile.name if tile else "Unknown Tile",
                    data=PopulatedTileData(error=error_msg, last_refresh=datetime.now(UTC))
                ))

        # Construct the final PopulatedDashboard object
        populated_dashboard = PopulatedDashboard(
            id=str(dashboard.id),
            name=dashboard.name,
            description=dashboard.description,
            imageUrl=dashboard.imageUrl,
            tiles=populated_tiles_final,
            tile_ids=[str(tid) for tid in dashboard.tile_ids], # Ensure tile_ids are strings
            is_public=dashboard.is_public,
            created_by=dashboard.created_by,
            metadata=dashboard.metadata,
            created_at=dashboard.created_at,
            updated_at=dashboard.updated_at,
            organization_id=dashboard.organization_id,
            tags=dashboard.tags,
            reference_metrics=dashboard.reference_metrics,
            last_refresh=datetime.now(UTC), # Overall dashboard refresh time
            # Include the date for which the data was populated
            # Add a field to PopulatedDashboard if you want to display this, e.g., `effective_date: Optional[datetime] = None`
            error=errors[0] if errors else None
        )
        # Optional: Add effective_date to the model and set it here
        # populated_dashboard.effective_date = final_date 
        
        return populated_dashboard

    async def _calculate_single_reference_metric(self, tile: Tile, ref_metric: ReferenceMetric, config: Dict[str, Any], current_date: datetime, current_value: Optional[float]) -> Optional[float]:
        """
        Calculate a single reference metric value
        
        Args:
            tile: The Tile object this reference metric belongs to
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

            elif ref_metric.type == ReferenceMetricType.PREDICTION:
                # Prediction value from the prediction table for tomorrow
                if tile.prediction_table:
                    prediction_date = current_date + timedelta(days=1)
                    
                    # Construct a config-like dict for the prediction query
                    # Do not apply filters or aggregation from the main tile config
                    pred_config = {
                        "table_name": tile.prediction_table.table_name,
                        "date_column": tile.prediction_table.date_column,
                        "value_column": tile.prediction_table.value_column,
                        "time_resolution": "day", # Assume daily predictions
                        "catalog": config.get("catalog", "iceberg"), # Inherit catalog/schema if possible
                        "db_schema": config.get("db_schema", "foundation"),
                    }
                    
                    # Get prediction value - skip cache and quality
                    pred_value, _, pred_error = await self.get_aggregated_value(
                        pred_config,
                        prediction_date,
                        use_cache=True, # Enable caching for prediction values
                        skip_quality=True
                    )
                    
                    if pred_error is None and pred_value is not None:
                        return pred_value
                else:
                    logger.warning(f"Tile {tile.id} requested prediction metric but has no prediction_table configured.")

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