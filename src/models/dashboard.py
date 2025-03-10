from typing import List, Optional, Dict, Any
from odmantic import Model, Field, Reference
from datetime import datetime, UTC
from pydantic import BaseModel
from enum import Enum

class AggregationType(str, Enum):
    """Supported aggregation types"""
    SUM = "sum"
    AVERAGE = "average"
    MIN = "min"
    MAX = "max"

class TimeResolution(str, Enum):
    """Supported time resolutions"""
    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class LayoutType(str, Enum):
    """Supported layout types for dashboards"""
    LINEAR = "LINEAR"
    GRID = "GRID"    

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

class MetricConfig(Model):
    """Configuration for metric tiles"""
    table_config: IcebergTableConfig = Reference()
    time_resolution: TimeResolution = TimeResolution.DAY
    format: str = "number"
    unit: str = ""
    options: Optional[Dict[str, Any]] = Field(default_factory=dict)

class DashboardTile(Model):
    """Represents a tile in a dashboard with its order"""
    tile_id: str
    order: int  # Position in the sequence (0-based)

class Tile(Model):
    """A reusable tile that can be placed on multiple dashboards"""
    name: str
    description: Optional[str] = None
    config: MetricConfig = Reference()
    refresh_interval: Optional[int] = None  # Global refresh interval in seconds

    created_by: Optional[str] = None  # user ID
    created_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    organization_id: Optional[str]  # Organization this belongs to
    tags: Optional[List[str]] = Field(default_factory=list)  # Optional tags for categorization

class Dashboard(Model):
    """A dashboard containing multiple tiles in a linear layout"""
    name: str
    description: Optional[str] = None
    tile_ids: List[str] = []  # List of tile IDs in order
    is_public: bool = False  # Whether the dashboard is publicly visible
    layout_type: LayoutType = LayoutType.LINEAR

    created_by: Optional[str] = None  # user ID
    created_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    organization_id: Optional[str]  # Organization this belongs to
    tags: Optional[List[str]] = Field(default_factory=list)  # Optional tags for categorization


class PopulatedTileData(Model):
    """Data populated for a tile when rendering"""
    current_value: float
    historical_value: Optional[float] = None
    change_percentage: Optional[float] = None  # Percentage change from historical to current
    quality_score: Optional[float] = None  # Quality score from validation table
    metadata: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    last_refresh: datetime = Field(default_factory=lambda: datetime.now(UTC))

class PopulatedDashboardTile(Model):
    """Dashboard tile with populated data"""
    tile_id: str
    data: PopulatedTileData = Reference()

class TimePeriod(str, Enum):
    """Supported time periods for dashboard data"""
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
    layout_type: LayoutType = LayoutType.LINEAR
    tiles: List[Tile] = []
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "Sales Dashboard",
                    "description": "Overview of sales metrics",
                    "layout_type": "LINEAR",
                    "tiles": []
                }
            ]
        }
    } 