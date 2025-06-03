from datetime import datetime, timedelta, UTC, date
from typing import Optional, List, Dict, Any, Union, Tuple, Set
from models.dashboard_models import (
    TileConfig, TimeResolution, Tile, Dashboard, PopulatedDashboard, TileChartDataPoint, TileChartData,
    PopulatedTileData, PopulatedDashboardTile, ReferenceMetric, 
    ReferenceMetricType, ChangeDirection, ReferenceValue, Filter, FilterOperator, DateVisibility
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
            # Try to get from cache if enabled
            if use_cache and not refresh_cache:
                # Try to get from cache if enabled
                if isinstance(config, dict):
                    try:
                        from models.dashboard_models import TileConfig, Filter, FilterOperator
                        # Convert required fields to the expected format
                        time_resolution = config.get("time_resolution", "day")
                        aggregation = config.get("aggregation", "sum")
                        raw_filters = config.get("filters", {})
                        
                        # Convert raw filter values to Filter objects for TileConfig
                        converted_filters = {}
                        for key, filter_value in raw_filters.items():
                            if isinstance(filter_value, str):
                                # Convert string to Filter object
                                converted_filters[key] = Filter(
                                    operator=FilterOperator.EQUALS,
                                    value=filter_value
                                )
                            elif isinstance(filter_value, dict):
                                # Convert dict to Filter object
                                operator = filter_value.get("operator", "equals")
                                value = filter_value.get("value")
                                if isinstance(operator, str):
                                    # Map string operator to enum
                                    operator_mapping = {
                                        "equals": FilterOperator.EQUALS,
                                        "=": FilterOperator.EQUALS,
                                        "not_equals": FilterOperator.NOT_EQUALS,
                                        "!=": FilterOperator.NOT_EQUALS,
                                        "contains": FilterOperator.CONTAINS,
                                        "like": FilterOperator.CONTAINS,
                                        "in": FilterOperator.IN,
                                        "not_in": FilterOperator.NOT_IN,
                                    }
                                    operator_enum = operator_mapping.get(operator.lower(), FilterOperator.EQUALS)
                                else:
                                    operator_enum = operator
                                
                                converted_filters[key] = Filter(
                                    operator=operator_enum,
                                    value=value
                                )
                            elif hasattr(filter_value, 'operator') and hasattr(filter_value, 'value'):
                                # It's already a Filter object
                                converted_filters[key] = filter_value
                            else:
                                # Fallback: convert to string and create equals filter
                                converted_filters[key] = Filter(
                                    operator=FilterOperator.EQUALS,
                                    value=str(filter_value)
                                )
                        
                        # Create a minimal TileConfig for caching
                        tile_config = TileConfig(
                            table_name=config.get("table_name", ""),
                            value_column=config.get("value_column", ""),
                            date_column=config.get("date_column", ""),
                            aggregation=aggregation,
                            time_resolution=time_resolution,
                            filters=converted_filters,
                            product_name=config.get("product_name", ""),
                        )
                        
                        # Get from cache
                        cached_result = await metric_cache.get(tile_config, date)
                        if cached_result:
                            logger.debug(f"Cache hit for {tile_config.table_name} on {date}")
                            # Convert from (value, quality) to (value, quality, error)
                            value, quality = cached_result
                            return (value, quality, None)
                            
                    except Exception as cache_error:
                        # If we can't create a valid TileConfig for cache lookup, just skip cache and continue
                        logger.warning(f"Could not create TileConfig for cache lookup: {cache_error}. Skipping cache retrieval.")
            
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
                    try:
                        from models.dashboard_models import TileConfig, Filter, FilterOperator
                        
                        # Convert raw filter values to Filter objects for TileConfig
                        converted_filters = {}
                        for key, filter_value in filters.items():
                            if isinstance(filter_value, str):
                                # Convert string to Filter object
                                converted_filters[key] = Filter(
                                    operator=FilterOperator.EQUALS,
                                    value=filter_value
                                )
                            elif isinstance(filter_value, dict):
                                # Convert dict to Filter object
                                operator = filter_value.get("operator", "equals")
                                value = filter_value.get("value")
                                if isinstance(operator, str):
                                    # Map string operator to enum
                                    operator_mapping = {
                                        "equals": FilterOperator.EQUALS,
                                        "=": FilterOperator.EQUALS,
                                        "not_equals": FilterOperator.NOT_EQUALS,
                                        "!=": FilterOperator.NOT_EQUALS,
                                        "contains": FilterOperator.CONTAINS,
                                        "like": FilterOperator.CONTAINS,
                                        "in": FilterOperator.IN,
                                        "not_in": FilterOperator.NOT_IN,
                                    }
                                    operator_enum = operator_mapping.get(operator.lower(), FilterOperator.EQUALS)
                                else:
                                    operator_enum = operator
                                
                                converted_filters[key] = Filter(
                                    operator=operator_enum,
                                    value=value
                                )
                            elif hasattr(filter_value, 'operator') and hasattr(filter_value, 'value'):
                                # It's already a Filter object
                                converted_filters[key] = filter_value
                            else:
                                # Fallback: convert to string and create equals filter
                                converted_filters[key] = Filter(
                                    operator=FilterOperator.EQUALS,
                                    value=str(filter_value)
                                )
                        
                        # Create minimal TileConfig
                        tile_config = TileConfig(
                            table_name=table_name,
                            value_column=value_column,
                            date_column=date_column,
                            aggregation=aggregation,
                            time_resolution=time_resolution,
                            filters=converted_filters,
                            product_name=config.get("product_name", ""),
                        )
                        
                        # Store in cache - metric_cache.set expects a tuple of (value, quality)
                        await metric_cache.set(tile_config, date, (value, quality_score))
                        
                    except Exception as cache_error:
                        # If we can't create a valid TileConfig for caching, just log and continue
                        logger.warning(f"Could not create TileConfig for caching: {cache_error}. Skipping cache storage.")
                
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
        filters: Dict[str, Union[Filter, Dict[str, Any], str]]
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
        
        Args:
            dashboard: The dashboard to pre-populate
            tiles: List of tiles in the dashboard
            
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
        }

        # Store populated tiles for dashboard caching
        populated_tiles = []
        
        for tile in tiles:
            try:
                # Get the latest available date for this specific tile from Iceberg
                latest_date = await self._get_latest_date_for_tile(tile, hide_future=False)
                logger.info(f"Using latest available date {latest_date.isoformat()} for tile {tile.name} ({tile.id})")
                
                # Force refresh of the cache for this tile using the latest available date
                value, quality_score, error = await self.get_aggregated_value(
                    tile.config, 
                    latest_date, 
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
                            effective_date=latest_date
                        ),
                        change_direction=tile.change_direction,
                        metadata=tile.metadata.copy() if tile.metadata else {}
                    ))
                else:
                    # This is not an error, just missing data
                    stats["missing_data"] += 1
                    logger.info(f"No data available for tile {tile.name} ({tile.id}) on {latest_date}")
                    # Add tile with missing data
                    populated_tiles.append(PopulatedDashboardTile(
                        tile_id=str(tile.id),
                        name=tile.name,
                        data=PopulatedTileData(
                            error="No data available",
                            effective_date=latest_date
                        )
                    ))
                
                # Also pre-compute historical value based on the latest date
                historical_date = None
                # Get time_resolution from config as dictionary value
                time_resolution = tile.config.get("time_resolution", "day")
                
                if time_resolution == "day" or time_resolution == TimeResolution.DAY:
                    historical_date = latest_date - timedelta(days=1)
                elif time_resolution == "week" or time_resolution == TimeResolution.WEEK:
                    historical_date = latest_date - timedelta(days=7)
                elif time_resolution == "month" or time_resolution == TimeResolution.MONTH:
                    # Use the first day of the previous month
                    if latest_date.month == 1:
                        historical_date = latest_date.replace(year=latest_date.year-1, month=12, day=1)
                    else:
                        historical_date = latest_date.replace(month=latest_date.month-1, day=1)
                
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

    async def _get_latest_date_for_tile(self, tile: Tile, hide_future: bool = False) -> datetime:
        """
        Get the latest date available for a tile's data source.
        If hide_future is True, returns today's date.
        Otherwise returns the latest date in the data source.
        
        Args:
            tile: The tile to get the latest date for
            hide_future: Whether to hide future dates
            
        Returns:
            The latest date available in the data source
        """
        if hide_future:
            return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
            
        try:
            # Extract config values
            catalog = tile.config.get("catalog", "iceberg")
            db_schema = tile.config.get("db_schema", "foundation")
            table_name = tile.config.get("table_name")
            date_column = tile.config.get("date_column")
            
            if not all([table_name, date_column]):
                logger.error(f"Tile {tile.id} config missing required fields for date query")
                return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
            
            # Build the query to get the latest date
            query = f"""
            SELECT MAX(CAST(\"{date_column}\" AS DATE)) as max_date
            FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
            """
            
            # Execute the query
            success, results = await self.trino_runner.execute_query(query)
            
            if success and results and len(results) > 0:
                max_date = results[0].get('max_date')
                if max_date is not None:
                    # Handle different date formats from Trino
                    if isinstance(max_date, str):
                        try:
                            return datetime.fromisoformat(max_date.replace(' ', 'T')).replace(tzinfo=UTC)
                        except ValueError:
                            try:
                                return datetime.strptime(max_date, '%Y-%m-%d').replace(tzinfo=UTC)
                            except ValueError:
                                logger.warning(f"Could not parse date string: {max_date}")
                    elif isinstance(max_date, datetime):
                        return max_date.replace(tzinfo=UTC) if max_date.tzinfo is None else max_date
                    elif isinstance(max_date, date):
                        return datetime.combine(max_date, datetime.min.time(), tzinfo=UTC)
            
            # Fallback to yesterday if no date found
            return (datetime.now(UTC) - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            
        except Exception as e:
            logger.error(f"Error getting latest date for tile {tile.id}: {e}")
            # Fallback to yesterday
            return (datetime.now(UTC) - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

    async def get_populated_tile_data(
        self, 
        tile: Tile, 
        use_cache: bool = True, 
        refresh_cache: bool = False, 
        days_prediction: int = 10,
        hide_future: bool = False
    ) -> PopulatedDashboardTile:
        """Fetches the main value and calculates all reference metrics for a single tile."""
        tile_id_str = str(tile.id)
        logger.info(f"Populating single tile data for tile ID: {tile_id_str}")

        try:
            # Get the latest date for this tile
            final_date = await self._get_latest_date_for_tile(tile, hide_future)
            logger.info(f"Using latest date: {final_date.isoformat()} for tile {tile_id_str}")

            # Fetch Main Value
            value, quality_score, error = await self.get_aggregated_value(
                tile.config,
                final_date,
                use_cache=use_cache,
                refresh_cache=refresh_cache
            )

            # Calculate Reference Metrics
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
            
            # Construct PopulatedTileData
            populated_data = PopulatedTileData(
                value=value,
                quality_score=quality_score,
                reference_values=reference_values,
                error=error,
                effective_date=final_date,
                metadata={} 
            )

            # Construct PopulatedDashboardTile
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
            return PopulatedDashboardTile(
                tile_id=tile_id_str,
                name=tile.name if tile else "Unknown Tile",
                data=PopulatedTileData(error=error_msg)
            )

    def _build_filter_condition(self, column: str, filter_obj: Union[Dict[str, Any], str, Filter]) -> str:
        """
        Build a SQL filter condition from a filter object.
        
        Args:
            column: The column name to filter on
            filter_obj: The filter object containing operator and value, or a raw string value
            
        Returns:
            A SQL condition string
            
        Raises:
            ValueError: If the filter operator is not supported or values are invalid
        """
        try:
            # Handle different input types
            if isinstance(filter_obj, str):
                # If it's just a string, treat it as an equals filter
                operator = "="
                value = filter_obj
            elif hasattr(filter_obj, 'operator') and hasattr(filter_obj, 'value'):
                # It's a Filter object (Pydantic model)
                operator = filter_obj.operator
                value = filter_obj.value
                # Convert enum to string if needed
                if hasattr(operator, 'value'):
                    operator = operator.value
            elif isinstance(filter_obj, dict):
                # It's a dictionary
                operator = filter_obj.get("operator", "=")
                value = filter_obj.get("value")
            else:
                # Fallback: treat as equals filter with the object as value
                operator = "="
                value = str(filter_obj)
            
            # Validate operator
            if not isinstance(operator, str):
                raise ValueError(f"Invalid operator type: {type(operator)}")
            
            # Convert operator to lowercase for comparison and map enum values to SQL operators
            operator = operator.lower()
            
            # Map FilterOperator enum values to SQL operators
            operator_mapping = {
                "equals": "=",
                "not_equals": "!=", 
                "greater_than": ">",
                "greater_than_equals": ">=",
                "less_than": "<",
                "less_than_equals": "<=",
                "contains": "like",
                "not_contains": "not like",
                "in": "in",
                "not_in": "not in",
                "is_null": "is null",
                "is_not_null": "is not null",
                "starts_with": "like",
                "ends_with": "like"
            }
            
            # Map operator if it's an enum value
            if operator in operator_mapping:
                operator = operator_mapping[operator]
            
            # Validate operator against allowed values
            valid_operators = {
                "=", "!=", ">", ">=", "<", "<=", 
                "like", "not like", "in", "not in",
                "is null", "is not null"
            }
            if operator not in valid_operators:
                raise ValueError(f"Unsupported filter operator: {operator}")
            
            # Handle NULL checks
            if value is None:
                if operator not in ["is null", "is not null"]:
                    raise ValueError(f"NULL value can only be used with IS NULL or IS NOT NULL operators")
                return f'"{column}" IS NULL' if operator == "is null" else f'"{column}" IS NOT NULL'
            
            # Handle special LIKE patterns for starts_with and ends_with
            original_operator = None
            if hasattr(filter_obj, 'operator') and hasattr(filter_obj.operator, 'value'):
                original_operator = filter_obj.operator.value
            elif isinstance(filter_obj, dict):
                original_operator = filter_obj.get("operator", "").lower()
            
            if original_operator == "starts_with" and isinstance(value, str):
                value = f"{value}%"
            elif original_operator == "ends_with" and isinstance(value, str):
                value = f"%{value}"
            elif original_operator in ["contains", "not_contains"] and isinstance(value, str):
                value = f"%{value}%"
            
            # Handle different value types
            if isinstance(value, str):
                # Check string length limit (e.g., 1000 characters)
                if len(value) > 1000:
                    raise ValueError(f"String value exceeds maximum length of 1000 characters")
                # Escape single quotes
                escaped_value = value.replace("'", "''")
                value_str = f"'{escaped_value}'"
            elif isinstance(value, (int, float)):
                # For numeric values, try to convert to float first to handle both int and float
                try:
                    value_str = str(float(value))
                except (ValueError, TypeError):
                    # If conversion fails, treat as string
                    escaped_value = str(value).replace("'", "''")
                    value_str = f"'{escaped_value}'"
            elif isinstance(value, bool):
                value_str = str(value).lower()
            elif isinstance(value, list):
                # Check list size limit (e.g., 100 items)
                if len(value) > 100:
                    raise ValueError(f"List value exceeds maximum size of 100 items")
                
                # For IN/NOT IN operators, handle each value in the list
                if operator in ["in", "not in"]:
                    values = []
                    for v in value:
                        if isinstance(v, (int, float)):
                            try:
                                values.append(str(float(v)))
                            except (ValueError, TypeError):
                                values.append(f"'{str(v).replace("'", "''")}'")
                        elif isinstance(v, str):
                            # Check string length limit for each item
                            if len(v) > 1000:
                                raise ValueError(f"String value in list exceeds maximum length of 1000 characters")
                            values.append(f"'{str(v).replace("'", "''")}'")
                        elif isinstance(v, bool):
                            values.append(str(v).lower())
                        else:
                            values.append(f"'{str(v).replace("'", "''")}'")
                    values_str = ", ".join(values)
                    return f'"{column}" {"IN" if operator == "in" else "NOT IN"} ({values_str})'
                else:
                    # For non-IN operators with list, join with commas and treat as string
                    escaped_value = ", ".join(str(v).replace("'", "''") for v in value)
                    value_str = f"'{escaped_value}'"
            else:
                # For any other type, convert to string and escape
                escaped_value = str(value).replace("'", "''")
                value_str = f"'{escaped_value}'"
                
            # Build condition based on operator
            if operator == "=":
                return f'"{column}" = {value_str}'
            elif operator == "!=":
                return f'"{column}" != {value_str}'
            elif operator == ">":
                return f'"{column}" > {value_str}'
            elif operator == ">=":
                return f'"{column}" >= {value_str}'
            elif operator == "<":
                return f'"{column}" < {value_str}'
            elif operator == "<=":
                return f'"{column}" <= {value_str}'
            elif operator == "like":
                return f'"{column}" LIKE {value_str}'
            elif operator == "not like":
                return f'"{column}" NOT LIKE {value_str}'
            else:
                raise ValueError(f"Unsupported filter operator: {operator}")
                
        except Exception as e:
            logger.error(f"Error building filter condition for column {column}: {e}")
            raise ValueError(f"Error building filter condition: {str(e)}")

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
                    
                    # Extract config needed for query
                    catalog = config.get("catalog", "iceberg")
                    db_schema = config.get("db_schema", "foundation")
                    table_name = config.get("table_name")
                    date_column = config.get("date_column")
                    value_column = config.get("value_column")
                    filters = config.get("filters", {})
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
                            escaped_value = str(value).replace("'", "''")
                            filter_conditions.append(f"\"{key}\" = '{escaped_value}'")
                    filter_clause = " AND ".join(filter_conditions)

                    # Construct the query to get daily aggregates and average them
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

                except Exception as e:
                    logger.error(f"Error calculating moving average for tile {tile.id}, metric '{metric_name}': {e}", exc_info=True)
                    return_value = None

            elif metric_type == ReferenceMetricType.PREDICTION:
                pred_table = ref_metric.params.get("prediction_table_name")
                pred_date_col = ref_metric.params.get("prediction_date_column")
                pred_value_col = ref_metric.params.get("prediction_value_column")

                if not pred_table or not pred_date_col or not pred_value_col:
                    logger.warning(f"Tile {tile.id}, metric '{metric_name}': PREDICTION type missing required params at runtime.")
                    return None

                # Calculate prediction date: effective_date + 1 day 
                prediction_date = current_date + timedelta(days=1)
                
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
                    use_cache=False, # Disable cache for predictions
                    skip_quality=True 
                )

                if pred_error is None:
                    return_value = pred_value # Can be None if no prediction found
                else:
                    logger.error(f"Tile {tile.id}, metric '{metric_name}': Error fetching prediction: {pred_error}")
                    return_value = None

        except Exception as e:
            logger.error(f"Error calculating reference metric {metric_name} for tile {tile_id}: {e}", exc_info=True)
        
        return return_value

    async def populate_dashboard(
        self,
        dashboard: Dashboard,
        use_cache: bool = True,
        refresh_cache: bool = False,
        hide_future: bool = False
    ) -> PopulatedDashboard:
        """
        Populate dashboard data for a specific dashboard.
        Data is fetched based on each tile's individual configuration (time resolution).
        The dashboard shows the latest available data for each tile.
        
        Args:
            dashboard: The dashboard to populate
            use_cache: Whether to use cached data (default: True)
            refresh_cache: Whether to force refresh the cache (default: False)
            hide_future: Whether to hide future dates (default: False)
            
        Returns:
            PopulatedDashboard with all tile data
        """
        logger.info(f"Populating dashboard {dashboard.id} data. Use cache: {use_cache}, Refresh cache: {refresh_cache}, Hide future: {hide_future}")
        
        # Try to get from dashboard cache first
        if use_cache and not refresh_cache:
            dashboard_cache_key = f"dashboard:{dashboard.id}"
            cached_dashboard = await metric_cache.get_raw(dashboard_cache_key)
            if cached_dashboard:
                logger.debug(f"Cache hit for dashboard {dashboard.id}")
                return cached_dashboard
        
        # Get all tiles for this dashboard
        tiles = []
        for tile_id in dashboard.tile_ids:
            try:
                tile = await engine.find_one(Tile, Tile.id == ObjectId(tile_id))
                if tile:
                    tiles.append(tile)
            except Exception as e:
                logger.error(f"Error finding tile {tile_id}: {e}")
        
        # Get populated data for each tile
        populated_tiles = []
        for tile in tiles:
            try:
                populated_tile = await self.get_populated_tile_data(
                    tile,
                    use_cache=use_cache,
                    refresh_cache=refresh_cache,
                    hide_future=hide_future
                )
                populated_tiles.append(populated_tile)
            except Exception as e:
                logger.error(f"Error populating tile {tile.id}: {e}")
                # Add error tile to populated tiles
                populated_tiles.append(PopulatedDashboardTile(
                    tile_id=str(tile.id),
                    name=tile.name,
                    data=PopulatedTileData(error=str(e))
                ))
        
        # Create populated dashboard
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
            last_refresh=datetime.now(UTC),
            date_visibility=DateVisibility.HIDE_FUTURE if hide_future else DateVisibility.SHOW_ALL
        )
        
        # Cache the populated dashboard
        if use_cache:
            dashboard_cache_key = f"dashboard:{dashboard.id}"
            await metric_cache.set_raw(dashboard_cache_key, populated_dashboard)
            logger.debug(f"Cached dashboard {dashboard.id}")
        
        return populated_dashboard

    async def get_tile_chart_data(
        self,
        tile: Tile,
        days_historical: int = 30,
        days_prediction: int = 30,
        hide_future: bool = False
    ) -> TileChartData:
        """
        Get historical and prediction data for rendering a tile chart.
        
        Args:
            tile: The tile to get chart data for
            days_historical: Number of historical days to fetch
            days_prediction: Number of prediction days to fetch
            hide_future: Whether to hide future dates
            
        Returns:
            TileChartData with historical and prediction data points
        """
        try:
            # Get the latest available date for this tile
            latest_date = await self._get_latest_date_for_tile(tile, hide_future)
            logger.info(f"Getting chart data for tile {tile.id}, latest date: {latest_date.isoformat()}")
            
            # Calculate date range for historical data
            start_date = latest_date - timedelta(days=days_historical - 1)
            
            # Get historical data points in a single optimized query
            historical_data = await self._get_chart_data_range(tile.config, start_date, latest_date)
            
            # Get prediction data points if not hiding future
            prediction_data = []
            if not hide_future and days_prediction > 0:
                # Check if tile has prediction configuration
                prediction_table = None
                prediction_date_col = None
                prediction_value_col = None
                
                # Look for prediction configuration in reference metrics
                for ref_metric in tile.reference_metrics:
                    if ref_metric.type == ReferenceMetricType.PREDICTION:
                        prediction_table = ref_metric.params.get("prediction_table_name")
                        prediction_date_col = ref_metric.params.get("prediction_date_column")
                        prediction_value_col = ref_metric.params.get("prediction_value_column")
                        break
                
                if prediction_table and prediction_date_col and prediction_value_col:
                    # Get prediction data
                    pred_start_date = latest_date + timedelta(days=1)
                    pred_end_date = pred_start_date + timedelta(days=days_prediction - 1)
                    
                    pred_config = {
                        "table_name": prediction_table,
                        "date_column": prediction_date_col,
                        "value_column": prediction_value_col,
                        "time_resolution": "day",
                        "aggregation": "sum",
                        "catalog": tile.config.get("catalog", "iceberg"),
                        "db_schema": tile.config.get("db_schema", "foundation"),
                        "filters": {}
                    }
                    
                    # Get prediction data in a single query
                    prediction_data = await self._get_chart_data_range(pred_config, pred_start_date, pred_end_date)
            
            return TileChartData(
                data=historical_data,
                prediction=prediction_data
            )
            
        except Exception as e:
            logger.error(f"Error getting chart data for tile {tile.id}: {e}")
            return TileChartData(data=[], prediction=[])

    async def _get_chart_data_range(
        self,
        config: Dict[str, Any],
        start_date: datetime,
        end_date: datetime
    ) -> List[TileChartDataPoint]:
        """
        Get chart data for a date range in a single optimized query.
        
        Args:
            config: Tile configuration
            start_date: Start date for the range
            end_date: End date for the range
            
        Returns:
            List of TileChartDataPoint objects
        """
        try:
            # Extract config values
            catalog = config.get("catalog", "iceberg")
            db_schema = config.get("db_schema", "foundation")
            table_name = config.get("table_name")
            date_column = config.get("date_column")
            value_column = config.get("value_column")
            aggregation = config.get("aggregation", "sum")
            filters = config.get("filters", {})
            
            if not all([table_name, date_column, value_column]):
                logger.error(f"Missing required config fields for chart data query")
                return []
            
            # Build filter conditions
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
            
            # Build the optimized query to get daily aggregated values
            query = f"""
            SELECT 
                CAST(\"{date_column}\" AS DATE) as chart_date,
                CAST({aggregation}(\"{value_column}\") AS DOUBLE) as chart_value
            FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
            WHERE {filter_clause}
            GROUP BY CAST(\"{date_column}\" AS DATE)
            ORDER BY CAST(\"{date_column}\" AS DATE)
            """
            
            logger.debug(f"Executing chart data query:\n{query}")
            
            # Execute the query
            success, results = await self.trino_runner.execute_query(query)
            
            if not success:
                logger.error(f"Error executing chart data query: {results}")
                return []
            
            # Convert results to TileChartDataPoint objects
            chart_data = []
            results_by_date = {row['chart_date']: row['chart_value'] for row in results if row.get('chart_date')}
            
            # Fill in all dates in the range, including missing dates with None values
            current_date = start_date
            while current_date <= end_date:
                date_str = current_date.strftime('%Y-%m-%d')
                value = results_by_date.get(date_str)
                
                # Handle different date formats that might come back from Trino
                if value is None:
                    # Try different date formats
                    for result in results:
                        result_date = result.get('chart_date')
                        if result_date:
                            # Convert result_date to string for comparison
                            if isinstance(result_date, str):
                                result_date_str = result_date.split('T')[0] if 'T' in result_date else result_date
                            elif hasattr(result_date, 'strftime'):
                                result_date_str = result_date.strftime('%Y-%m-%d')
                            else:
                                result_date_str = str(result_date)
                            
                            if result_date_str == date_str:
                                value = result.get('chart_value')
                                break
                
                chart_data.append(TileChartDataPoint(
                    date=current_date.date(),
                    value=float(value) if value is not None else None
                ))
                
                current_date += timedelta(days=1)
            
            logger.debug(f"Generated {len(chart_data)} chart data points from {len(results)} query results")
            return chart_data
            
        except Exception as e:
            logger.error(f"Error getting chart data range: {e}")
            return []

    async def _get_latest_common_date(self, tiles: List[Tile], context_id: str = None) -> datetime:
        """
        Get the latest common date available across multiple tiles.
        For a single tile, this is equivalent to _get_latest_date_for_tile.
        
        Args:
            tiles: List of tiles to find common date for
            context_id: Optional context identifier for logging
            
        Returns:
            The latest common date available across all tiles
        """
        if not tiles:
            logger.warning(f"No tiles provided for latest common date calculation (context: {context_id})")
            return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        
        if len(tiles) == 1:
            # For a single tile, just get its latest date
            return await self._get_latest_date_for_tile(tiles[0], hide_future=False)
        
        # For multiple tiles, find the minimum of all latest dates
        latest_dates = []
        for tile in tiles:
            try:
                latest_date = await self._get_latest_date_for_tile(tile, hide_future=False)
                latest_dates.append(latest_date)
                logger.debug(f"Tile {tile.id} latest date: {latest_date.isoformat()}")
            except Exception as e:
                logger.error(f"Error getting latest date for tile {tile.id}: {e}")
                # Use yesterday as fallback for this tile
                fallback_date = (datetime.now(UTC) - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
                latest_dates.append(fallback_date)
        
        if not latest_dates:
            logger.warning(f"No valid dates found for tiles (context: {context_id})")
            return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        
        # Return the earliest (minimum) date to ensure data is available for all tiles
        common_date = min(latest_dates)
        logger.info(f"Latest common date for {len(tiles)} tiles: {common_date.isoformat()} (context: {context_id})")
        return common_date