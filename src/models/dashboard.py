from typing import List, Optional, Dict, Any
from odmantic import Model, Field, Reference
from datetime import datetime, UTC
from pydantic import BaseModel
from enum import Enum

class AggregationType(str, Enum):
    """Type of aggregation to perform"""
    SUM = "sum"
    AVG = "avg"
    MIN = "min"
    MAX = "max"
    COUNT = "count"

class TimeResolution(str, Enum):
    """Time resolution for metrics"""
    DAY = "day"
    WEEK = "week"
    MONTH = "month"

class IcebergTableConfig(Model):
    """Base configuration for Iceberg table tiles"""
    table_name: str
    catalog: str = "iceberg"  # Trino catalog name
    db_schema: str = "foundation"   # Schema name in the catalog
    date_column: str
    value_column: str
    quality_table_suffix: str = "_validations"  # Suffix for quality table (e.g. _global_weather_validations)
    aggregation: AggregationType
    filters: Dict[str, Any] = Field(default_factory=dict)  # Additional filters for the query
    # Field for derived tiles functionality
    secondary_dimension: Optional[str] = None  # Secondary dimension to group by (for derived tiles)
    derived_values: List[str] = Field(default_factory=list)  # Values of secondary dimension to create derived tiles for
    
    model_config = {"parse_doc_with_default_factories": True}

class MetricConfig(Model):
    """Configuration for metric tiles"""
    table_config: IcebergTableConfig = Reference()
    time_resolution: TimeResolution = TimeResolution.DAY
    format: str = "number"
    unit: str = ""
    options: Optional[Dict[str, Any]] = Field(default_factory=dict)
    
    model_config = {"parse_doc_with_default_factories": True}

class Tile(Model):
    """A reusable tile that can be placed on multiple dashboards"""
    name: str
    description: Optional[str] = None
    config: MetricConfig = Reference()
    refresh_interval: Optional[int] = None  # Global refresh interval in seconds

    # Fields for derived tiles
    is_derived: bool = False  # Whether this tile is derived from another tile
    parent_tile_id: Optional[str] = None  # ID of the parent tile if this is a derived tile
    dimension_value: Optional[str] = None  # Specific value of the dimension this derived tile represents
    
    created_by: Optional[str] = None  # user ID
    created_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    organization_id: Optional[str]  # Organization this belongs to
    tags: Optional[List[str]] = Field(default_factory=list)  # Optional tags for categorization
    
    model_config = {"parse_doc_with_default_factories": True}

class Dashboard(Model):
    """A dashboard containing multiple tiles in a linear layout"""
    name: str
    description: Optional[str] = None
    tile_ids: List[str] = []  # List of tile IDs in order
    is_public: bool = False  # Whether the dashboard is publicly visible

    created_by: Optional[str] = None  # user ID
    created_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    organization_id: Optional[str]  # Organization this belongs to
    tags: Optional[List[str]] = Field(default_factory=list)  # Optional tags for categorization

class PopulatedTileData(Model):
    """Data populated for a tile when rendering"""
    current_value: Optional[float] = None
    historical_value: Optional[float] = None
    change_percentage: Optional[float] = None  # Percentage change from historical to current
    quality_score: Optional[float] = None  # Quality score from validation table
    metadata: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    last_refresh: datetime = Field(default_factory=lambda: datetime.now(UTC))
    
    model_config = {"parse_doc_with_default_factories": True}

class PopulatedDashboardTile(Model):
    """Dashboard tile with populated data"""
    tile_id: str
    data: PopulatedTileData = Reference()

class TimePeriod(str, Enum):
    """Time period for dashboard data"""
    DAY = "day"
    WEEK = "week"
    MONTH = "month"

class PopulatedDashboard(Dashboard):
    """Dashboard with populated tile data"""
    tiles: List[PopulatedDashboardTile] = []
    last_refresh: datetime = Field(default_factory=lambda: datetime.now(UTC))
    time_period: TimePeriod = TimePeriod.DAY
    start_date: datetime
    error: Optional[str] = None

class DashboardWithTiles(BaseModel):
    """Dashboard with full tile details included"""
    id: str
    name: str
    description: Optional[str] = None
    tiles: List[Tile] = []
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "Sales Dashboard",
                    "description": "Overview of sales metrics",
                    "tiles": []
                }
            ]
        }
    } 