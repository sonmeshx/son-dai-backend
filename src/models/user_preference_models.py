from typing import List, Optional, Dict, Any
from odmantic import Model, Field
from datetime import datetime, UTC
from pydantic import BaseModel
from enum import Enum

class DashboardSortOption(str, Enum):
    """Options for sorting dashboards"""
    MANUAL = "manual"
    CREATED_DATE = "created_date"
    UPDATED_DATE = "updated_date"
    NAME = "name"
    OWNER = "owner"

class DashboardViewMode(str, Enum):
    """Display mode for dashboards"""
    GRID = "grid"
    LIST = "list"

class UserDashboardPreference(Model):
    """User-specific preferences for a dashboard"""
    user_id: str
    dashboard_id: str
    is_pinned: bool = False
    pinned_at: Optional[datetime] = None
    display_order: Optional[int] = None
    color: Optional[str] = None  # Hex color code
    
    class Config:
        collection = "user_dashboard_preferences"
        indexes = [
            [("user_id", 1), ("dashboard_id", 1)],  # Compound index for user-dashboard lookup
            [("user_id", 1), ("is_pinned", -1), ("pinned_at", -1)],  # For listing pinned dashboards
        ]

class UserPreferences(Model):
    """Global user preferences for dashboard display"""
    user_id: str
    default_sort: DashboardSortOption = DashboardSortOption.CREATED_DATE
    default_view: DashboardViewMode = DashboardViewMode.GRID
    show_thumbnails: bool = True
    
    class Config:
        collection = "user_preferences"
        indexes = [
            [("user_id", 1)],  # Index for user lookup
        ]

class DashboardShare(Model):
    """Represents a shared dashboard link"""
    dashboard_id: str
    share_token: str = Field(default_factory=lambda: None)  # Will be generated
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: Optional[datetime] = None
    is_active: bool = True
    access_count: int = 0
    
    class Config:
        collection = "dashboard_shares"
        indexes = [
            [("share_token", 1)],  # For quick lookup by token
            [("dashboard_id", 1)],  # For finding shares by dashboard
            [("expires_at", 1)],  # For cleaning up expired shares
        ]

# Pydantic models for API responses
class DashboardOwner(BaseModel):
    """Owner information for dashboard display"""
    id: str
    name: str
    email: str
    initials: str
    avatar_url: Optional[str] = None

class DashboardShareStatus(BaseModel):
    """Share status for a dashboard"""
    is_shared: bool
    share_url: Optional[str] = None
    expires_at: Optional[datetime] = None

class EnhancedDashboard(BaseModel):
    """Enhanced dashboard with additional display information"""
    id: str
    name: str
    description: Optional[str] = None
    tile_count: int
    is_pinned: bool = False
    pinned_at: Optional[datetime] = None
    thumbnail_url: Optional[str] = None
    color: Optional[str] = None
    owner: DashboardOwner
    created_at: datetime
    updated_at: datetime
    is_shared: bool = False
    share_status: Optional[DashboardShareStatus] = None
    tags: List[str] = []
    display_order: Optional[int] = None

class DashboardListResponse(BaseModel):
    """Response for enhanced dashboard list endpoint"""
    sections: Dict[str, List[EnhancedDashboard]]
    total_count: int
    metadata: Dict[str, Any]