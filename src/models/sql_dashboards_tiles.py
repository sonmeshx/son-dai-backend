from typing import TYPE_CHECKING, Any, Dict

from sqlmodel import JSON, Column, Field, Relationship, SQLModel

from ..models.common import TimestampMixin

if TYPE_CHECKING:
    from ..models.sql_dashboards import Dashboard
    from ..models.sql_tiles import Tile


class DashboardTileBase(SQLModel):
    """Base dashboard tile model"""

    title: str
    tile_type: str  # chart, metric, table, etc.
    position_x: int
    position_y: int
    width: int = 1
    height: int = 1
    config: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


class DashboardTile(DashboardTileBase, TimestampMixin, table=True):
    """Dashboard tile model for database operations"""

    dashboard_id: int = Field(foreign_key="dashboard.id", primary_key=True)
    dashboard: "Dashboard" = Relationship(back_populates="tiles")

    tile_id: int = Field(foreign_key="tile.id", primary_key=True)
    tile: "Tile" = Relationship(back_populates="dashboards")
