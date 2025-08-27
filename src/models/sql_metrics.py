from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Dict, List, Optional

from pydantic import BaseModel, field_serializer
from sqlmodel import JSON, Column, Field, Relationship, SQLModel

from utils.utils import serialize_datetime

if TYPE_CHECKING:
    from models.sql_tiles import Tile
    from models.sql_users import User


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

    # Custom type
    CUSTOM = "CUSTOM"  # Custom query


class MovingAverageParams(BaseModel):
    """For MOVING_AVERAGE, params must contain `window_size` (int)."""

    window_size: int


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
    days_ahead: Optional[int] = None
    metadata_table: Optional[str] = None


class ChangeDirection(str, Enum):
    INCREASE = "INCREASE"
    DECREASE = "DECREASE"


class MetricBase(SQLModel):
    """A metric to compare the main tile value against"""

    name: str  # Display name for the metric
    type: MetricType
    change_direction: Optional[ChangeDirection] = None
    target_value: Optional[float] = None
    refresh_interval: int

    # TODO: the type could be infered from here
    params_prediction: Optional[PredictionParams] = Field(
        default=None,
        sa_column=Column(JSON),
    )
    params_target: Optional[TargetParams] = Field(
        default=None,
        sa_column=Column(JSON),
    )
    params_moving_average: Optional[MovingAverageParams] = Field(
        default=None,
        sa_column=Column(JSON),
    )
    params_custom: Optional[CustomParams] = Field(
        default=None,
        sa_column=Column(JSON),
    )

    aggregation: str
    date_column: str
    filters: Dict[str, str] = Field(sa_column=Column(JSON))
    table_name: str
    time_resolution: str
    unit: str

    catalog: str
    db_schema: str
    value_column: str
    quality_table_suffix: str
    secondary_dimension: Optional[str] = None
    derived_values: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    format: Optional[float] = None
    # options: Optional[Any] = None

    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(),
        sa_column_kwargs={"onupdate": lambda: datetime.now},
    )

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return serialize_datetime(value)

    @field_serializer("updated_at")
    def serialize_updated_at(self, value: datetime) -> str:
        return serialize_datetime(value)


class Metric(MetricBase, table=True):
    """A metric to compare the main tile value against"""

    id: int = Field(primary_key=True)

    owner_id: int = Field(foreign_key="user.id")
    owner: "User" = Relationship(back_populates="metrics")

    tiles: List["MetricTile"] = Relationship(back_populates="metric")


class MetricValue(BaseModel):
    value: float
    date: Optional[datetime] = None


class MetricValueList(BaseModel):
    data: List[MetricValue]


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


# TODO: where is this connected to?
class PredictionMetadataTable(BaseModel):
    run_id: Optional[str] = None
    model_name: str
    model_type: Optional[str] = None
    version: str
    training_date: str
    target_column: str
    timestamp_column: str
    feature_columns: List[str]
    metrics: Dict[str, float]
    hyperparameters: Hyperparameters
    training_samples: int
    test_samples: int
    model_path: str
    metadata_path: str


class MetricTile(SQLModel, table=True):
    """A tile can have multiple metrics.
    A metric can be used in multiple tiles."""

    metric_id: int = Field(foreign_key="metric.id", primary_key=True)
    tile_id: int = Field(foreign_key="tile.id", primary_key=True)

    metric: "Metric" = Relationship(back_populates="tiles")
    tile: "Tile" = Relationship(back_populates="metrics")
