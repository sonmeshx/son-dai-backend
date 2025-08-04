from typing import List, Optional, Dict, Any, Union
from odmantic import Model, Field, Reference
from datetime import datetime, UTC
from pydantic import BaseModel, field_serializer, computed_field
from enum import Enum
from bson import ObjectId
from datetime import date # Import date if not already there

# Forward reference for PopulatedDashboardTile
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .dashboard_models import PopulatedDashboardTile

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

class ChangeDirection(str, Enum):
    """Direction of change for metrics"""
    POSITIVE = "positive"  # Higher values are better (e.g., sales)
    NEGATIVE = "negative"  # Lower values are better (e.g., incidents)
    NEUTRAL = "neutral"    # Direction doesn't matter

class ReferenceMetricType(str, Enum):
    # Past observation types
    PREVIOUS_DAY = "previous_day"           # Yesterday
    PREVIOUS_WEEK = "previous_week"         # Same day last week
    PREVIOUS_MONTH = "previous_month"       # Same date last month
    
    # Moving average types
    MOVING_AVERAGE = "moving_average"       # Simple moving average over N days
    
    # Target types
    TARGET = "target"                       # Static target value

    # Prediction type
    PREDICTION = "prediction"               # Value from prediction table

class ReferenceMetric(BaseModel):
    """A reference metric to compare the main tile value against"""
    type: ReferenceMetricType
    name: str  # Display name for the reference metric
    params: Dict[str, Any] = {} # Field(default_factory=dict)
    # For MOVING_AVERAGE, params must contain `window_size` (int).
    # For TARGET, params must contain `value` (float).
    # For PREDICTION, params must contain `prediction_table_name` (str),
    #   `prediction_date_column` (str), `prediction_value_column` (str),
    #   and optionally `days_ahead` (int, default 1).
    #   Optionally `metadata_table` (str) can be provided to fetch model metadata.
    

    # TODO: Add validation (model_validator) to ensure correct params are present for type.

class ReferenceValue(BaseModel):
    """An actual reference value with comparison data"""
    name: str # Name of the reference metric (e.g., "Yesterday", "Target 90%")
    type: Optional[ReferenceMetricType] = None # Type of the reference metric
    value: Optional[float] = None  # The reference value
    
    model_config = {
        "populate_by_name": True,
    }

class FilterOperator(str, Enum):
    """Operators available for filtering data"""
    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    GREATER_THAN = "greater_than"
    GREATER_THAN_EQUALS = "greater_than_equals"
    LESS_THAN = "less_than"
    LESS_THAN_EQUALS = "less_than_equals"
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    IN = "in"
    NOT_IN = "not_in"
    IS_NULL = "is_null"
    IS_NOT_NULL = "is_not_null"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"

class Filter(BaseModel):
    """Filter configuration for a tile metric"""
    operator: FilterOperator = FilterOperator.EQUALS
    value: Any
    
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
    glow_metric: Optional[ReferenceMetricType] = None  # Reference metric type to use for tile background color
    filters: Dict[str, Any] = {}  # Additional filters for the query
    
    # Field for derived tiles functionality
    secondary_dimension: Optional[str] = None  # Secondary dimension to group by (for derived tiles)
    derived_values: List[str] = []  # Values of secondary dimension to create derived tiles for
    
    # Metric configuration properties
    time_resolution: TimeResolution = TimeResolution.DAY
    format: str = "number"
    unit: str = ""
    change_direction: ChangeDirection = ChangeDirection.POSITIVE  # Whether higher values are better or worse
    options: Optional[Dict[str, Any]] = {}
    
    model_config = {
        "populate_by_name": True,
        "extra": "ignore",
    }
    

class Tile(Model):
    """A reusable tile that can be placed on multiple dashboards"""
    name: str
    description: Optional[str] = None
    config: Dict[str, Any]  # Store as Dict to serialization issues
    refresh_interval: Optional[int] = None  # Global refresh interval in seconds
    product_name: Optional[str] = None  # Associated product name for reference and filtering
    reference_metrics: List[ReferenceMetric] = [] # Field(default_factory=list)  # Reference metrics are now defined directly on the tile
    change_direction: ChangeDirection = ChangeDirection.POSITIVE  # Whether higher values are better or worse
    glow_metric: Optional[ReferenceMetricType] = None  # Reference metric type to use for tile background color 

    # Fields for derived tiles
    is_derived: bool = False  # Whether this tile is derived from another tile
    parent_tile_id: Optional[str] = None  # ID of the parent tile if this is a derived tile
    dimension_value: Optional[str] = None  # Specific value of the dimension this derived tile represents
    
    created_by: Optional[str] = None  # user ID
    metadata: Dict[str, Any] = {} # Field(default_factory=dict)  # Custom metadata (owner, team, notes, etc.)
    created_at: Optional[datetime] = None # Field(default_factory=lambda: datetime.now(UTC))
    updated_at: Optional[datetime] = None # Field(default_factory=lambda: datetime.now(UTC))
    organization_id: Optional[str] = None  # Organization this belongs to
    tags: Optional[List[str]] = [] # Field(default_factory=list)  # Optional tags for categorization
    
    model_config = {
        "parse_doc_with_default_factories": True,
        "arbitrary_types_allowed": True,
    }

class Dashboard(Model):
    """A dashboard containing multiple tiles in a linear layout"""
    name: str
    description: Optional[str] = None
    tile_ids: List[str] = []  # List of tile IDs in order
    is_public: bool = False  # Whether the dashboard is publicly visible
    imageUrl: Optional[str] = None  # URL to a background image for the dashboard
    
    # New fields for enhanced dashboard features
    thumbnail_url: Optional[str] = None  # Thumbnail image URL for dashboard card
    color: Optional[str] = None  # Hex color code for dashboard card
    manual_order: Optional[int] = None  # For manual ordering of dashboards

    created_by: Optional[str] = None  # user ID
    metadata: Dict[str, Any] = Field(default_factory=dict)  # Custom metadata (owner, team, notes, etc.)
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
    value: Optional[float] = None
    quality_score: Optional[float] = None  # Quality score from validation table
    metadata: Dict[str, Any] = {}
    error: Optional[str] = None  # Error message if the tile failed to load
    effective_date: Optional[datetime] = None # Date for which the value was fetched
    reference_values: List[ReferenceValue] = []  # Reference values and change percentages
    glow_metric: Optional[ReferenceMetricType] = None  # Reference metric type to use for tile background color
    
    model_config = {
        "populate_by_name": True,
        "json_encoders": {
            datetime: lambda dt: dt.isoformat() if dt else None
        }
    }

class PopulatedDashboardTile(BaseModel):
    """Dashboard tile with populated data"""
    tile_id: str
    name: Optional[str] = "Unnamed Tile"  # Make name optional with default value
    product_name: Optional[str] = None  # Associated product name
    unit: str = ""  # Unit of measurement
    data: PopulatedTileData
    change_direction: ChangeDirection = ChangeDirection.POSITIVE
    metadata: Dict[str, Any] = {} # Field(default_factory=dict)  # Custom metadata (owner, team, notes, etc.)
    
    model_config = {
        "populate_by_name": True,
    }

class TimePeriod(str, Enum):
    """Time period for dashboard data"""
    DAY = "day"
    WEEK = "week"
    MONTH = "month"

class DateVisibility(str, Enum):
    """Controls whether future dates are shown in the dashboard"""
    SHOW_ALL = "show_all"
    HIDE_FUTURE = "hide_future"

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
    error: Optional[str] = None
    created_by: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    organization_id: Optional[str] = None
    tags: Optional[List[str]] = None
    date_visibility: DateVisibility = DateVisibility.SHOW_ALL  # New field with default value

    @computed_field
    @property
    def effective_date(self) -> Optional[datetime]:
        """The latest effective_date among all tiles in the dashboard."""
        latest_date: Optional[datetime] = None
        for tile in self.tiles:
            if tile.data and tile.data.effective_date:
                if latest_date is None or tile.data.effective_date > latest_date:
                    latest_date = tile.data.effective_date
        return latest_date
    
    model_config = {
        "populate_by_name": True,
        "json_encoders": {
            datetime: lambda v: v.isoformat() if isinstance(v, datetime) else None,
            ReferenceMetricType: lambda t: t.value if hasattr(t, 'value') else str(t)
        },
        "arbitrary_types_allowed": True
    }

class DashboardWithTiles(BaseModel):
    """Dashboard with embedded tile details"""
    id: str
    name: str
    description: Optional[str] = None
    imageUrl: Optional[str] = None
    tiles: List[Tile] = []
    organization_id: Optional[str] = None
    metadata: Dict[str, Any] = {} #Field(default_factory=dict)
    

class TileChartDataPoint(BaseModel):
    # Using date type for cleaner charting on the frontend potentially
    # Pydantic/FastAPI will serialize this to "YYYY-MM-DD" string
    date: date
    value: Optional[float]

class TileChartData(BaseModel):
    """Data structure for tile chart visualization"""
    data: List[TileChartDataPoint] = []
    prediction: List[TileChartDataPoint] = []

    model_config = {
        "populate_by_name": True,
    }    