from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from pydantic import field_serializer
from sqlmodel import JSON, Column, Field, Relationship, SQLModel

from utils.utils import serialize_datetime

if TYPE_CHECKING:
    from models.sql_dashboards_tiles import DashboardTile
    from models.sql_organisations import Organization
    from models.sql_reference_metrics import ReferenceMetric
    from models.sql_users import User


class TileBase(SQLModel):
    """Base tile model"""

    name: str
    description: Optional[str] = None

    config: Dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON)
    )  # Store as Dict to avoid serialization issues

    # TODO: this is redudant, we will use the metrics instead.
    product_name: str

    tile_metadata: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    tags: List[str] = Field(default_factory=list, sa_column=Column(JSON))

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
    # dimension_value: Optional[str] = (
    #     None  # Specific value of the dimension this derived tile represents
    # )


class Tile(TileBase, table=True):
    """Tile model for database operations"""

    id: int = Field(primary_key=True)
    organization_id: int = Field(foreign_key="organization.id")
    organization: "Organization" = Relationship(back_populates="tiles")
    dashboards: List["DashboardTile"] = Relationship(back_populates="tile")
    owner_id: int = Field(foreign_key="user.id")
    owner: "User" = Relationship(back_populates="tiles")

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
