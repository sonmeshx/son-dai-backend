from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from pydantic import BaseModel
from sqlmodel import JSON, Column, Field, Relationship, SQLModel

from src.models.common import PaginationInfo, TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_metrics_tile import MetricTile
    from src.models.sql_users import User


class Aggregation(str, Enum):
    """Type of aggregation to perform"""

    SUM = "SUM"
    AVG = "AVG"
    MIN = "MIN"
    MAX = "MAX"
    COUNT = "COUNT"


class TimeResolution(str, Enum):
    """Time resolution for metrics"""

    DAY = "DAY"
    WEEK = "WEEK"
    MONTH = "MONTH"


# Support different sources of metric data
class MetricSource(str, Enum):
    """Source of metric"""

    FOUNDATION_API = "FOUNDATION_API"
    WEBSOCKET = "WEBSOCKET"


class MetricType(str, Enum):
    # Past observation types
    PREVIOUS_DAY = "PREVIOUS_DAY"  # Yesterday
    PREVIOUS_WEEK = "PREVIOUS_WEEK"  # Same day last week
    PREVIOUS_MONTH = "PREVIOUS_MONTH"  # Same date last month

    # Moving average types
    MOVING_AVERAGE = "MOVING_AVERAGE"  # Simple moving average over N days

    # Target types
    TARGET = "TARGET"  # Static target value

    # Prediction type
    PREDICTION = "PREDICTION"  # Value from prediction table

    # Value type
    VALUE = "VALUE"  # current value of the data product

    REFERENCE = "REFERENCE"  # Reference value

    # Custom type
    CUSTOM = "CUSTOM"  # Custom query


class ChangeDirection(str, Enum):
    INCREASE = "INCREASE"
    DECREASE = "DECREASE"


class MovingAverageParams(BaseModel):
    """For MOVING_AVERAGE, params must contain `window_size` (int)."""

    window_size: int = Field(
        default=7,
        gt=0,
        description="Window size in DAYS for moving average. Must be greater than 0",
    )


class TargetParams(BaseModel):
    """For TARGET, params must contain `value` (float)."""

    value: float


class CustomParams(BaseModel):
    """For CUSTOM, params must contain `query` (str)."""

    query: str


class PredictionParams(BaseModel):
    """For PREDICTION, params must contain `prediction_table_name` (str),
    `prediction_date_column` (str), `prediction_value_column` (str),
    and optionally `days_ahead` (int, default 1).
    Optionally `metadata_table` (str) can be provided to fetch model."""

    prediction_table_name: str
    prediction_date_column: str
    prediction_value_column: str
    # days_ahead: Optional[int] = None
    metadata_table: str


class Hyperparameters(BaseModel):
    objective: str
    metric: str
    boostingType: str
    numLeaves: int
    maxDepth: int
    learningRate: float
    numIterations: int
    lambdaL1: float
    lambdaL2: float
    featureFraction: float
    baggingFraction: float
    baggingFreq: int
    verbosity: int
    seed: int


class PredictionMetadataTable(BaseModel):
    run_id: Optional[str] = None
    model_name: str
    model_type: Optional[str] = None
    version: str
    training_date: str
    target_column: str
    timestamp_column: str
    feature_columns: List[str]
    # TODO: this is wrong here. Should be a metrics class instead
    metrics: Dict[str, float]
    hyperparameters: Hyperparameters
    training_samples: int
    test_samples: int
    model_path: str
    metadata_path: str


class MetricBase(SQLModel):
    """Base metric model with common fields"""

    name: str  # Display name for the metric
    type: MetricType
    source: MetricSource = Field(
        default=MetricSource.FOUNDATION_API, description="Source of metric data"
    )
    refresh_interval: int

    sql_query_template: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))

    ############################
    change_direction: Optional[ChangeDirection] = None
    target_value: Optional[float] = None

    # Type-specific parameters
    params_prediction: Optional[PredictionParams] = Field(
        default=None, sa_column=Column(JSON)
    )
    params_target: Optional[TargetParams] = Field(default=None, sa_column=Column(JSON))
    params_moving_average: Optional[MovingAverageParams] = Field(
        default=None, sa_column=Column(JSON)
    )
    params_custom: Optional[CustomParams] = Field(default=None, sa_column=Column(JSON))
    # TODO: is this metric specific?
    prediction_metadata: Optional[PredictionMetadataTable] = Field(
        default=None, sa_column=Column(JSON)
    )

    aggregation: Optional[Aggregation] = None
    date_column: Optional[str] = None
    filters: Optional[Dict[str, str]] = Field(default=None, sa_column=Column(JSON))
    table_name: Optional[str] = None
    time_resolution: Optional[TimeResolution] = None
    unit: Optional[str] = None

    catalog: Optional[str] = None
    db_schema: Optional[str] = None
    value_column: Optional[str] = None
    quality_table_suffix: Optional[str] = None
    secondary_dimension: Optional[str] = None
    derived_values: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    format: Optional[float] = None


class Metric(MetricBase, TimestampMixin, table=True):
    """A metric to compare the main tile value against"""

    id: int = Field(primary_key=True)
    owner_id: int = Field(foreign_key="user.id")
    owner: "User" = Relationship(back_populates="metrics")
    tiles: List["MetricTile"] = Relationship(back_populates="metric")


class MetricPredictionMetadata(BaseModel):
    # TODO: stronger type
    metadata: Dict[str, Any]
    created_at: datetime


class MetricValue(BaseModel):
    name: str
    type: MetricType
    value: float
    date: Optional[datetime] = None


class MetricValueList(BaseModel):
    data: List[MetricValue]


# Pydantic models for API operations
class MetricCreate(MetricBase):
    """Model for creating a new metric"""

    owner_id: int = Field(..., gt=0, description="Owner ID must be a positive integer")


class MetricUpdate(MetricBase):
    """Model for updating a metric - all fields optional"""

    name: Optional[str] = Field(None, min_length=1, description="Metric name")
    type: Optional[MetricType] = None
    change_direction: Optional[ChangeDirection] = None
    target_value: Optional[float] = None
    refresh_interval: Optional[int] = Field(
        None, gt=0, description="Refresh interval must be positive"
    )

    # Type-specific parameters
    params_prediction: Optional[PredictionParams] = None
    params_target: Optional[TargetParams] = None
    params_moving_average: Optional[MovingAverageParams] = None
    params_custom: Optional[CustomParams] = None

    aggregation: Optional[str] = None
    date_column: Optional[str] = None
    filters: Optional[Dict[str, str]] = None
    table_name: Optional[str] = None
    time_resolution: Optional[str] = None
    unit: Optional[str] = None

    catalog: Optional[str] = None
    db_schema: Optional[str] = None
    value_column: Optional[str] = None
    quality_table_suffix: Optional[str] = None
    secondary_dimension: Optional[str] = None
    derived_values: Optional[List[str]] = None
    format: Optional[float] = None


class MetricResponse(MetricBase):
    """Model for metric response with relationships"""

    id: int
    owner_id: int
    # created_at: str
    # updated_at: str


class MetricList(SQLModel):
    """Model for listing metrics with pagination"""

    data: List[MetricResponse]
    pagination: PaginationInfo
