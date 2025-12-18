from typing import TYPE_CHECKING, List, Optional

from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_metrics import Metric
    from src.models.sql_tiles import Tile
    from src.models.sql_users import User


class UserTileMetricPreferenceBase(SQLModel):
    """Base user tile metric preference model"""

    user_id: int = Field(foreign_key="user.id")
    tile_id: int = Field(foreign_key="tile.id")
    metric_id: int = Field(foreign_key="metric.id")
    display_order: int = Field(default=0, description="User's preferred display order")


class UserTileMetricPreference(UserTileMetricPreferenceBase, TimestampMixin, table=True):
    """User tile metric preference model for database operations.

    Stores user-specific metric ordering preferences within a tile.
    Each user can have their own preferred order of metrics in a tile.
    """

    __tablename__ = "user_tile_metric_preference"

    id: int = Field(primary_key=True)

    # Relationships
    user: "User" = Relationship()
    tile: "Tile" = Relationship()
    metric: "Metric" = Relationship()


class UserTileMetricPreferenceCreate(SQLModel):
    """Model for creating user tile metric preferences"""

    user_id: int
    tile_id: int
    metric_id: int
    display_order: int = 0


class UserTileMetricPreferenceUpdate(SQLModel):
    """Model for updating user tile metric preferences"""

    display_order: Optional[int] = None


class UserMetricOrderUpdate(SQLModel):
    """Model for updating a single metric's order"""

    metric_id: int
    order: int


class UserMetricOrderUpdateRequest(SQLModel):
    """Request model for updating user's metric order preferences in a tile"""

    metric_orders: List[UserMetricOrderUpdate]


class UserMetricOrderResponse(SQLModel):
    """Response model for user metric order update"""

    message: str
    ordered_metric_ids: List[int]
