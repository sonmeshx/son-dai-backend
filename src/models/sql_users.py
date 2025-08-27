from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from pydantic import field_serializer
from sqlmodel import Field, Relationship, SQLModel

from utils.utils import serialize_datetime


def get_current_datetime() -> datetime:
    """Get current datetime for default values"""
    return datetime.now()


if TYPE_CHECKING:
    from models.sql_dashboards import Dashboard
    from models.sql_metrics import Metric
    from models.sql_tiles import Tile
    from models.sql_users_organizations import UsersOrganizations


class UserBase(SQLModel):
    """Base user model"""

    username: str = Field(unique=True)
    email: str = Field(unique=True)
    name: str
    theme: str = Field(default="system")
    language: str = Field(default="en")
    timezone: str = Field(default="UTC")
    picture: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: Optional[datetime] = Field(
        default_factory=get_current_datetime,
        sa_column_kwargs={"onupdate": get_current_datetime},
    )

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return serialize_datetime(value)

    @field_serializer("updated_at")
    def serialize_updated_at(self, value: datetime) -> str:
        return serialize_datetime(value)


class User(UserBase, table=True):
    """User model for database operations"""

    id: int = Field(primary_key=True)

    # Relationships
    # conversations: List["Conversation"] = Relationship(back_populates="user")
    # messages: List["Message"] = Relationship(back_populates="user")
    # preferences: List["UserPreference"] = Relationship(back_populates="user")
    # feedback: List["UserFeedback"] = Relationship(back_populates="user")
    # products: List["Product"] = Relationship(back_populates="owner")
    # user_dashboard_preferences: List["UserDashboardPreference"] = (
    #     Relationship(back_populates="user")
    # )
    # user_preferences: List["UserPreferences"] = Relationship(back_populates="user")
    # dashboard_shares: List["DashboardShare"] = Relationship(
    #     back_populates="created_by_user"
    # )
    # user_activity_stats: List["UserActivityStat"] = Relationship(back_populates="user")
    organizations: List["UsersOrganizations"] = Relationship(back_populates="user")
    dashboards: List["Dashboard"] = Relationship(back_populates="owner")
    metrics: List["Metric"] = Relationship(back_populates="owner")
    tiles: List["Tile"] = Relationship(back_populates="owner")


class UserUpdate(SQLModel):
    """Model for updating user information"""

    name: Optional[str] = None
    theme: Optional[str] = None
    language: Optional[str] = None
    timezone: Optional[str] = None
    picture: Optional[str] = None
