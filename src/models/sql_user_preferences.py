from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin
from src.models.sql_dashboards import DashboardSortOption, DashboardViewMode

if TYPE_CHECKING:
    from src.models.sql_users import User


class UserPreferencesBase(SQLModel, TimestampMixin):
    """Base user preferences model"""

    user_id: int = Field(foreign_key="user.id", unique=True)
    default_sort: DashboardSortOption = Field(default=DashboardSortOption.CREATED_DATE)
    default_view: DashboardViewMode = Field(default=DashboardViewMode.GRID)
    show_thumbnails: bool = Field(default=True)


class UserPreferences(UserPreferencesBase, table=True):
    """User preferences model for database operations"""

    __tablename__ = "user_preferences"

    id: int = Field(primary_key=True)

    # Relationships
    user: "User" = Relationship()


class UserPreferencesUpdate(SQLModel):
    """Model for updating user preferences"""

    default_sort: Optional[DashboardSortOption] = None
    default_view: Optional[DashboardViewMode] = None
    show_thumbnails: Optional[bool] = None


class UserPreferencesResponse(UserPreferencesBase):
    """Model for user preferences API responses"""

    id: int
    created_at: str
    updated_at: Optional[str] = None