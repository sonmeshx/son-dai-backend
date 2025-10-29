from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set

from pydantic import BaseModel, computed_field
from sqlalchemy import JSON, String
from sqlalchemy.dialects import postgresql
from sqlmodel import Column, Field, Relationship, SQLModel

from src.models.common import PaginationInfo, TimestampMixin
from src.models.sql_dashboards_tiles import DashboardTile
from src.models.sql_users import User

if TYPE_CHECKING:
    from src.models.sql_conversations import Conversation
    from src.models.sql_organisations import Organization
    from src.models.sql_dashboard_shares import DashboardShare
    from src.models.sql_user_dashboard_preferences import UserDashboardPreference


class DashboardOwnerInfo(BaseModel):
    """Owner information for dashboard response"""

    id: int
    name: str
    email: str
    username: str
    picture: Optional[str] = None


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
    """Base dashboard model with common fields"""

    name: str = Field(..., min_length=1, description="Dashboard name is required")
    description: str = Field(description="Dashboard description")
    is_draft: bool = False
    is_public: bool = False
    image_url: Optional[str] = None  # URL to background image
    thumbnail_url: Optional[str] = None  # Thumbnail image URL
    color: Optional[str] = None  # Hex color code for dashboard card
    tags: Optional[Set[str]] = Field(
        default=None, sa_column=Column(postgresql.ARRAY(String()))
    )
    meta: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))


class Dashboard(DashboardBase, TimestampMixin, table=True):
    """Dashboard model for database operations"""

    id: int = Field(primary_key=True, description="Dashboard ID")
    owner_id: int = Field(foreign_key="user.id")
    owner: "User" = Relationship(back_populates="dashboards")
    organization_id: int = Field(foreign_key="organization.id")
    organization: "Organization" = Relationship(back_populates="dashboards")
    tiles: List["DashboardTile"] = Relationship(back_populates="dashboard")
    conversations: List["Conversation"] = Relationship(
        back_populates="dashboard",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )
    user_preferences: List["UserDashboardPreference"] = Relationship(
        back_populates="dashboard",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )
    shares: List["DashboardShare"] = Relationship(
        back_populates="dashboard",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )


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
    owner_id: int = Field(..., gt=0, description="Owner ID must be a positive integer")
    organization_id: int = Field(
        ...,
        gt=0,
        description="Organization ID is mandatory and must be a positive integer",
    )


class DashboardUpdate(SQLModel):
    """Model for updating dashboard information - all fields optional"""

    name: Optional[str] = Field(None, min_length=1, description="Dashboard name")
    description: Optional[str] = None
    is_draft: Optional[bool] = None
    is_public: Optional[bool] = None
    image_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    color: Optional[str] = None
    tags: Optional[Set[str]] = None
    meta: Optional[Dict[str, Any]] = None


class DashboardResponse(DashboardBase):
    """Model for dashboard API responses"""

    id: int
    owner_id: int
    organization_id: int
    created_at: str
    updated_at: Optional[str] = None
    tiles: Optional[List["DashboardTile"]] = None
    owner: DashboardOwnerInfo

    @computed_field
    @property
    def tile_count(self) -> int:
        """Computed field for the number of tiles in this dashboard"""
        return len(self.tiles) if self.tiles else 0



class EnhancedDashboardResponse(DashboardResponse):
    """Enhanced dashboard response with pinning and sharing info"""

    is_pinned: bool = Field(default=False)
    pinned_at: Optional[str] = None
    display_order: Optional[int] = None
    is_shared: bool = Field(default=False)
    share_url: Optional[str] = None
    share_expires_at: Optional[str] = None


class DashboardSections(BaseModel):
    """Dashboard sections for organized display"""

    pinned: List[EnhancedDashboardResponse] = Field(description="Pinned dashboards")
    created_by_me: List[EnhancedDashboardResponse] = Field(description="Dashboards created by current user")
    all: List[EnhancedDashboardResponse] = Field(description="All accessible dashboards")


class DashboardListResponse(BaseModel):
    """Enhanced dashboard list response with sections"""

    sections: DashboardSections
    total_count: int
    metadata: Dict[str, Any] = Field(description="Additional metadata like sort options")


class DashboardList(SQLModel):
    """Model for listing dashboards with pagination"""

    data: List[DashboardResponse] = Field(
        description="List of dashboards for the current page"
    )
    pagination: PaginationInfo = Field(description="Pagination information")
