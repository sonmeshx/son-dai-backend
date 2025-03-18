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

class TileConfig(BaseModel):
    """
    Configuration for a tile metric, directly embedded in the Tile model.
    Combines both table configuration and metric display configuration.
    """
    # Table configuration properties
    table_name: str
    product_name: Optional[str] = None  # Associated product name for reference and filtering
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
    
    # Metric configuration properties
    time_resolution: TimeResolution = TimeResolution.DAY
    format: str = "number"
    unit: str = ""
    options: Optional[Dict[str, Any]] = Field(default_factory=dict)
    
    model_config = {
        "populate_by_name": True,
        "extra": "ignore",
        "json_encoders": {
            datetime: lambda dt: dt.isoformat()
        }
    }

class Tile(Model):
    """A reusable tile that can be placed on multiple dashboards"""
    name: str
    description: Optional[str] = None
    config: Dict[str, Any]  # Store as Dict to avoid ODMFieldInfo serialization issues
    refresh_interval: Optional[int] = None  # Global refresh interval in seconds
    product_name: Optional[str] = None  # Associated product name for reference and filtering

    # Fields for derived tiles
    is_derived: bool = False  # Whether this tile is derived from another tile
    parent_tile_id: Optional[str] = None  # ID of the parent tile if this is a derived tile
    dimension_value: Optional[str] = None  # Specific value of the dimension this derived tile represents
    
    created_by: Optional[str] = None  # user ID
    created_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    organization_id: Optional[str] = None  # Organization this belongs to
    tags: Optional[List[str]] = Field(default_factory=list)  # Optional tags for categorization
    
    model_config = {
        "parse_doc_with_default_factories": True,
        "arbitrary_types_allowed": True
    }

class Dashboard(Model):
    """A dashboard containing multiple tiles in a linear layout"""
    name: str
    description: Optional[str] = None
    tile_ids: List[str] = Field(default_factory=list)  # List of tile IDs in order
    is_public: bool = False  # Whether the dashboard is publicly visible
    imageUrl: Optional[str] = None  # URL to a background image for the dashboard

    created_by: Optional[str] = None  # user ID
    created_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    organization_id: Optional[str] = None  # Organization this belongs to
    tags: Optional[List[str]] = Field(default_factory=list)  # Optional tags for categorization
    
    model_config = {
        "parse_doc_with_default_factories": True,
        "arbitrary_types_allowed": True
    }

class PopulatedTileData(BaseModel):
    """Data populated for a tile when rendering"""
    current_value: Optional[float] = None
    historical_value: Optional[float] = None
    change_percentage: Optional[float] = None  # Percentage change from historical to current
    quality_score: Optional[float] = None  # Quality score from validation table
    metadata: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None  # Error message if the tile failed to load
    last_refresh: datetime = Field(default_factory=lambda: datetime.now(UTC))
    
    model_config = {"populate_by_name": True}

class PopulatedDashboardTile(BaseModel):
    """Dashboard tile with populated data"""
    tile_id: str
    name: Optional[str] = "Unnamed Tile"  # Make name optional with default value
    product_name: Optional[str] = None  # Associated product name
    unit: str = ""  # Unit of measurement
    data: PopulatedTileData

class TimePeriod(str, Enum):
    """Time period for dashboard data"""
    DAY = "day"
    WEEK = "week"
    MONTH = "month"

class PopulatedDashboard(BaseModel):
    """Dashboard with populated tile data"""
    id: str
    name: str
    description: Optional[str] = None
    tile_ids: List[str] = []
    is_public: bool = False
    imageUrl: Optional[str] = None
    tiles: List[PopulatedDashboardTile] = []
    last_refresh: datetime = Field(default_factory=lambda: datetime.now(UTC))
    time_period: TimePeriod = TimePeriod.DAY
    start_date: datetime
    error: Optional[str] = None
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    organization_id: Optional[str] = None
    tags: Optional[List[str]] = None
    
    model_config = {"populate_by_name": True}

class DashboardWithTiles(BaseModel):
    """Dashboard with full tile details included"""
    id: str
    name: str
    description: Optional[str] = None
    imageUrl: Optional[str] = None  # URL to a background image for the dashboard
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