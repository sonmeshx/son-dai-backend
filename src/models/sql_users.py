from typing import TYPE_CHECKING, List, Optional

from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_conversations import Conversation
    from src.models.sql_dashboards import Dashboard
    from src.models.sql_metrics import Metric
    from src.models.sql_task_registry import TaskRegistry
    from src.models.sql_tiles import Tile
    from src.models.sql_users_organizations import UsersOrganizations


class UserBase(SQLModel, TimestampMixin):
    """Base user model"""

    username: str = Field(unique=True)
    email: str = Field(unique=True)
    name: str
    theme: str = Field(default="system")
    language: str = Field(default="en")
    timezone: str = Field(default="UTC")
    picture: Optional[str] = None


class User(UserBase, table=True):
    """User model for database operations"""

    __tablename__ = "user"

    id: int = Field(primary_key=True)

    # Relationships
    conversations: List["Conversation"] = Relationship(back_populates="user")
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
    # user_activity_stats: List["UserActivityStat"] = Relationship(
    #     back_populates="user"
    # )
    organizations: List["UsersOrganizations"] = Relationship(back_populates="user")
    dashboards: List["Dashboard"] = Relationship(back_populates="owner")
    metrics: List["Metric"] = Relationship(back_populates="owner")
    tiles: List["Tile"] = Relationship(back_populates="owner")
    tasks: List["TaskRegistry"] = Relationship(back_populates="user")


class AuthenticatedUser(SQLModel):
    """Authenticated user model for API responses with access token"""

    id: int
    username: str
    email: str
    name: str
    theme: str
    language: str
    timezone: str
    picture: Optional[str] = None
    access_token: Optional[str] = None


class UserUpdate(SQLModel):
    """Model for updating user information"""

    name: Optional[str] = None
    theme: Optional[str] = None
    language: Optional[str] = None
    timezone: Optional[str] = None
    picture: Optional[str] = None
