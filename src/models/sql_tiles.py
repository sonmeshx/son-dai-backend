from datetime import datetime
from time import timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from pydantic import Field, field_serializer
from sqlalchemy import JSON
from sqlmodel import JSON, Field, Relationship, SQLModel

from models.sql_reference_metrics import ReferenceMetric
from utils.utils import serialize_datetime

if TYPE_CHECKING:
    from models.sql_dashboards_tiles import DashboardTile
    from models.sql_organisations import Organization
    from models.sql_reference_metrics import ReferenceMetric


class TileBase(SQLModel):
    """Base tile model"""

    name: str
    description: Optional[str] = None
    config: Dict[str, Any] = Field(
        default_factory=dict, sa_type=JSON
    )  # Store as Dict to avoid serialization issues
    refresh_interval: Optional[int] = None  # Global refresh interval in seconds
    product_name: Optional[str] = (
        None  # Associated product name for reference and filtering
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now())

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return serialize_datetime(value)

    # change_direction: ChangeDirection = (
    #     ChangeDirection.POSITIVE
    # )  # Whether higher values are better or worse
    # glow_metric: Optional[ReferenceMetricType] = (
    #     None  # Reference metric type to use for tile background color
    # )
    # is_derived: bool = False  # Whether this tile is derived from another tile
    # parent_tile_id: Optional[str] = (
    #     None  # ID of the parent tile if this is a derived tile
    # )
    # dimension_value: Optional[str] = (
    #     None  # Specific value of the dimension this derived tile represents
    # )
    # created_by: Optional[int] = None  # user ID
    # meta: Dict[str, Any] = Field(
    #     default_factory=dict, sa_type=JSON, alias="metadata"
    # )  # Custom metadata (owner, team, notes, etc.)
    # organization_id: Optional[int] = Field(
    #     default=None, foreign_key="organizations.id"
    # )  # Organization this belongs to
    # tags: List[str] = Field(
    #     default_factory=list, sa_type=JSON
    # )  # Optional tags for categorization


class Tile(TileBase, table=True):
    """Tile model for database operations"""

    id: int = Field(primary_key=True)
    organization_id: int = Field(foreign_key="organization.id")
    organization: "Organization" = Relationship(back_populates="tiles")
    dashboards: List["DashboardTile"] = Relationship(back_populates="tile")

    reference_metrics: List["ReferenceMetric"] = Relationship(back_populates="tile")

    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: Optional[datetime] = Field(
        default_factory=lambda: datetime.now(),
        sa_column_kwargs={"onupdate": lambda: datetime.now},
    )

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return serialize_datetime(value)

    @field_serializer("updated_at")
    def serialize_updated_at(self, value: datetime) -> str:
        return serialize_datetime(value)

    # @computed_field
    # @property
    # def dashboard_count(self) -> int:
    #     """Computed field for the number of dashboards this tile is used in"""
    #     return len(self.dashboard_tiles) if self.dashboard_tiles else 0

    # def get_dashboard_ids(self) -> List[int]:
    #     """Get all dashboard IDs where this tile is used"""
    #     return (
    #         [dt.dashboard_id for dt in self.dashboard_tiles]
    #         if self.dashboard_tiles
    #         else []
    #     )

    # def is_used_in_dashboard(self, dashboard_id: int) -> bool:
    #     """Check if this tile is used in a specific dashboard"""
    #     return (
    #         any(dt.dashboard_id == dashboard_id for dt in self.dashboard_tiles)
    #         if self.dashboard_tiles
    #         else False
    #     )
