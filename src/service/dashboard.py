from datetime import datetime
from typing import Optional
from models.dashboard import MetricConfig, TimeResolution
from src.services.trino_runner import TrinoRunner

class DashboardService:
    def __init__(self, trino_runner: TrinoRunner):
        self.trino_runner = trino_runner

    async def get_aggregated_value(self, config: MetricConfig, date: datetime) -> Optional[float]:
        """Get aggregated value for a tile configuration at a specific date"""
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
                print(f"Error executing query: {result}")
                return None
                
            if not result or not result[0]:
                return None
                
            return float(result[0]['value'])
        except Exception as e:
            print(f"Error executing query: {e}")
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