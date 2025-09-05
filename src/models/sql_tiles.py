from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from sqlmodel import JSON, Column, Field, Relationship, SQLModel

from src.models.common import PaginationInfo, TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_dashboards_tiles import DashboardTile
    from src.models.sql_metrics_tile import MetricTile
    from src.models.sql_organisations import Organization
    from src.models.sql_users import User


class TileType(str, Enum):
    """Enum for tile types"""

    REFERENCE_METRICS = "REFERENCE_METRICS"
    CHART = "CHART"
    SIMPLE_METRIC = "SIMPLE_METRIC"
    MAP = "MAP"


class TileBase(SQLModel):
    """Base tile model with common fields"""

    name: str
    description: Optional[str]
    type: TileType
    config: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))

    product_name: str
    product_urn: str
    tile_metadata: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    tags: List[str] = Field(default_factory=list, sa_column=Column(JSON))


class Tile(TileBase, TimestampMixin, table=True):
    """Tile model for database operations"""

    id: int = Field(primary_key=True)
    organization_id: int = Field(foreign_key="organization.id")
    owner_id: int = Field(foreign_key="user.id")

    organization: "Organization" = Relationship(back_populates="tiles")
    dashboards: List["DashboardTile"] = Relationship(back_populates="tile")
    owner: "User" = Relationship(back_populates="tiles")
    metrics: List["MetricTile"] = Relationship(back_populates="tile")


class TileCreate(TileBase):
    """Model for creating a new tile"""

    organization_id: int
    owner_id: int


class TileUpdate(SQLModel):
    """Model for updating a tile - all fields optional"""

    name: Optional[str]
    description: Optional[str]
    type: Optional[TileType]
    config: Optional[Dict[str, Any]]
    product_name: Optional[str]
    product_urn: Optional[str]
    tile_metadata: Optional[Dict[str, Any]]
    tags: Optional[List[str]]


# TODO consider send tile instead
class TileResponse(SQLModel):
    """Model for tile responses - includes all fields from Tile but as a
    response model."""

    id: int
    name: str
    description: Optional[str]
    type: TileType
    config: Dict[str, Any]
    product_name: str
    product_urn: str
    tile_metadata: Dict[str, Any]
    tags: List[str]
    organization_id: int
    owner_id: int
    # created_at: str
    # updated_at: str


class TileList(SQLModel):
    """Model for listing tiles with pagination"""

    tiles: List[TileResponse]
    pagination: PaginationInfo
