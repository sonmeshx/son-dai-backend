from datetime import datetime, timedelta, UTC, date
from typing import Optional, List, Dict, Any, Union, Tuple, Set
from models.dashboard_models import (
    TileConfig, TimeResolution, Tile, Dashboard, PopulatedDashboard, TileChartDataPoint, TileChartData,
    PopulatedTileData, PopulatedDashboardTile, ReferenceMetric, 
    ReferenceMetricType, ChangeDirection, ReferenceValue, Filter, FilterOperator
)
from services.trino_runner import TrinoRunner
from odmantic import AIOEngine
from services.cache import metric_cache
from async_mongo_client import engine
from bson import ObjectId
import logging
import statistics
import asyncio
from fastapi import HTTPException
from utils.sql_validation import validate_table_name, validate_column_name

logger = logging.getLogger(__name__)

class DashboardService:
    def __init__(self, trino_runner: TrinoRunner):
        self.trino_runner = trino_runner

    def _validate_tile_config(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and sanitize SQL identifiers in tile configuration
        
        Args:
            config: The tile configuration to validate
            
        Returns:
            Validated configuration
            
        Raises:
            HTTPException: If any required identifier is invalid
        """
        # Validate table name
        table_name = config.get("table_name")
        if table_name:
            validated_table = validate_table_name(table_name)
            if not validated_table:
                raise HTTPException(status_code=400, detail=f"Invalid table name: {table_name}")
            config["table_name"] = validated_table
            
        # Validate column names
        for col_key in ["date_column", "value_column", "secondary_dimension"]:
            col_name = config.get(col_key)
            if col_name:
                validated_col = validate_column_name(col_name)
                if not validated_col:
                    raise HTTPException(status_code=400, detail=f"Invalid column name for {col_key}: {col_name}")
                config[col_key] = validated_col
                
        # Validate filter column names
        filters = config.get("filters", {})
        validated_filters = {}
        for key, value in filters.items():
            validated_key = validate_column_name(key)
            if not validated_key:
                raise HTTPException(status_code=400, detail=f"Invalid filter column name: {key}")
            validated_filters[validated_key] = value
        config["filters"] = validated_filters
        
        return config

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
        # --- ADD TRACING LOG --- 
        table_name = config.get("table_name", "unknown")
        logger.info(f"TRACE: get_aggregated_value called for table '{table_name}', date '{date.isoformat()}'")
        # --- END TRACING LOG ---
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
        filters: Dict[str, Filter]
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
            filters: Dictionary mapping column names to Filter objects
            
        Returns:
            List of query results
        """
        # Build filter conditions
        filter_conditions = [date_filter]
        
        # Add additional filters
        for column, filter_obj in filters.items():
            try:
                condition = self._build_filter_condition(column, filter_obj)
                filter_conditions.append(condition)
            except ValueError as e:
                logger.error(f"Error building filter condition: {e}")
                continue
        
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
        Uses the latest common date across all tiles.
        
        Args:
            dashboard: The dashboard to pre-populate
            tiles: List of tiles in the dashboard
            
        Returns:
            Dictionary with statistics about the pre-population
        """
        # Get the latest common date instead of using current date
        date = await self._get_latest_common_date(tiles, str(dashboard.id))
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

        # Store populated tiles for dashboard caching
        populated_tiles = []
        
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
                    # Add error tile to populated tiles
                    populated_tiles.append(PopulatedDashboardTile(
                        tile_id=str(tile.id),
                        name=tile.name,
                        data=PopulatedTileData(error=error)
                    ))
                # Count as populated if we got a value without error
                elif value is not None:
                    stats["populated_tiles"] += 1
                    # Add populated tile to list
                    populated_tiles.append(PopulatedDashboardTile(
                        tile_id=str(tile.id),
                        name=tile.name,
                        product_name=tile.product_name or tile.config.get("product_name"),
                        unit=tile.config.get("unit", ""),
                        data=PopulatedTileData(
                            value=value,
                            quality_score=quality_score,
                            effective_date=date
                        ),
                        change_direction=tile.change_direction,
                        metadata=tile.metadata.copy() if tile.metadata else {}
                    ))
                else:
                    # This is not an error, just missing data
                    stats["missing_data"] += 1
                    logger.info(f"No data available for tile {tile.name} ({tile.id}) on {date}")
                    # Add tile with missing data
                    populated_tiles.append(PopulatedDashboardTile(
                        tile_id=str(tile.id),
                        name=tile.name,
                        data=PopulatedTileData(
                            error="No data available",
                            effective_date=date
                        )
                    ))
                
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
                # Add error tile to populated tiles
                populated_tiles.append(PopulatedDashboardTile(
                    tile_id=str(tile.id),
                    name=tile.name,
                    data=PopulatedTileData(error=str(e))
                ))

        # Cache the complete populated dashboard
        populated_dashboard = PopulatedDashboard(
            id=str(dashboard.id),
            name=dashboard.name,
            description=dashboard.description,
            imageUrl=dashboard.imageUrl,
            tiles=populated_tiles,
            tile_ids=[str(tid) for tid in dashboard.tile_ids],
            is_public=dashboard.is_public,
            created_by=dashboard.created_by,
            metadata=dashboard.metadata.copy() if dashboard.metadata else {},
            created_at=dashboard.created_at,
            updated_at=dashboard.updated_at,
            organization_id=dashboard.organization_id,
            tags=dashboard.tags.copy() if dashboard.tags else [],
            last_refresh=datetime.now(UTC)
        )
        
        # Cache the complete dashboard
        dashboard_cache_key = f"dashboard:{dashboard.id}"
        await metric_cache.set_raw(dashboard_cache_key, populated_dashboard)
        logger.info(f"Cached complete dashboard {dashboard.id}")
        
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
                    # Calculate moving average using a single optimized Trino query
                    try:
                        window_size = int(ref_metric.params.get("window_size", 7))
                        if window_size <= 0:
                            logger.warning(f"Invalid window_size {window_size} for moving average on tile {tile.id}. Must be > 0.")
                            return None

                        # Determine date range (ends yesterday, goes back window_size days)
                        # The window ends the day *before* the current_date
                        end_date = current_date - timedelta(days=1) 
                        start_date = (end_date - timedelta(days=window_size - 1))
                        
                        # Extract config needed for query
                        catalog = config.get("catalog", "iceberg")
                        db_schema = config.get("db_schema", "foundation")
                        table_name = config.get("table_name")
                        date_column = config.get("date_column")
                        value_column = config.get("value_column")
                        filters = config.get("filters", {})
                        # This is the aggregation to apply *per day* before averaging
                        daily_aggregation = config.get("aggregation", "sum")

                        if not all([table_name, date_column, value_column, daily_aggregation]):
                            logger.error(f"Tile {tile.id} config missing required fields for moving average query.")
                            return None

                        # Build filter clause
                        # Ensure dates are formatted correctly for Trino DATE comparison
                        filter_conditions = [
                            f"CAST(\"{date_column}\" AS DATE) BETWEEN DATE '{start_date.strftime('%Y-%m-%d')}' AND DATE '{end_date.strftime('%Y-%m-%d')}'"
                        ]
                        if filters:
                            for key, value in filters.items():
                                # Ensure quotes are handled correctly for different value types if necessary
                                escaped_value = str(value).replace("'", "''")
                                filter_conditions.append(f"\"{key}\" = '{escaped_value}'")
                        filter_clause = " AND ".join(filter_conditions)

                        # Construct the single query
                        # Note: Assumes date_column can be cast to DATE. Adjust if it's already DATE.
                        # Using double quotes for identifiers assuming standard SQL/Trino behavior
                        # Calculates the AVG of the daily aggregated values within the window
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
                            
                            # Ensure return_value remains None if moving_avg is None or query fails
                            if return_value is None: 
                                return None # Explicitly return None here

                    except Exception as e:
                         logger.error(f"Error calculating moving average for tile {tile.id}, metric '{ref_metric.name}': {e}", exc_info=True)
                         # return_value remains None

                elif ref_metric.type == ReferenceMetricType.PREDICTION:
                    pred_table = ref_metric.params.get("prediction_table_name")
                    pred_date_col = ref_metric.params.get("prediction_date_column")
                    pred_value_col = ref_metric.params.get("prediction_value_column")

                    # --- ADD DIAGNOSTIC LOG --- 
                    logger.info(f"DIAGNOSTIC - Tile={tile.id}, Metric='{ref_metric.name}', Params Check: table='{pred_table}', date_col='{pred_date_col}', value_col='{pred_value_col}'")
                    # --- END DIAGNOSTIC LOG --- 

                    if not pred_table or not pred_date_col or not pred_value_col:
                        logger.warning(f"Tile {tile.id}, metric '{ref_metric.name}': PREDICTION type missing required params at runtime.") # Updated log message
                        return None

                    # Calculate prediction date: effective_date + 1 day 
                    prediction_date = current_date + timedelta(days=1)
                    
                    # --- ADD LOG BEFORE FETCH --- 
                    logger.info(f"TRACE - Tile={tile.id}, Metric='{ref_metric.name}', PRE-FETCHING prediction for {prediction_date.isoformat()}")
                    # --- END LOG BEFORE FETCH --- 
                    
                    pred_config = {
                        "table_name": pred_table,
                        "date_column": pred_date_col,
                        "value_column": pred_value_col,
                        "time_resolution": "day", 
                        "aggregation": "sum", # Assume predictions are pre-aggregated
                        "catalog": config.get("catalog", "iceberg"),
                        "db_schema": config.get("db_schema", "foundation"),
                        "filters": {} # Assume no extra filters needed
                    }
                    
                    pred_value, _, pred_error = await self.get_aggregated_value(
                        pred_config,
                        prediction_date,
                        # --- Temporarily disable cache for prediction fetch --- 
                        use_cache=False, # Changed from True 
                        # --- End change --- 
                        skip_quality=True 
                    )
                    
                    # --- ADD LOG AFTER FETCH (Optional but good) --- 
                    logger.info(f"TRACE - Tile={tile.id}, Metric='{ref_metric.name}', POST-FETCHED prediction. Error: {pred_error}, Value: {pred_value}")
                    # --- END LOG AFTER FETCH --- 

                    if pred_error is None:
                        return_value = pred_value # Can be None if no prediction found
                    else:
                        logger.error(f"Tile {tile.id}, metric '{ref_metric.name}': Error fetching prediction: {pred_error}")
                        # return_value remains None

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
        Ensures the returned date is not greater than today.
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
        today_str = datetime.now(UTC).strftime('%Y-%m-%d')
        
        for catalog, schema, table, date_col in unique_tables:
             # ... (Safety check) ...
             if not all(c.isalnum() or c in ('_', '-') for c in table) or \
                not all(c.isalnum() or c in ('_', '-') for c in date_col):
                  logger.warning(f"Skipping potentially unsafe table/column for date query: {catalog}.{schema}.{table}.{date_col}")
                  continue
             # Cast to DATE for consistent comparison, handle potential timestamp columns
             # Add condition to ensure date is not greater than today
             union_parts.append(f"""
                SELECT MAX(CAST(\"{date_col}\" AS DATE)) as max_date 
                FROM \"{catalog}\".\"{schema}\".\"{table}\"
                WHERE CAST(\"{date_col}\" AS DATE) <= DATE '{today_str}'
             """)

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
        """Populate dashboard with data for all tiles concurrently, using the latest common date determined by querying max dates."""
        dashboard_id_str = str(dashboard.id)
        logger.info(f"Populating dashboard {dashboard_id_str}. Use cache: {use_cache}, Refresh cache: {refresh_cache}")
        
        # First, check if we have a cached dashboard that can be returned
        if use_cache and not refresh_cache:
            dashboard_cache_key = f"dashboard:{dashboard_id_str}"
            cached_dashboard = await metric_cache.get_raw(dashboard_cache_key)
            if cached_dashboard:
                logger.info(f"Cache hit for dashboard {dashboard_id_str}")
                return cached_dashboard
        
        # Continue with the existing logic if no cache hit
        logger.info(f"Cache miss or refresh requested for dashboard {dashboard_id_str}. Determining latest common date.")

        # 1. Fetch all Tile objects first
        tiles_map: Dict[str, Tile] = {}
        errors = []
        tile_fetch_tasks = []
        async def fetch_tile(tile_id_str):
            try:
                tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id_str))
                if tile:
                    return tile_id_str, tile
                else:
                    logger.warning(f"Tile {tile_id_str} not found for dashboard {dashboard_id_str}")
                    return tile_id_str, None
            except Exception as e:
                logger.error(f"Error fetching tile object {tile_id_str}: {e}")
                errors.append(f"Error fetching tile object {tile_id_str}: {str(e)}")
                return tile_id_str, f"Error fetching tile object: {str(e)}" # Return error indication
        
        for tid in dashboard.tile_ids:
             tile_fetch_tasks.append(asyncio.create_task(fetch_tile(str(tid))))
        
        fetched_tile_results = await asyncio.gather(*tile_fetch_tasks)
        
        tiles = []
        for tile_id_str, result in fetched_tile_results:
             if isinstance(result, Tile):
                  tiles_map[tile_id_str] = result
                  tiles.append(result)
             elif result is None: # Tile not found
                  pass # Already logged warning
             else: # Error occurred
                  # Error already added to errors list
                  pass 

        if not tiles:
            logger.warning(f"No valid tiles found or fetched for dashboard {dashboard_id_str}. Returning empty dashboard.")
            # Construct an empty but valid PopulatedDashboard structure
            return PopulatedDashboard(
                 id=dashboard_id_str, name=dashboard.name, description=dashboard.description,
                 imageUrl=dashboard.imageUrl, tiles=[], tile_ids=[str(tid) for tid in dashboard.tile_ids],
                 is_public=dashboard.is_public, created_by=dashboard.created_by,
                 metadata=dashboard.metadata.copy() if dashboard.metadata else {},
                 created_at=dashboard.created_at, updated_at=dashboard.updated_at, 
                 organization_id=dashboard.organization_id, tags=dashboard.tags.copy() if dashboard.tags else [],
                 last_refresh=datetime.now(UTC), error="No valid tiles found or fetched."
            )

        # 2. Determine the common date to use for all tiles
        final_date = await self._get_latest_common_date(tiles, dashboard_id_str)
        logger.info(f"Using common effective date: {final_date.isoformat()} for dashboard {dashboard_id_str}")
        
        # 3. Create concurrent tasks for populating each tile's data
        populate_tasks = []
        original_tile_order = [str(tid) for tid in dashboard.tile_ids] # Preserve original order

        for tile_id_str, tile in tiles_map.items():
            # Create task using get_populated_tile_data, passing the common date
            task = asyncio.create_task(self.get_populated_tile_data(
                tile=tile,
                use_cache=use_cache,
                refresh_cache=refresh_cache,
                effective_date_override=final_date # Pass the common date
            ), name=f"populate_tile_{tile_id_str}") # Optional task name for debugging
            populate_tasks.append(task)

        # 4. Gather results concurrently
        logger.info(f"Gathering populated data for {len(populate_tasks)} tiles concurrently...")
        populated_tile_results = await asyncio.gather(*populate_tasks, return_exceptions=True)
        logger.info("Finished gathering populated tile data.")

        # 5. Assemble the final dashboard, preserving original order and handling errors
        populated_tiles_final_map = {}
        for result in populated_tile_results:
            if isinstance(result, Exception):
                 # Attempt to get tile_id from task name if possible
                 task_name = asyncio.current_task().get_name() if asyncio.current_task() else "unknown_task"
                 tile_id_from_task = task_name.split('_')[-1] if task_name.startswith("populate_tile_") else "unknown"
                 error_msg = f"Error populating tile {tile_id_from_task}: {str(result)}"
                 logger.error(error_msg, exc_info=result) 
                 errors.append(error_msg)
                 # Store error marker? Need tile_id mapping.
                 # We might need to map tasks back to tile_ids more robustly if exceptions occur.
                 # For now, we might lose the tile if the task fails badly.
                 # A safer way is to wrap the gather call or process results carefully. 
                 # TODO: Improve error handling for gather exceptions to map back to tile_id
            elif isinstance(result, PopulatedDashboardTile):
                 populated_tiles_final_map[result.tile_id] = result
            else:
                 logger.error(f"Unexpected result type from gather: {type(result)}")
                 errors.append(f"Unexpected result type: {type(result)}")

        # Build final list in original order
        ordered_populated_tiles = []
        for tile_id_str in original_tile_order:
             if tile_id_str in populated_tiles_final_map:
                  ordered_populated_tiles.append(populated_tiles_final_map[tile_id_str])
             else:
                  # Tile might be missing due to fetch error or population error
                  logger.warning(f"Tile {tile_id_str} missing from final populated results.")
                  # Optionally add a placeholder error tile
                  if tile_id_str in tiles_map: # Check if we have the tile object
                       tile_name = tiles_map[tile_id_str].name
                  else:
                       tile_name = "Unknown Tile"
                  ordered_populated_tiles.append(PopulatedDashboardTile(
                      tile_id=tile_id_str,
                      name=tile_name,
                      data=PopulatedTileData(error=f"Failed to populate tile data for {tile_id_str}.") # Generic error
                  ))

        # Construct the final PopulatedDashboard object
        dashboard_created_at = dashboard.created_at if hasattr(dashboard, 'created_at') and isinstance(dashboard.created_at, datetime) else None
        dashboard_updated_at = dashboard.updated_at if hasattr(dashboard, 'updated_at') and isinstance(dashboard.updated_at, datetime) else None

        populated_dashboard = PopulatedDashboard(
             id=dashboard_id_str,
             name=dashboard.name,
             description=dashboard.description,
             imageUrl=dashboard.imageUrl,
             tiles=ordered_populated_tiles, # Use ordered list
             tile_ids=[str(tid) for tid in dashboard.tile_ids], 
             is_public=dashboard.is_public,
             created_by=dashboard.created_by,
             metadata=dashboard.metadata.copy() if dashboard.metadata else {},
             created_at=dashboard_created_at, 
             updated_at=dashboard_updated_at, 
             organization_id=dashboard.organization_id,
             tags=dashboard.tags.copy() if dashboard.tags else [],
             last_refresh=datetime.now(UTC), 
             error=" | ".join(errors) if errors else None # Combine errors
         )
        
        # Cache the entire populated dashboard
        if use_cache:
            dashboard_cache_key = f"dashboard:{dashboard_id_str}"
            await metric_cache.set_raw(dashboard_cache_key, populated_dashboard)
            logger.info(f"Cached dashboard {dashboard_id_str}")
        
        return populated_dashboard

    async def _calculate_single_reference_metric(self, tile: Tile, ref_metric: ReferenceMetric, config: Dict[str, Any], current_date: datetime, current_value: Optional[float]) -> Optional[float]:
        """
        Calculate a single reference metric value defined on a tile.
        
        Args:
            tile: The Tile object this reference metric belongs to
            ref_metric: The reference metric configuration
            config: The tile configuration
            current_date: The current date (effective_date for the main metric)
            current_value: The current value of the metric (not used currently, but passed in)
            
        Returns:
            The calculated reference value or None if it couldn't be calculated
        """
        metric_type = ref_metric.type
        metric_name = ref_metric.name
        tile_id = tile.id
        # --- ADD TRACING LOG --- 
        logger.info(f"TRACE: _calculate_single_reference_metric called for tile '{tile_id}', metric '{metric_name}', type '{metric_type}', date '{current_date.isoformat()}'")
        # --- END TRACING LOG ---
        return_value = None # Default return value
        
        try:
            if metric_type == ReferenceMetricType.TARGET:
                target_val = ref_metric.params.get("value") 
                if target_val is not None:
                    try:
                        return_value = float(target_val)
                    except (ValueError, TypeError):
                        logger.warning(f"Invalid target value... Tile {tile_id}, Metric {metric_name}")
                else:
                    logger.warning(f"Target metric defined but no value... Tile {tile_id}, Metric {metric_name}")
            
            elif metric_type == ReferenceMetricType.PREVIOUS_DAY:
                historical_date = current_date - timedelta(days=1)
                hist_value, _, hist_error = await self.get_aggregated_value(
                    config, historical_date, use_cache=True, skip_quality=True
                )
                if hist_error is None and hist_value is not None:
                    return_value = hist_value
                
            elif metric_type == ReferenceMetricType.PREVIOUS_WEEK:
                historical_date = current_date - timedelta(days=7)
                hist_value, _, hist_error = await self.get_aggregated_value(
                    config, historical_date, use_cache=True, skip_quality=True
                )
                if hist_error is None and hist_value is not None:
                    return_value = hist_value
                
            elif metric_type == ReferenceMetricType.PREVIOUS_MONTH:
                if current_date.month == 1:
                    historical_date = current_date.replace(year=current_date.year-1, month=12, day=min(current_date.day, 31))
                else:
                    # Find last day of previous month correctly
                    first_day_of_current_month = current_date.replace(day=1)
                    last_day_of_previous_month = first_day_of_current_month - timedelta(days=1)
                    historical_date = last_day_of_previous_month.replace(day=min(current_date.day, last_day_of_previous_month.day))

                hist_value, _, hist_error = await self.get_aggregated_value(
                    config, historical_date, use_cache=True, skip_quality=True
                )
                if hist_error is None and hist_value is not None:
                    return_value = hist_value
                
            elif metric_type == ReferenceMetricType.MOVING_AVERAGE:
                try:
                    window_size = int(ref_metric.params.get("window_size", 7))
                    if window_size <= 0:
                        logger.warning(f"Invalid window_size {window_size} for moving average on tile {tile.id}. Must be > 0.")
                        return None

                    # The window ends the day *before* the current_date
                    end_date = current_date - timedelta(days=1) 
                    start_date = end_date - timedelta(days=window_size - 1)
                    
                    catalog = config.get("catalog", "iceberg")
                    db_schema = config.get("db_schema", "foundation")
                    table_name = config.get("table_name")
                    date_column = config.get("date_column")
                    value_column = config.get("value_column")
                    filters = config.get("filters", {})
                    daily_aggregation = config.get("aggregation", "sum") # Aggregation per day

                    if not all([table_name, date_column, value_column, daily_aggregation]):
                        logger.error(f"Tile {tile.id} config missing required fields for moving average query.")
                        return None

                    # Build filter clause
                    filter_conditions = [
                        f'CAST("{date_column}" AS DATE) BETWEEN DATE \'{start_date.strftime("%Y-%m-%d")}\' AND DATE \'{end_date.strftime("%Y-%m-%d")}\''
                    ]
                    if filters:
                        for key, value in filters.items():
                            escaped_value = str(value).replace("'", "''")
                            filter_conditions.append(f'"{key}" = \'{escaped_value}\'')
                    filter_clause = " AND ".join(filter_conditions)

                    # Construct the single query to average the daily aggregates
                    query = f"""
                    SELECT CAST(AVG(daily_value) AS DOUBLE) as moving_average
                    FROM (
                        SELECT 
                            CAST({daily_aggregation}("{value_column}\") AS DOUBLE) as daily_value
                        FROM "{catalog}"."{db_schema}"."{table_name}"
                        WHERE {filter_clause}
                        GROUP BY CAST("{date_column}" AS DATE)
                    ) daily_aggregates
                    """
                    logger.debug(f"Executing Moving Average query for tile {tile.id}:\\n{query}")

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
                        # return_value remains None

                except Exception as e:
                    logger.error(f"Error calculating moving average for tile {tile.id}, metric '{metric_name}': {e}", exc_info=True)
                    # return_value remains None

            elif metric_type == ReferenceMetricType.PREDICTION:
                pred_table = ref_metric.params.get("prediction_table_name")
                pred_date_col = ref_metric.params.get("prediction_date_column")
                pred_value_col = ref_metric.params.get("prediction_value_column")

                # --- ADD DIAGNOSTIC LOG --- 
                logger.info(f"DIAGNOSTIC - Tile={tile_id}, Metric='{metric_name}', Params Check: table='{pred_table}', date_col='{pred_date_col}', value_col='{pred_value_col}'")
                # --- END DIAGNOSTIC LOG --- 

                if not pred_table or not pred_date_col or not pred_value_col:
                    logger.warning(f"Tile {tile_id}, metric '{metric_name}': PREDICTION type missing required params at runtime.") # Updated log message
                    return None

                # Calculate prediction date: effective_date + 1 day 
                prediction_date = current_date + timedelta(days=1)
                
                # --- ADD LOG BEFORE FETCH --- 
                logger.info(f"TRACE - Tile={tile_id}, Metric='{metric_name}', PRE-FETCHING prediction for {prediction_date.isoformat()}")
                # --- END LOG BEFORE FETCH --- 
                
                pred_config = {
                    "table_name": pred_table,
                    "date_column": pred_date_col,
                    "value_column": pred_value_col,
                    "time_resolution": "day", 
                    "aggregation": "sum", # Assume predictions are pre-aggregated
                    "catalog": config.get("catalog", "iceberg"),
                    "db_schema": config.get("db_schema", "foundation"),
                    "filters": {} # Assume no extra filters needed
                }
                
                pred_value, _, pred_error = await self.get_aggregated_value(
                    pred_config,
                    prediction_date,
                    # --- Temporarily disable cache for prediction fetch --- 
                    use_cache=False, # Changed from True 
                    # --- End change --- 
                    skip_quality=True 
                )
                
                # --- ADD LOG AFTER FETCH (Optional but good) --- 
                logger.info(f"TRACE - Tile={tile_id}, Metric='{metric_name}', POST-FETCHED prediction. Error: {pred_error}, Value: {pred_value}")
                # --- END LOG AFTER FETCH --- 

                if pred_error is None:
                    return_value = pred_value # Can be None if no prediction found
                else:
                    logger.error(f"Tile {tile_id}, metric '{metric_name}': Error fetching prediction: {pred_error}")
                    # return_value remains None

        except Exception as e:
            logger.error(f"Unexpected error calculating reference metric {metric_name} for tile {tile_id}: {e}", exc_info=True)
            # return_value remains None

        # Log final value before returning
        logger.debug(f"_calculate_single_reference_metric Tile={tile_id}, Metric='{metric_name}', Type={metric_type} -> Returning: {return_value} (Type: {type(return_value)})" )
        return return_value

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
            
        # Validate configuration
        config = self._validate_tile_config(config)
        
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
        
        for column, filter_obj in filters.items():
            # Skip the secondary dimension, we'll handle it differently
            if column != secondary_dimension:
                try:
                    condition = self._build_filter_condition(column, filter_obj)
                    filter_conditions.append(condition)
                except ValueError as e:
                    logger.error(f"Error building filter condition: {e}")
                    continue
        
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
                            results[key] = (value, quality_score, error)
            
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
        # Validate configuration
        tile_config = self._validate_tile_config(tile_config)
        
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
            
            # Add additional filters
            for column, filter_obj in filters.items():
                try:
                    condition = self._build_filter_condition(column, filter_obj)
                    filter_conditions.append(condition)
                except ValueError as e:
                    logger.error(f"Error building filter condition: {e}")
                    continue
                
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
        hist_end_date = await self._get_latest_common_date([tile], str(tile.id))
        hist_start_date = hist_end_date - timedelta(days=days_historical - 1)

        # 2. Fetch Historical Data (using single query)
        logger.info(f"Fetching {days_historical} days historical data for tile {tile.id} ending {hist_end_date.date()}")
        historical_values = await self._query_historical_range(
            tile.config, hist_start_date.date(), hist_end_date.date()
        )
        # Convert to list of objects, only including dates with values
        for hist_date in sorted(historical_values.keys()):
             value = historical_values.get(hist_date)
             if value is not None:
                  chart_data.data.append(TileChartDataPoint(
                      date=hist_date,
                      value=value
                  ))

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
                            "time_resolution": "day", 
                            "aggregation": "sum", # Assume predictions are pre-aggregated
                            "catalog": tile.config.get("catalog", "iceberg"),
                            "db_schema": tile.config.get("db_schema", "foundation"),
                            "filters": {} # Assume no extra filters needed
                        }
                        break # Use the first valid prediction config found
                  else:
                       logger.warning(f"Skipping prediction metric '{metric.name}' due to missing params in get_tile_chart_data.")

        if prediction_config:
            pred_start_date = hist_end_date.date() + timedelta(days=1)
            pred_end_date = pred_start_date + timedelta(days=days_prediction - 1)
            logger.info(f"Fetching prediction data for tile {tile.id} from {pred_start_date} to {pred_end_date}")
            
            # --- ADD TRACING LOGS --- 
            logger.info(f"TRACE: get_tile_chart_data attempting range query for predictions: {pred_start_date} to {pred_end_date}")
            # --- END TRACING LOG ---
            prediction_values = await self._query_historical_range(
                prediction_config, pred_start_date, pred_end_date
            )
            # --- ADD TRACING LOGS --- 
            logger.info(f"TRACE: get_tile_chart_data finished range query for predictions. Result keys: {list(prediction_values.keys())}")
            # --- END TRACING LOG ---
            
            # Populate prediction list, only including dates with values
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
    async def get_populated_tile_data(
        self, 
        tile: Tile, 
        use_cache: bool = True, 
        refresh_cache: bool = False, 
        days_prediction: int = 10,
        effective_date_override: Optional[datetime] = None # Added parameter
    ) -> PopulatedDashboardTile:
        """Fetches the main value and calculates all reference metrics (including prediction) for a single tile, using a specific effective date if provided.""" 
        tile_id_str = str(tile.id)
        logger.info(f"Populating single tile data for tile ID: {tile_id_str}")

        try:
            # 1. Determine Date
            if effective_date_override:
                final_date = effective_date_override
                logger.info(f"Using effective_date_override: {final_date.isoformat()} for tile {tile_id_str}")
            else:
                # Fallback to calculating latest date for the single tile if no override
                final_date = await self._get_latest_common_date([tile], tile_id_str)
                logger.info(f"Calculated latest date: {final_date.isoformat()} for tile {tile_id_str}")

            # 2. Fetch Main Value
            value, quality_score, error = await self.get_aggregated_value(
                tile.config,
                final_date,
                use_cache=use_cache,
                refresh_cache=refresh_cache
            )

            # 3. Calculate ALL Reference Metrics (including predictions)
            reference_values = []
            for ref_metric in tile.reference_metrics:
                # Call the metric calculation function which now handles predictions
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
                reference_values=reference_values, # Now includes prediction value
                error=error,
                effective_date=final_date,
                metadata={} 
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

    def _build_filter_condition(self, column: str, filter_obj: Filter) -> str:
        """
        Build a SQL filter condition based on the filter operator and value
        
        Args:
            column: The column name to filter on
            filter_obj: The Filter object containing operator and value
            
        Returns:
            SQL condition string
        """
        operator = filter_obj.operator
        value = filter_obj.value
        
        # Handle NULL checks first
        if operator == FilterOperator.IS_NULL:
            return f'"{column}" IS NULL'
        elif operator == FilterOperator.IS_NOT_NULL:
            return f'"{column}" IS NOT NULL'
        
        # Handle list-based operators
        if operator in [FilterOperator.IN, FilterOperator.NOT_IN]:
            if not isinstance(value, (list, tuple)):
                value = [value]
            # Escape single quotes in values
            values_str = ", ".join(f"'{str(v).replace("'", "''")}'" for v in value)
            return f'"{column}" {"IN" if operator == FilterOperator.IN else "NOT IN"} ({values_str})'
        
        # Handle string pattern matching
        if operator in [FilterOperator.CONTAINS, FilterOperator.NOT_CONTAINS, FilterOperator.STARTS_WITH, FilterOperator.ENDS_WITH]:
            escaped_value = str(value).replace("'", "''")
            if operator == FilterOperator.CONTAINS:
                return f'"{column}" LIKE \'%{escaped_value}%\''
            elif operator == FilterOperator.NOT_CONTAINS:
                return f'"{column}" NOT LIKE \'%{escaped_value}%\''
            elif operator == FilterOperator.STARTS_WITH:
                return f'"{column}" LIKE \'{escaped_value}%\''
            else:  # ENDS_WITH
                return f'"{column}" LIKE \'%{escaped_value}\''
        
        # Handle comparison operators
        operator_map = {
            FilterOperator.EQUALS: "=",
            FilterOperator.NOT_EQUALS: "!=",
            FilterOperator.GREATER_THAN: ">",
            FilterOperator.GREATER_THAN_EQUALS: ">=",
            FilterOperator.LESS_THAN: "<",
            FilterOperator.LESS_THAN_EQUALS: "<="
        }
        
        sql_operator = operator_map.get(operator)
        if sql_operator:
            # Escape single quotes in string values
            if isinstance(value, str):
                value = f"'{value.replace("'", "''")}'"
            else:
                value = str(value)
            return f'"{column}" {sql_operator} {value}'
        
        # Fallback for unknown operators
        raise ValueError(f"Unsupported filter operator: {operator}")