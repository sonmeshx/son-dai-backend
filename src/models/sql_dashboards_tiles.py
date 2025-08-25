from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict

from pydantic import Field, field_serializer
from sqlalchemy import JSON
from sqlmodel import JSON, Field, Relationship, SQLModel

from utils.utils import serialize_datetime

if TYPE_CHECKING:
    from models.sql_dashboards import Dashboard
    from models.sql_tiles import Tile


class DashboardTileBase(SQLModel):
    """Base dashboard tile model"""

    title: str
    tile_type: str  # chart, metric, table, etc.
    position_x: int
    position_y: int
    width: int = 1
    height: int = 1
    config: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    created_at: datetime = Field(default_factory=lambda: datetime.now())

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return serialize_datetime(value)


class DashboardTile(DashboardTileBase, table=True):
    """Dashboard tile model for database operations"""

    dashboard_id: int = Field(foreign_key="dashboard.id", primary_key=True)
    dashboard: "Dashboard" = Relationship(back_populates="tiles")

    tile_id: int = Field(foreign_key="tile.id", primary_key=True)
    tile: "Tile" = Relationship(back_populates="dashboards")


# class DashboardTileCreate(DashboardTileBase):
#     """Model for creating a new dashboard tile (API input)"""

#     dashboard_id: int
#     tile_id: int


# class DashboardTileUpdate(SQLModel):
#     """Model for updating dashboard tile (API input)"""

#     title: Optional[str] = None
#     tile_type: Optional[str] = None
#     position_x: Optional[int] = None
#     position_y: Optional[int] = None
#     width: Optional[int] = None
#     height: Optional[int] = None
#     config: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)


# class DashboardTileResponse(DashboardTileBase):
#     """Model for dashboard tile API responses"""

#     id: int
#     dashboard_id: int
#     tile_id: int
#     created_at: datetime
