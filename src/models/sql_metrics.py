from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from sqlmodel import JSON, Column, Field, Relationship, SQLModel

from src.models.common import PaginationInfo, TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_metrics_tile import MetricTile
    from src.models.sql_users import User


class MetricSource(str, Enum):
    """Source of metric"""

    FOUNDATION_API = "FOUNDATION_API"
    WEBSOCKET = "WEBSOCKET"


class MetricBase(SQLModel):
    """Base metric model with common fields"""

    name: str  # Display name for the metric
    type: str  # used by the client to classify the metrics
    source: str = Field(
        default=MetricSource.FOUNDATION_API, description="Source of metric data"
    )
    refresh_interval: int
    sql_query_template: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))


class Metric(MetricBase, TimestampMixin, table=True):
    """A metric to compare the main tile value against"""

    id: int = Field(primary_key=True)
    owner_id: int = Field(foreign_key="user.id")
    owner: "User" = Relationship(back_populates="metrics")
    tiles: List["MetricTile"] = Relationship(back_populates="metric")


# Pydantic models for API operations
class MetricCreate(MetricBase):
    """Model for creating a new metric"""

    owner_id: int = Field(..., gt=0, description="Owner ID must be a positive integer")


class MetricUpdate(MetricBase):
    """Model for updating a metric - all fields optional"""

    name: Optional[str] = None
    type: Optional[str] = None
    refresh_interval: Optional[int] = None
    source: Optional[str] = None
    sql_query_template: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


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
