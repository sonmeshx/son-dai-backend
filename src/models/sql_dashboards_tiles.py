from typing import TYPE_CHECKING, List

from pydantic import BaseModel
from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_conversations import Conversation
    from src.models.sql_dashboards import Dashboard
    from src.models.sql_tiles import Tile


class DashboardTileBase(SQLModel):
    """Base dashboard tile model"""

    order: int


class DashboardTile(DashboardTileBase, TimestampMixin, table=True):
    """Dashboard tile model for database operations"""

    id: int = Field(primary_key=True, default=None)
    dashboard_id: int = Field(foreign_key="dashboard.id", index=True)
    dashboard: "Dashboard" = Relationship(back_populates="tiles")

    tile_id: int = Field(foreign_key="tile.id", index=True)
    tile: "Tile" = Relationship(back_populates="dashboards")

    # Note: conversations relationship removed - access via Conversation.tile_id instead


class DashboardTileUpdate(BaseModel):
    """Model for updating a single dashboard tile"""

    tile_id: int
    order: int


class DashboardTilesUpdateRequest(BaseModel):
    """Model for updating multiple dashboard tiles"""

    tiles: list[DashboardTileUpdate]
