from typing import TYPE_CHECKING, List, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from models.sql_dashboards import Dashboard
    from models.sql_organisations import UserOrganizationLink


class UserBase(SQLModel):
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

    id: int = Field(primary_key=True)

    # Relationships
    # conversations: List["Conversation"] = Relationship(back_populates="user")
    # messages: List["Message"] = Relationship(back_populates="user")
    # preferences: List["UserPreference"] = Relationship(back_populates="user")
    # feedback: List["UserFeedback"] = Relationship(back_populates="user")
    # products: List["Product"] = Relationship(back_populates="owner")
    # user_dashboard_preferences: List["UserDashboardPreference"] = Relationship(
    #     back_populates="user"
    # )
    # user_preferences: List["UserPreferences"] = Relationship(back_populates="user")
    # dashboard_shares: List["DashboardShare"] = Relationship(
    #     back_populates="created_by_user"
    # )
    # user_activity_stats: List["UserActivityStat"] = Relationship(back_populates="user")
    organization_links: List["UserOrganizationLink"] = Relationship(
        back_populates="user"
    )
    dashboards: List["Dashboard"] = Relationship(back_populates="owner")


class UserUpdate(SQLModel):
    """Model for updating user information"""

    name: Optional[str] = None
    theme: Optional[str] = None
    language: Optional[str] = None
    timezone: Optional[str] = None
    picture: Optional[str] = None
