from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_dashboards import Dashboard
    from src.models.sql_users import User


class DashboardShareBase(SQLModel, TimestampMixin):
    """Base dashboard share model"""

    dashboard_id: int = Field(foreign_key="dashboard.id")
    share_token: str = Field(unique=True, description="Unique share token")
    created_by: int = Field(foreign_key="user.id")
    expires_at: Optional[datetime] = Field(default=None, description="Share expiration time")
    is_active: bool = Field(default=True, description="Whether share is active")
    access_count: int = Field(default=0, description="Number of times accessed")


class DashboardShare(DashboardShareBase, table=True):
    """Dashboard share model for database operations"""

    __tablename__ = "dashboard_share"

    id: int = Field(primary_key=True)

    # Relationships
    dashboard: "Dashboard" = Relationship()
    created_by_user: "User" = Relationship()


class DashboardShareCreate(SQLModel):
    """Model for creating dashboard shares"""

    dashboard_id: int
    expires_in_days: Optional[int] = None


class DashboardShareResponse(DashboardShareBase):
    """Model for dashboard share API responses"""

    id: int
    share_url: str
    created_at: str
    updated_at: Optional[str] = None