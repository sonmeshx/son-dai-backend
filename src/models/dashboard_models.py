from typing import List, Optional, Dict, Any, Union
from odmantic import Model, Field, Reference
from datetime import datetime, UTC
from pydantic import BaseModel, field_serializer
from enum import Enum
from bson import ObjectId
import json
from odmantic.field import ODMFieldInfo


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

class ReferenceMetricType(str, Enum):
    # Past observation types
    PREVIOUS_DAY = "previous_day"           # Yesterday
    PREVIOUS_WEEK = "previous_week"         # Same day last week
    PREVIOUS_MONTH = "previous_month"       # Same date last month
    
    # Moving average types
    MOVING_AVERAGE = "moving_average"       # Simple moving average over N days
    
    # Target types
    TARGET = "target"                       # Static target value

class ReferenceMetric(BaseModel):
    """A reference metric to compare the main tile value against"""
    type: ReferenceMetricType
    name: str  # Display name for the reference metric
    value: Optional[float] = None  # Precomputed value (for targets)
    params: Dict[str, Any] = {Field(default_factory=dict)}
    # For moving_average, params should contain window_size (int)

class ReferenceValue(BaseModel):
    """An actual reference value with comparison data"""
    value: Optional[float] = None  # The reference value
    change_percentage: Optional[float] = None  # Percentage change compared to current value
    quality_score: Optional[float] = None  # Quality score if applicable
    
    model_config = {
        "populate_by_name": True,
    }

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
    }
    

class Tile(Model):
    """A reusable tile that can be placed on multiple dashboards"""
    name: str
    description: Optional[str] = None
    config: Dict[str, Any]  # Store as Dict to avoid ODMFieldInfo serialization issues
    refresh_interval: Optional[int] = None  # Global refresh interval in seconds
    product_name: Optional[str] = None  # Associated product name for reference and filtering
    supported_reference_metrics: List[ReferenceMetricType] = Field(default_factory=list)  # Types of reference metrics this tile supports
    reference_metrics: List[ReferenceMetric] = Field(default_factory=list)  # Per-tile reference metrics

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
        "arbitrary_types_allowed": True,
    }

class Dashboard(Model):
    """A dashboard containing multiple tiles in a linear layout"""
    name: str
    description: Optional[str] = None
    tile_ids: List[str] = Field(default_factory=list)  # List of tile IDs in order
    reference_metrics: List[ReferenceMetric] = Field(default_factory=list)  # List of reference metrics for tiles in this dashboard
    is_public: bool = False  # Whether the dashboard is publicly visible
    imageUrl: Optional[str] = None  # URL to a background image for the dashboard

    created_by: Optional[str] = None  # user ID
    created_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: Optional[datetime] = Field(default_factory=lambda: datetime.now(UTC))
    organization_id: Optional[str] = None  # Organization this belongs to
    tags: Optional[List[str]] = Field(default_factory=list)  # Optional tags for categorization
    
    model_config = {
        "parse_doc_with_default_factories": True,
        "arbitrary_types_allowed": True,
    }

class PopulatedTileData(BaseModel):
    """Data populated for a tile when rendering"""
    current_value: Optional[float] = None
    quality_score: Optional[float] = None  # Quality score from validation table
    metadata: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None  # Error message if the tile failed to load
    last_refresh: datetime = Field(default_factory=lambda: datetime.now(UTC))
    reference_values: Dict[str, ReferenceValue] = Field(default_factory=dict)  # Changed to store value and change percentage together
    
    model_config = {
        "populate_by_name": True,
    }
    
    @field_serializer('last_refresh')
    def serialize_datetime(self, dt: datetime, _info):
        return dt.isoformat() if dt else None

class PopulatedDashboardTile(BaseModel):
    """Dashboard tile with populated data"""
    tile_id: str
    name: Optional[str] = "Unnamed Tile"  # Make name optional with default value
    product_name: Optional[str] = None  # Associated product name
    unit: str = ""  # Unit of measurement
    data: PopulatedTileData
    supported_reference_metrics: List[ReferenceMetricType] = []  # Types of reference metrics this tile supports
    
    @field_serializer('supported_reference_metrics')
    def serialize_supported_reference_metrics(self, metrics, _info):
        # Convert enum values to strings for serialization
        if metrics is None:
            return []
        return [metric.value if hasattr(metric, 'value') else str(metric) for metric in metrics]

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
    tiles: List["PopulatedDashboardTile"] = []
    last_refresh: datetime = Field(default_factory=lambda: datetime.now(UTC))
    time_period: TimePeriod = TimePeriod.DAY
    start_date: datetime = Field(default_factory=lambda: datetime.now(UTC))
    error: Optional[str] = None
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    organization_id: Optional[str] = None
    tags: Optional[List[str]] = None
    reference_metrics: List[ReferenceMetric] = Field(default_factory=list)
    
    @field_serializer('last_refresh', 'start_date', 'created_at', 'updated_at')
    def serialize_datetime(self, dt: Optional[datetime], _info):
        return dt.isoformat() if dt else None
        
    @field_serializer('reference_metrics')
    def serialize_reference_metrics(self, metrics: List[ReferenceMetric], _info):
        # Convert metrics to serializable format
        if not metrics:
            return []
        return [
            {
                "type": metric.type.value if hasattr(metric.type, "value") else str(metric.type),
                "name": metric.name,
                "value": metric.value,
                "params": metric.params
            }
            for metric in metrics
        ]

class DashboardWithTiles(BaseModel):
    """Dashboard with embedded tile details"""
    id: str
    name: str
    description: Optional[str] = None
    imageUrl: Optional[str] = None
    tiles: List[Tile] = []
    