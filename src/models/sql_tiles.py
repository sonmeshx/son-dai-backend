from typing import TYPE_CHECKING, Any, Dict, List, Optional

from sqlmodel import JSON, Column, Field, Relationship, SQLModel

from ..models.common import PaginationInfo, TimestampMixin

if TYPE_CHECKING:
    from ..models.sql_dashboards_tiles import DashboardTile
    from ..models.sql_metrics import MetricTile
    from ..models.sql_organisations import Organization
    from ..models.sql_users import User


class TileBase(SQLModel):
    """Base tile model with common fields"""

    name: str
    description: Optional[str] = None
    config: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    product_name: str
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


class TileUpdate(TileBase):
    """Model for updating a tile - all fields optional"""

    name: Optional[str] = None
    description: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    product_name: Optional[str] = None
    tile_metadata: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None


class TileResponse(SQLModel):
    """Model for tile responses - includes all fields from Tile but as a
    response model."""

    id: int
    name: str
    description: Optional[str] = None
    config: Dict[str, Any]
    product_name: str
    tile_metadata: Dict[str, Any]
    tags: List[str]
    organization_id: int
    owner_id: int
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class TileList(SQLModel):
    """Model for listing tiles with pagination"""

    tiles: List[TileResponse]
    pagination: PaginationInfo
