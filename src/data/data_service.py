import logging
from datetime import UTC, date, datetime, timedelta

logger = logging.getLogger(__name__)


class DataService:

    async def _execute_query(self, query: str) -> Any:
        # Execute the query
        task_id = await self.foundation.execute_query_async(query)
        results = await self.foundation.get_query_result(task_id)
        return results
        
    # TODO: rename: get_latest_date_for_product
    async def _get_latest_date_for_tile(
        self,
        catalog: str,
        db_schema: str,  # iceberg
        table_name: str,  # foundation
        date_column: str,
        hide_future: bool = False,
    ) -> datetime:
        """
        Get the latest date available for a tile's data source.
        If hide_future is True, returns the latest date that is <= today.
        Otherwise returns the latest date in the data source.

        Args:
            tile: The tile to get the latest date for
            hide_future: Whether to hide future dates

        Returns:
            The latest date available in the data source
        """
        try:
            if not all([table_name, date_column]):
                # TODO: throw error?
                logger.error(
                    f"Missing required fields for date query: {table_name}, {date_column}"
                )
                return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)

            # Build the query to get the latest date
            # TODO use a better query builder
            if hide_future:
                # When hiding future dates, get the latest date that is <= today
                today_str = datetime.now(UTC).strftime("%Y-%m-%d")
                query = f"""
                    SELECT MAX(CAST(\"{date_column}\" AS DATE)) as max_date
                    FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
                    WHERE CAST(\"{date_column}\" AS DATE) <= DATE '{today_str}'
                    """
            else:
                # When showing all dates, get the absolute latest date
                query = f"""
                    SELECT MAX(CAST(\"{date_column}\" AS DATE)) as max_date
                    FROM \"{catalog}\".\"{db_schema}\".\"{table_name}\"
                    """

            # Execute the query
            results = await self._execute_query(query)

            if results and len(results) > 0:
                max_date = results[0].get("max_date")
                if max_date is not None:
                    # Handle different date formats from Trino
                    if isinstance(max_date, str):
                        try:
                            return datetime.fromisoformat(
                                max_date.replace(" ", "T")
                            ).replace(tzinfo=UTC)
                        except ValueError:
                            try:
                                return datetime.strptime(max_date, "%Y-%m-%d").replace(
                                    tzinfo=UTC
                                )
                            except ValueError:
                                logger.warning(f"Could not parse date string: {max_date}")
                    elif isinstance(max_date, datetime):
                        return (
                            max_date.replace(tzinfo=UTC)
                            if max_date.tzinfo is None
                            else max_date
                        )
                    elif isinstance(max_date, date):
                        return datetime.combine(max_date, datetime.min.time(), tzinfo=UTC)

            # Fallback to yesterday if no date found
            return (datetime.now(UTC) - timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )

        except Exception as e:
            logger.error(f"Error getting latest date: {e}")
            # Fallback to yesterday
            return (datetime.now(UTC) - timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )




    async def _calculate_single_reference_metric(self,  ref_metric: ReferenceMetric, config: Dict[str, Any], current_date: datetime, current_value: Optional[float]) -> Optional[float]:
        """
        Calculate a single reference metric value defined on a tile.
        
        Args:
            ref_metric: The reference metric configuration
            config: The configuration
            current_date: The current date (effective_date for the main metric)
            current_value: The current value of the metric (not used currently, but passed in)
            
        Returns:
            The calculated reference value or None if it couldn't be calculated
        """
        metric_type = ref_metric.type
        metric_name = ref_metric.name
        # --- ADD TRACING LOG --- 
        logger.info(f"TRACE: _calculate_single_reference_metric called - metric '{metric_name}', type '{metric_type}', date '{current_date.isoformat()}'")
        # --- END TRACING LOG ---
        return_value = None # Default return value
        
        try:
            if metric_type == ReferenceMetricType.TARGET:
                target_val = ref_metric.params.get("value") 
                if target_val is not None:
                    try:
                        return_value = float(target_val)
                    except (ValueError, TypeError):
                        logger.warning(f"Invalid target value... Metric {metric_name}")
                else:
                    logger.warning(f"Target metric defined but no value... Metric {metric_name}")
            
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
                        logger.warning(f"Invalid window_size {window_size} for moving average. Must be > 0.")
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
                        logger.error(f"Config missing required fields for moving average query.")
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
                    logger.debug(f"Executing Moving Average query:\n{query}")

                    success, results = await self._execute_query(query)

                    if success and results and len(results) > 0:
                        moving_avg = results[0].get('moving_average')
                        if moving_avg is not None:
                            logger.debug(f"Moving average ({window_size} days) = {moving_avg}")
                            return_value = float(moving_avg)
                        else:
                            logger.warning(f"Moving average query returned NULL.")
                    elif not success:
                        logger.error(f"Moving average query failed. Error: {results}")
                    else:
                        logger.warning(f"Moving average query returned no results.")

                except Exception as e:
                    logger.error(f"Error calculating moving average, metric '{metric_name}': {e}", exc_info=True)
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
                    logger.error(f"metric '{metric_name}': Error fetching prediction: {pred_error}")
                    return_value = None

        except Exception as e:
            logger.error(f"Error calculating reference metric {metric_name}: {e}", exc_info=True)
        
        return return_value


    async def get_populated_tile_data(
        self, 
        tile: Tile, 
        use_cache: bool = True, 
        refresh_cache: bool = False, 
        days_prediction: int = 10,
        hide_future: bool = False
    ) -> PopulatedDashboardTile:
        """Fetches the main value and calculates all reference metrics for a single product."""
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
            prediction_metadata = None
            for ref_metric in tile.reference_metrics:
                ref_value = await self._calculate_single_reference_metric(
                    tile, ref_metric, tile.config, final_date, value
                )
                reference_values.append(ReferenceValue(
                    name=ref_metric.name,
                    type=ref_metric.type,
                    value=ref_value, 
                ))

                # Fetch metadata if this is a prediction metric with metadata_table
                if ref_metric.type == ReferenceMetricType.PREDICTION:
                    metadata_table = ref_metric.params.get("metadata_table")
                    prediction_value_col = ref_metric.params.get("prediction_value_column")
                    if metadata_table and prediction_value_col:
                        try:
                            # Query to get the latest metadata record for the prediction value column
                            metadata_query = f"""
                            SELECT metadata, created_at
                            FROM "{self.trino_runner._get_connection().catalog}"."{self.trino_runner._get_connection().schema}"."{metadata_table}"
                            WHERE metadata LIKE '%"target_column": "{prediction_value_col}"%'
                            ORDER BY created_at DESC
                            LIMIT 1
                            """
                            
                            success, metadata_results = await self._execute_query(metadata_query)
                            
                            if success and metadata_results and len(metadata_results) > 0:
                                prediction_metadata = {
                                    "metadata": metadata_results[0].get("metadata"),
                                    "created_at": metadata_results[0].get("created_at")
                                }
                        except Exception as e:
                            logger.error(f"Error fetching prediction metadata: {e}")
            
            # Construct PopulatedTileData
            populated_data = PopulatedTileData(
                value=value,
                quality_score=quality_score,
                reference_values=reference_values,
                error=error,
                effective_date=final_date,
                metadata={"prediction_metadata": prediction_metadata} if prediction_metadata else {},
                glow_metric=tile.glow_metric or tile.config.get("glow_metric")
            )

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
            
            results = await self._execute_query(query)
        
            
            if not success:
                logger.error(f"Error executing value query: {results}")
                return []
                
            # Log the results for debugging
            logger.debug(f"Query results for {table_name}: {results}")
                
            return results