from datetime import datetime
from enum import Enum
from time import timezone
from typing import TYPE_CHECKING, Any, Dict, Optional

from pydantic import Field, field_serializer
from sqlalchemy import JSON
from sqlmodel import JSON, Field, Relationship, SQLModel

from utils.utils import serialize_datetime

if TYPE_CHECKING:
    from models.sql_tiles import Tile


class ReferenceMetricType(str, Enum):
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


class ReferenceMetricBase(SQLModel):
    """A reference metric to compare the main tile value against"""

    type: ReferenceMetricType
    name: str  # Display name for the reference metric
    # TODO: this needs to be clean up
    params: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    # For MOVING_AVERAGE, params must contain `window_size` (int).
    # For TARGET, params must contain `value` (float).
    # For PREDICTION, params must contain `prediction_table_name` (str),
    #   `prediction_date_column` (str), `prediction_value_column` (str),
    #   and optionally `days_ahead` (int, default 1).
    #   Optionally `metadata_table` (str) can be provided to fetch model metadata.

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


class ReferenceMetric(ReferenceMetricBase, table=True):
    """A reference metric to compare the main tile value against"""

    id: int = Field(primary_key=True)
    tile_id: int = Field(foreign_key="tile.id")
    tile: "Tile" = Relationship(back_populates="reference_metrics")
