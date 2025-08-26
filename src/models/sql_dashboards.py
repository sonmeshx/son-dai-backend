from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set

from pydantic import BaseModel, computed_field, field_serializer
from sqlalchemy import JSON, String
from sqlalchemy.dialects import postgresql
from sqlmodel import Column, Field, Relationship, SQLModel

from models.sql_dashboards_tiles import DashboardTile
from models.sql_pagination import PaginationInfo
from models.sql_users import User
from utils.utils import serialize_datetime

if TYPE_CHECKING:
    from models.sql_dashboards_tiles import DashboardTile
    from models.sql_organisations import Organization


class DashboardSortOption(str, Enum):
    """Options for sorting dashboards"""

    MANUAL = "MANUAL"
    CREATED_DATE = "CREATED_DATE"
    UPDATED_DATE = "UPDATED_DATE"
    NAME = "NAME"
    OWNER = "OWNER"


class DashboardViewMode(str, Enum):
    """Display mode for dashboards"""

    GRID = "GRID"
    LIST = "LIST"


class DashboardBase(SQLModel):
    """Base dashboard model"""

    id: int = Field(primary_key=True, description="Dashboard ID")

    name: str = Field(..., min_length=1, description="Dashboard name is required")
    description: Optional[str] = Field(None, description="Dashboard description")
    is_draft: bool = False
    is_public: bool = False
    image_url: Optional[str] = None  # URL to a background image for the dashboard
    thumbnail_url: Optional[str] = None  # Thumbnail image URL for dashboard card
    color: Optional[str] = None  # Hex color code for dashboard card
    tags: Optional[Set[str]] = Field(
        default=None, 
        sa_column=Column(postgresql.ARRAY(String()))
    )
    meta: Optional[Dict[str, Any]] = Field(
        default=None, 
        sa_column=Column(JSON)
    )
    
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: Optional[datetime] = Field(
        default_factory=lambda: datetime.now(),
        sa_column_kwargs={"onupdate": lambda: datetime.now},
    )

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return serialize_datetime(value)

    @field_serializer("updated_at")
    def serialize_updated_at(self, value: datetime) -> str:
        return serialize_datetime(value)


class DashboardCreate(SQLModel):
    """Model for creating a new dashboard (API input)"""

    name: str = Field(..., min_length=1, description="Dashboard name is required")
    description: Optional[str] = None
    is_draft: bool = False
    is_public: bool = False
    image_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    color: Optional[str] = None
    tags: Optional[Set[str]] = None
    meta: Optional[Dict[str, Any]] = None
    owner_id: int = Field(
        ..., 
        gt=0, 
        description="Owner ID must be a positive integer"
    )
    organization_id: int = Field(
        ...,
        gt=0,
        description="Organization ID is mandatory and must be a positive integer",
    )


class DashboardUpdate(DashboardBase):
    """Model for updating dashboard information"""

    pass


class Dashboard(DashboardBase, table=True):
    """Dashboard model for database operations"""

    owner_id: int = Field(foreign_key="user.id")
    owner: User = Relationship(back_populates="dashboards")

    organization_id: int = Field(foreign_key="organization.id")
    organization: "Organization" = Relationship(back_populates="dashboards")

    # Relationships
    tiles: List["DashboardTile"] = Relationship(
        back_populates="dashboard",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )

    # user_dashboard_preferences: List["UserDashboardPreference"] = Relationship(
    #     back_populates="dashboard"
    # )
    # dashboard_shares: List["DashboardShare"] = Relationship(back_populates="dashboard")
    # conversations: List["Conversation"] = Relationship(back_populates="dashboard")


class DashboardOwnerInfo(BaseModel):
    """Owner information for dashboard response"""

    id: int
    name: str
    email: str
    username: str
    picture: Optional[str] = None


class DashboardResponse(DashboardBase):
    owner: DashboardOwnerInfo
    tiles: List["DashboardTile"] = Field(default_factory=list, description="List of tiles in this dashboard")

    @computed_field
    @property
    def tile_count(self) -> int:
        """Computed field for the number of tiles in this dashboard"""
        return len(self.tiles) if self.tiles else 0


class DashboardList(BaseModel):
    """Response for enhanced dashboard list endpoint"""

    data: List[DashboardResponse] = Field(description="List of dashboards")
    pagination: PaginationInfo = Field(description="Pagination information")
