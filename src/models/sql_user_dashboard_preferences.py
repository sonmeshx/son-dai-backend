from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_dashboards import Dashboard
    from src.models.sql_users import User


class UserDashboardPreferenceBase(SQLModel, TimestampMixin):
    """Base user dashboard preference model"""

    user_id: int = Field(foreign_key="user.id")
    dashboard_id: int = Field(foreign_key="dashboard.id")
    is_pinned: bool = Field(default=False, description="Whether dashboard is pinned")
    pinned_at: Optional[datetime] = Field(default=None, description="When dashboard was pinned")
    display_order: Optional[int] = Field(default=None, description="Manual display order")
    color: Optional[str] = Field(default=None, description="Custom color for dashboard card")


class UserDashboardPreference(UserDashboardPreferenceBase, table=True):
    """User dashboard preference model for database operations"""

    __tablename__ = "user_dashboard_preference"

    id: int = Field(primary_key=True)

    # Relationships
    user: "User" = Relationship()
    dashboard: "Dashboard" = Relationship()


class UserDashboardPreferenceCreate(SQLModel):
    """Model for creating user dashboard preferences"""

    user_id: int
    dashboard_id: int
    is_pinned: Optional[bool] = False
    display_order: Optional[int] = None
    color: Optional[str] = None


class UserDashboardPreferenceUpdate(SQLModel):
    """Model for updating user dashboard preferences"""

    is_pinned: Optional[bool] = None
    display_order: Optional[int] = None
    color: Optional[str] = None


class UserDashboardPreferenceResponse(UserDashboardPreferenceBase):
    """Model for user dashboard preference API responses"""

    id: int
    created_at: str
    updated_at: Optional[str] = None