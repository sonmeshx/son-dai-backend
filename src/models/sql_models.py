import uuid
from datetime import date, datetime
from enum import Enum
from time import timezone
from typing import Any, Dict, Generic, List, Optional, Set, TypeVar

from pydantic import computed_field, field_serializer
from sqlalchemy import JSON, String, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlmodel import Column, Field, Relationship, SQLModel

from db.database import BaseRepository

# Type variable for generic models
T = TypeVar("T")

# ============================================================================
# ENUMS
# ============================================================================


class MessageRole(str, Enum):
    """Role of a message in a conversation"""

    USER = "USER"
    ASSISTANT = "ASSISTANT"
    SYSTEM = "SYSTEM"
    TOOL = "TOOL"


class FeedbackType(str, Enum):
    """Type of feedback given by a user"""

    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"


class AggregationType(str, Enum):
    """Type of aggregation to perform"""

    SUM = "SUM"
    AVG = "AVG"
    MIN = "MIN"
    MAX = "MAX"
    COUNT = "COUNT"


class TimeResolution(str, Enum):
    """Time resolution for metrics"""

    DAY = "DAY"
    WEEK = "WEEK"
    MONTH = "MONTH"


class ChangeDirection(str, Enum):
    """Direction of change for metrics"""

    POSITIVE = "POSITIVE"  # Higher values are better (e.g., sales)
    NEGATIVE = "NEGATIVE"  # Lower values are better (e.g., incidents)
    NEUTRAL = "NEUTRAL"  # Direction doesn't matter


class ReferenceMetricType(str, Enum):
    # Past observation types
    PREVIOUS_DAY = "PREVIOUS_DAY"  # Yesterday
    PREVIOUS_WEEK = "PREVIOUS_WEEK"  # Same day last week
    PREVIOUS_MONTH = "PREVIOUS_MONTH"  # Same date last month

    # Moving average types
    MOVING_AVERAGE = "MOVING_AVERAGE"  # Simple moving average over N days

    # Target types
    TARGET = "TARGET"  # Static target value

    # Prediction type
    PREDICTION = "PREDICTION"  # Value from prediction table


class FilterOperator(str, Enum):
    """Operators available for filtering data"""

    EQUALS = "EQUALS"
    NOT_EQUALS = "NOT_EQUALS"
    GREATER_THAN = "GREATER_THAN"
    GREATER_THAN_EQUALS = "GREATER_THAN_EQUALS"
    LESS_THAN = "LESS_THAN"
    LESS_THAN_EQUALS = "LESS_THAN_EQUALS"
    CONTAINS = "CONTAINS"
    NOT_CONTAINS = "NOT_CONTAINS"
    IN = "IN"
    NOT_IN = "NOT_IN"
    IS_NULL = "IS_NULL"
    IS_NOT_NULL = "IS_NOT_NULL"
    STARTS_WITH = "STARTS_WITH"
    ENDS_WITH = "ENDS_WITH"


class TimePeriod(str, Enum):
    """Time period for dashboard data"""

    DAY = "DAY"
    WEEK = "WEEK"
    MONTH = "MONTH"


class DateVisibility(str, Enum):
    """Controls whether future dates are shown in the dashboard"""

    SHOW_ALL = "SHOW_ALL"
    HIDE_FUTURE = "HIDE_FUTURE"


class DataType(str, Enum):
    binary = "BINARY"
    boolean = "BOOLEAN"
    bytes = "BYTES"
    date = "DATE"
    number = "NUMBER"
    string = "STRING"
    struct = "STRUCT"
    time = "TIME"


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


# ============================================================================
# PAGINATION MODELS
# ============================================================================


class PaginationInfo(SQLModel):
    """Standard pagination information for API responses"""

    page: int = Field(ge=1, description="Current page number (1-based)")
    page_size: int = Field(ge=1, le=1000, description="Number of items per page")
    total_pages: int = Field(ge=0, description="Total number of pages")
    total_count: int = Field(ge=0, description="Total number of items across all pages")
    has_next: bool = Field(description="Whether there is a next page")
    has_previous: bool = Field(description="Whether there is a previous page")
    next_page: Optional[int] = Field(
        None, ge=1, description="Next page number if available"
    )
    previous_page: Optional[int] = Field(
        None, ge=1, description="Previous page number if available"
    )

    @computed_field
    @property
    def start_index(self) -> int:
        """Index of the first item on the current page (0-based)"""
        return (self.page - 1) * self.page_size

    @computed_field
    @property
    def end_index(self) -> int:
        """Index of the last item on the current page (0-based)"""
        return min(self.start_index + self.page_size, self.total_count)

    @classmethod
    def create(
        cls,
        page: int,
        page_size: int,
        total_count: int,
    ) -> "PaginationInfo":
        """Create a PaginationInfo instance with computed fields"""
        total_pages = (
            (total_count + page_size - 1) // page_size if total_count > 0 else 0
        )
        has_next = page < total_pages
        has_previous = page > 1
        next_page = page + 1 if has_next else None
        previous_page = page - 1 if has_previous else None

        return cls(
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            total_count=total_count,
            has_next=has_next,
            has_previous=has_previous,
            next_page=next_page,
            previous_page=previous_page,
        )


class PaginatedResponse(SQLModel, Generic[T]):
    """Generic paginated response wrapper for any data type"""

    data: List[T] = Field(description="List of items for the current page")
    pagination: PaginationInfo = Field(description="Pagination information")

    @classmethod
    def create(
        cls,
        data: List[T],
        page: int,
        page_size: int,
        total_count: int,
    ) -> "PaginatedResponse[T]":
        """Create a PaginatedResponse instance with computed pagination"""
        pagination = PaginationInfo.create(page, page_size, total_count)
        return cls(data=data, pagination=pagination)


# ============================================================================
# BASE MODELS
# ============================================================================


class ReferenceMetric(SQLModel):
    """A reference metric to compare the main tile value against"""

    type: ReferenceMetricType
    name: str  # Display name for the reference metric
    params: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    # For MOVING_AVERAGE, params must contain `window_size` (int).
    # For TARGET, params must contain `value` (float).
    # For PREDICTION, params must contain `prediction_table_name` (str),
    #   `prediction_date_column` (str), `prediction_value_column` (str),
    #   and optionally `days_ahead` (int, default 1).
    #   Optionally `metadata_table` (str) can be provided to fetch model metadata.


class ReferenceValue(SQLModel):
    """An actual reference value with comparison data"""

    name: str  # Name of the reference metric (e.g., "Yesterday", "Target 90%")
    type: Optional[ReferenceMetricType] = None  # Type of the reference metric
    value: Optional[float] = None  # The reference value


class Filter(SQLModel):
    """Filter configuration for a tile metric"""

    operator: FilterOperator = FilterOperator.EQUALS
    value: Any


class TileConfig(SQLModel):
    """
    Configuration for a tile metric, directly embedded in the Tile model.
    Combines both table configuration and metric display configuration.
    """

    # Table configuration properties
    table_name: str
    product_name: Optional[str] = (
        None  # Associated product name for reference and filtering
    )
    catalog: str = "iceberg"  # Trino catalog name
    db_schema: str = "foundation"  # Schema name in the catalog
    date_column: str
    value_column: str
    quality_table_suffix: str = (
        "_validations"  # Suffix for quality table (e.g. _global_weather_validations)
    )
    aggregation: AggregationType
    glow_metric: Optional[ReferenceMetricType] = (
        None  # Reference metric type to use for tile background color
    )
    filters: Dict[str, Any] = Field(
        default_factory=dict, sa_type=JSON
    )  # Additional filters for the query

    # Field for derived tiles functionality
    secondary_dimension: Optional[str] = (
        None  # Secondary dimension to group by (for derived tiles)
    )
    derived_values: List[str] = Field(
        default_factory=list
    )  # Values of secondary dimension to create derived tiles for

    # Metric configuration properties
    time_resolution: TimeResolution = TimeResolution.DAY
    format: str = "number"
    unit: str = ""
    change_direction: ChangeDirection = (
        ChangeDirection.POSITIVE
    )  # Whether higher values are better or worse
    options: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)


class SchemaField(SQLModel):
    name: str
    data_type: DataType
    classification: Optional[int] = None
    description: Optional[str] = None
    primary: bool
    optional: bool
    meta: str
    sensitivity: Optional[int] = None


class TileChartDataPoint(SQLModel):
    # Using date type for cleaner charting on the frontend potentially
    # Pydantic/FastAPI will serialize this to "YYYY-MM-DD" string
    date: date
    value: Optional[float]


class TileChartData(SQLModel):
    """Data structure for tile chart visualization"""

    data: List[TileChartDataPoint] = Field(default_factory=list)
    prediction: List[TileChartDataPoint] = Field(default_factory=list)


# ============================================================================
# USER MODELS
# ============================================================================


class Organization(SQLModel, table=True):
    """Organization model for database operations"""

    __tablename__ = "organizations"

    id: int = Field(primary_key=True)
    name: str = Field(unique=True)
    logo_url: Optional[str] = None

    # Relationships
    users: List["UserOrganization"] = Relationship(back_populates="organization")
    dashboards: List["Dashboard"] = Relationship(back_populates="organization")
    tiles: List["Tile"] = Relationship(back_populates="organization")


class OrganizationCreate(SQLModel):
    """Model for creating a new organization (API input)"""

    name: str
    logo_url: Optional[str] = None


class OrganizationUpdate(SQLModel):
    """Model for updating an organization (API input)"""

    name: Optional[str] = None
    logo_url: Optional[str] = None


class OrganizationResponse(SQLModel):
    """Model for organization API responses"""

    id: int
    name: str
    logo_url: Optional[str] = None


class OrganizationRole(SQLModel):
    """Model for organization with role information"""

    organization: OrganizationResponse
    role: str


class UserOrganizationCreate(SQLModel):
    """Model for adding a user to an organization (API input)"""

    user_id: int
    organization_id: int
    role: str = "member"


class UserOrganizationUpdate(SQLModel):
    """Model for updating user organization membership (API input)"""

    role: Optional[str] = None


class UserOrganizationResponse(SQLModel):
    """Model for user organization API responses"""

    id: int
    user_id: int
    organization_id: int
    role: str
    joined_at: datetime


class UserOrganizationWithDetails(SQLModel):
    """Model for user organization with organization details"""

    id: int
    organization: OrganizationResponse
    role: str
    joined_at: datetime


class UserOrganization(SQLModel, table=True):
    """Junction table for many-to-many relationship between users and organizations"""

    __tablename__ = "user_organizations"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id")
    organization_id: int = Field(foreign_key="organizations.id")
    role: str = Field(default="member")  # member, admin, owner
    joined_at: datetime = Field(default_factory=lambda: datetime.now())

    # Relationships
    user: "User" = Relationship(back_populates="organizations")
    organization: Organization = Relationship(back_populates="users")


class User(SQLModel, table=True):
    """User model for database operations"""

    __tablename__ = "users"

    id: int = Field(primary_key=True)
    email: str = Field(unique=True)
    username: str = Field(
        unique=True
    )  # OAuth ID (e.g., google-oauth2|102542157529349659533)

    name: str

    theme: str = Field(default="system")
    language: str = Field(default="en")
    timezone: str = Field(default="UTC")
    picture: Optional[str] = None

    # Relationships
    conversations: List["Conversation"] = Relationship(back_populates="user")
    messages: List["Message"] = Relationship(back_populates="user")
    preferences: List["UserPreference"] = Relationship(back_populates="user")
    feedback: List["UserFeedback"] = Relationship(back_populates="user")
    dashboards: List["Dashboard"] = Relationship(back_populates="owner")
    products: List["Product"] = Relationship(back_populates="owner")
    user_dashboard_preferences: List["UserDashboardPreference"] = Relationship(
        back_populates="user"
    )
    user_preferences: List["UserPreferences"] = Relationship(back_populates="user")
    dashboard_shares: List["DashboardShare"] = Relationship(
        back_populates="created_by_user"
    )
    user_activity_stats: List["UserActivityStat"] = Relationship(back_populates="user")
    organizations: List[UserOrganization] = Relationship(back_populates="user")


class UserUpdate(SQLModel):
    """Model for updating user information"""

    name: Optional[str] = None
    theme: Optional[str] = None
    language: Optional[str] = None
    timezone: Optional[str] = None
    picture: Optional[str] = None


class UserRepository(BaseRepository):
    """Repository for User-specific database operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def get_by_username(self, username: str) -> User | None:
        """Get a user by their username"""
        users = await self.find_by(User, username=username)
        return users[0] if users else None

    async def get_user_organizations(self, user_id: int) -> List[Organization]:
        """Get all organizations a user belongs to"""
        statement = (
            select(UserOrganization)
            .where(UserOrganization.user_id == user_id)
            .options(selectinload(UserOrganization.organization))
        )
        result = await self.session.execute(statement)
        user_orgs = result.scalars().all()

        return [
            user_org.organization for user_org in user_orgs if user_org.organization
        ]

    async def add_user_to_organization(
        self, user_id: int, organization_id: int, role: str = "member"
    ) -> UserOrganization:
        """Add a user to an organization"""
        user_org = UserOrganization(
            user_id=user_id, organization_id=organization_id, role=role
        )
        return await self.create(user_org)

    async def remove_user_from_organization(
        self, user_id: int, organization_id: int
    ) -> bool:
        """Remove a user from an organization (hard delete)"""
        user_orgs = await self.find_by(
            UserOrganization, user_id=user_id, organization_id=organization_id
        )
        if user_orgs:
            user_org = user_orgs[0]
            await self.delete(user_org)
            return True
        return False

    async def get_user_organization_role(
        self, user_id: int, organization_id: int
    ) -> Optional[str]:
        """Get the role of a user in a specific organization"""
        user_orgs = await self.find_by(
            UserOrganization, user_id=user_id, organization_id=organization_id
        )
        return user_orgs[0].role if user_orgs else None

    async def update_user_organization_role(
        self, user_id: int, organization_id: int, new_role: str
    ) -> bool:
        """Update the role of a user in an organization"""
        user_orgs = await self.find_by(
            UserOrganization, user_id=user_id, organization_id=organization_id
        )
        if user_orgs:
            user_org = user_orgs[0]
            user_org.role = new_role
            await self.update(user_org)
            return True
        return False

    async def get_user_organizations_with_roles(
        self, user_id: int
    ) -> List[OrganizationRole]:
        """Get all organizations a user belongs to with their roles"""
        statement = (
            select(UserOrganization)
            .where(UserOrganization.user_id == user_id)
            .options(selectinload(UserOrganization.organization))
        )
        result = await self.session.execute(statement)
        user_orgs = result.scalars().all()

        return [
            OrganizationRole(
                organization=user_org.organization,
                role=user_org.role,
            )
            for user_org in user_orgs
            if user_org.organization
        ]

    async def is_user_in_organization(self, user_id: int, organization_id: int) -> bool:
        """Check if a user belongs to a specific organization"""
        user_orgs = await self.find_by(
            UserOrganization, user_id=user_id, organization_id=organization_id
        )
        return len(user_orgs) > 0

    async def is_user_in_organization_by_username(
        self, username: str, organization_id: int
    ) -> bool:
        """Check if a user belongs to a specific organization by username"""
        # First get the user by username to get their ID
        user = await self.get_by_username(username)
        if not user:
            return False

        # Then check if they're in the organization using their ID
        return await self.is_user_in_organization(user.id, organization_id)

    async def update_user(self, user: User, update_data: UserUpdate) -> User:
        """Update user information with the provided data"""
        # Update only the fields that are provided
        if update_data.name is not None:
            user.name = update_data.name
        if update_data.theme is not None:
            user.theme = update_data.theme
        if update_data.language is not None:
            user.language = update_data.language
        if update_data.timezone is not None:
            user.timezone = update_data.timezone
        if update_data.picture is not None:
            user.picture = update_data.picture
        # Use the base repository update method
        return await self.update(user)


class OrganizationRepository(BaseRepository):
    """Repository for Organization-specific database operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def get_by_name(self, name: str) -> Organization | None:
        """Get an organization by its name"""
        organizations = await self.find_by(Organization, name=name)
        return organizations[0] if organizations else None

    async def get_organization_users(self, organization_id: int) -> List[User]:
        """Get all users in an organization"""
        statement = (
            select(UserOrganization)
            .where(UserOrganization.organization_id == organization_id)
            .options(selectinload(UserOrganization.user))
        )
        result = await self.session.execute(statement)
        user_orgs = result.scalars().all()

        return [user_org.user for user_org in user_orgs if user_org.user]

    async def get_organization_users_with_roles(
        self, organization_id: int
    ) -> List[dict]:
        """Get all users in an organization with their roles"""
        statement = (
            select(UserOrganization)
            .where(UserOrganization.organization_id == organization_id)
            .options(selectinload(UserOrganization.user))
        )
        result = await self.session.execute(statement)
        user_orgs = result.scalars().all()

        return [
            {
                "user": user_org.user,
                "role": user_org.role,
                "joined_at": user_org.joined_at,
            }
            for user_org in user_orgs
            if user_org.user
        ]

    async def get_organization_users_by_role(
        self, organization_id: int, role: str
    ) -> List[User]:
        """Get all users in an organization with a specific role"""
        statement = (
            select(UserOrganization)
            .where(
                UserOrganization.organization_id == organization_id,
                UserOrganization.role == role,
            )
            .options(selectinload(UserOrganization.user))
        )
        result = await self.session.execute(statement)
        user_orgs = result.scalars().all()

        return [user_org.user for user_org in user_orgs if user_org.user]


# ============================================================================
# DASHBOARD MODELS
# ============================================================================


class DashboardBase(SQLModel):
    """Base dashboard model"""

    name: str
    description: Optional[str] = None
    is_draft: bool = False
    is_public: bool = False
    image_url: Optional[str] = None  # URL to a background image for the dashboard
    thumbnail_url: Optional[str] = None  # Thumbnail image URL for dashboard card
    color: Optional[str] = None  # Hex color code for dashboard card
    tags: Optional[Set[str]] = Field(
        default=None, sa_column=Column(postgresql.ARRAY(String()))
    )
    meta: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))


class Dashboard(DashboardBase, table=True):
    """Dashboard model for database operations"""

    __tablename__ = "dashboards"

    id: int = Field(primary_key=True)
    owner_id: int = Field(foreign_key="users.id")
    organization_id: Optional[int] = Field(default=None, foreign_key="organizations.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now())

    # Relationships
    owner: User = Relationship(back_populates="dashboards")
    organization: Optional[Organization] = Relationship(back_populates="dashboards")
    tiles: List["DashboardTile"] = Relationship(back_populates="dashboard")
    user_dashboard_preferences: List["UserDashboardPreference"] = Relationship(
        back_populates="dashboard"
    )
    dashboard_shares: List["DashboardShare"] = Relationship(back_populates="dashboard")
    conversations: List["Conversation"] = Relationship(back_populates="dashboard")

    @computed_field
    @property
    def tile_count(self) -> int:
        """Computed field for the number of tiles in this dashboard"""
        return len(self.tiles) if self.tiles else 0

    def has_tile(self, tile_id: int) -> bool:
        """Check if a specific tile is present in this dashboard"""
        return (
            any(tile.tile_id == tile_id for tile in self.tiles) if self.tiles else False
        )

    def get_tile_position(self, tile_id: int) -> Optional[tuple[int, int]]:
        """Get the position of a specific tile in this dashboard"""
        for tile in self.tiles or []:
            if tile.tile_id == tile_id:
                return (tile.position_x, tile.position_y)
        return None


# # TODO: finish splitting this into a different section out of the dashboard model - DashboardUserPreferences?
# class EnhancedDashboard(SQLModel):
#     """Enhanced dashboard with additional display information"""

#     is_pinned: bool = False
#     is_shared: bool = False
#     share_status: Optional[DashboardShareStatus] = None
#     display_order: Optional[int] = None


class DashboardCreate(DashboardBase):
    """Model for creating a new dashboard"""

    owner_id: int
    organization_id: Optional[int] = None


class DashboardUpdate(SQLModel):
    """Model for updating dashboard information"""

    name: Optional[str] = None
    description: Optional[str] = None
    is_draft: Optional[bool] = None
    is_public: Optional[bool] = None
    image_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    color: Optional[str] = None
    tags: Optional[Set[str]] = None
    meta: Optional[Dict[str, Any]] = None


# ============================================================================
# TILE MODELS
# ============================================================================


class TileBase(SQLModel):
    """Base tile model"""

    name: str
    description: Optional[str] = None
    config: Dict[str, Any] = Field(
        default_factory=dict, sa_type=JSON
    )  # Store as Dict to avoid serialization issues
    refresh_interval: Optional[int] = None  # Global refresh interval in seconds
    product_name: Optional[str] = (
        None  # Associated product name for reference and filtering
    )
    reference_metrics: List[ReferenceMetric] = Field(
        default_factory=list, sa_type=JSON
    )  # Reference metrics are now defined directly on the tile
    change_direction: ChangeDirection = (
        ChangeDirection.POSITIVE
    )  # Whether higher values are better or worse
    glow_metric: Optional[ReferenceMetricType] = (
        None  # Reference metric type to use for tile background color
    )
    is_derived: bool = False  # Whether this tile is derived from another tile
    parent_tile_id: Optional[str] = (
        None  # ID of the parent tile if this is a derived tile
    )
    dimension_value: Optional[str] = (
        None  # Specific value of the dimension this derived tile represents
    )
    created_by: Optional[int] = None  # user ID
    meta: Dict[str, Any] = Field(
        default_factory=dict, sa_type=JSON, alias="metadata"
    )  # Custom metadata (owner, team, notes, etc.)
    organization_id: Optional[int] = Field(
        default=None, foreign_key="organizations.id"
    )  # Organization this belongs to
    tags: List[str] = Field(
        default_factory=list, sa_type=JSON
    )  # Optional tags for categorization


class Tile(TileBase, table=True):
    """Tile model for database operations"""

    __tablename__ = "tiles"

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now())

    # Relationships
    organization: Optional[Organization] = Relationship(back_populates="tiles")
    dashboard_tiles: List["DashboardTile"] = Relationship(back_populates="tile")

    @computed_field
    @property
    def dashboard_count(self) -> int:
        """Computed field for the number of dashboards this tile is used in"""
        return len(self.dashboard_tiles) if self.dashboard_tiles else 0

    def get_dashboard_ids(self) -> List[int]:
        """Get all dashboard IDs where this tile is used"""
        return (
            [dt.dashboard_id for dt in self.dashboard_tiles]
            if self.dashboard_tiles
            else []
        )

    def is_used_in_dashboard(self, dashboard_id: int) -> bool:
        """Check if this tile is used in a specific dashboard"""
        return (
            any(dt.dashboard_id == dashboard_id for dt in self.dashboard_tiles)
            if self.dashboard_tiles
            else False
        )


# ============================================================================
# DASHBOARD-TILE MANY-TO-MANY RELATIONSHIP
# ============================================================================
# This section implements a many-to-many relationship between dashboards and tiles
# through the DashboardTile junction table. This allows:
# - A dashboard to contain multiple tiles
# - A tile to be used in multiple dashboards
# - Additional metadata for each dashboard-tile combination (position, size, config)
# - Tracking when tiles are added to dashboards
# ============================================================================


class DashboardTileBase(SQLModel):
    """Base dashboard tile model"""

    title: str
    tile_type: str  # chart, metric, table, etc.
    position_x: int
    position_y: int
    width: int = 1
    height: int = 1
    config: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON)


class DashboardTile(DashboardTileBase, table=True):
    """Dashboard tile model for database operations"""

    __tablename__ = "dashboard_tiles"

    id: Optional[int] = Field(default=None, primary_key=True)
    dashboard_id: int = Field(foreign_key="dashboards.id")
    tile_id: int = Field(foreign_key="tiles.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now())

    # Relationships
    dashboard: Dashboard = Relationship(back_populates="tiles")
    tile: Tile = Relationship(back_populates="dashboard_tiles")


class DashboardTileCreate(DashboardTileBase):
    """Model for creating a new dashboard tile (API input)"""

    dashboard_id: int
    tile_id: int


class DashboardTileUpdate(SQLModel):
    """Model for updating dashboard tile (API input)"""

    title: Optional[str] = None
    tile_type: Optional[str] = None
    position_x: Optional[int] = None
    position_y: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    config: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)


class DashboardTileResponse(DashboardTileBase):
    """Model for dashboard tile API responses"""

    id: int
    dashboard_id: int
    tile_id: int
    created_at: datetime


# ============================================================================
# CONVERSATION MODELS
# ============================================================================


class ConversationBase(SQLModel):
    """Base conversation model"""

    title: Optional[str] = None
    is_active: bool = True


class Conversation(ConversationBase, table=True):
    """Conversation model for database operations"""

    __tablename__ = "conversations"

    id: int = Field(primary_key=True)
    user_id: int = Field(foreign_key="users.id")
    dashboard_id: Optional[int] = Field(default=None, foreign_key="dashboards.id")

    # Relationships
    user: User = Relationship(back_populates="conversations")
    dashboard: Optional["Dashboard"] = Relationship(back_populates="conversations")
    messages: List["Message"] = Relationship(back_populates="conversation")
    feedback: List["UserFeedback"] = Relationship(back_populates="conversation")


class ConversationCreate(ConversationBase):
    """Model for creating a new conversation (API input)"""

    user_id: int
    dashboard_id: Optional[int] = None


class ConversationUpdate(SQLModel):
    """Model for updating conversation (API input)"""

    title: Optional[str] = None
    is_active: Optional[bool] = None


class ConversationResponse(ConversationBase):
    """Model for conversation API responses"""

    id: int
    user_id: int
    dashboard_id: Optional[int] = None


# ============================================================================
# MESSAGE MODELS
# ============================================================================


class MessageBase(SQLModel):
    """Base message model"""

    role: MessageRole  # user, assistant, system, tool
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now())
    tokens_used: Optional[int] = None
    sql_generated: Optional[str] = None
    execution_success: Optional[bool] = None
    processing_time: Optional[float] = None
    retries: Optional[int] = None
    execution_result: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)
    tool_name: Optional[str] = None
    tool_input: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)
    tool_output: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)
    schema_id: Optional[str] = None
    schema_description: Optional[str] = None


class Message(MessageBase, table=True):
    """Message model for database operations"""

    __tablename__ = "messages"

    id: Optional[int] = Field(default=None, primary_key=True)
    conversation_id: int = Field(foreign_key="conversations.id")
    user_id: int = Field(foreign_key="users.id")

    # Relationships
    conversation: Conversation = Relationship(back_populates="messages")
    user: User = Relationship(back_populates="messages")
    feedback: List["UserFeedback"] = Relationship(back_populates="message")


class MessageCreate(MessageBase):
    """Model for creating a new message (API input)"""

    conversation_id: int
    user_id: int


class MessageResponse(MessageBase):
    """Model for message API responses"""

    id: int
    conversation_id: int
    user_id: int


# ============================================================================
# USER PREFERENCE MODELS
# ============================================================================


class UserPreferenceBase(SQLModel):
    """Base user preference model"""

    preference_key: str
    preference_value: str


class UserPreference(UserPreferenceBase, table=True):
    """User preference model for database operations"""

    __tablename__ = "user_preferences"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id")

    # Relationships
    user: User = Relationship(back_populates="preferences")


class UserPreferenceCreate(UserPreferenceBase):
    """Model for creating user preference (API input)"""

    user_id: int


class UserPreferenceUpdate(SQLModel):
    """Model for updating user preference (API input)"""

    preference_value: str


class UserPreferenceResponse(UserPreferenceBase):
    """Model for user preference API responses"""

    id: int
    user_id: int


class UserDashboardPreference(SQLModel, table=True):
    """User-specific preferences for a dashboard"""

    __tablename__ = "user_dashboard_preferences"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id")
    dashboard_id: int = Field(foreign_key="dashboards.id")
    is_pinned: bool = False
    display_order: Optional[int] = None
    color: Optional[str] = None  # Hex color code

    # Relationships
    user: User = Relationship(back_populates="user_dashboard_preferences")
    dashboard: Dashboard = Relationship(back_populates="user_dashboard_preferences")


class UserPreferences(SQLModel, table=True):
    """Global user preferences for dashboard display"""

    __tablename__ = "user_preferences_global"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id")
    default_sort: DashboardSortOption = DashboardSortOption.CREATED_DATE
    default_view: DashboardViewMode = DashboardViewMode.GRID
    show_thumbnails: bool = True

    # Relationships
    user: User = Relationship(back_populates="user_preferences")


# ============================================================================
# USER FEEDBACK MODELS
# ============================================================================


class UserFeedbackBase(SQLModel):
    """Base user feedback model"""

    feedback_type: FeedbackType  # positive, negative
    comment: Optional[str] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now())


class UserFeedback(UserFeedbackBase, table=True):
    """User feedback model for database operations"""

    __tablename__ = "user_feedback"

    id: Optional[int] = Field(default=None, primary_key=True)
    conversation_id: int = Field(foreign_key="conversations.id")
    message_id: int = Field(foreign_key="messages.id")
    user_id: int = Field(foreign_key="users.id")

    # Relationships
    user: User = Relationship(back_populates="feedback")
    conversation: "Conversation" = Relationship(back_populates="feedback")
    message: "Message" = Relationship(back_populates="feedback")


class UserFeedbackCreate(UserFeedbackBase):
    """Model for creating user feedback (API input)"""

    conversation_id: int
    message_id: int
    user_id: int


class UserFeedbackResponse(UserFeedbackBase):
    """Model for user feedback API responses"""

    id: int
    conversation_id: int
    message_id: int
    user_id: int


class Feedback(SQLModel, table=True):
    """Model for storing user feedback."""

    __tablename__ = "feedback"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    page_url: str
    rating: bool  # True for thumbs up, False for thumbs down
    comments: Optional[str] = None
    screenshot_filename: Optional[str] = None  # Store filename/path if saved separately
    user_identifier: Optional[str] = None  # Optional user identifier if available


# ============================================================================
# PRODUCT MODELS
# ============================================================================


class Product(SQLModel, table=True):
    """Data product model"""

    __tablename__ = "products"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    type: str
    domain_id: str
    data_schema: List[SchemaField] = Field(default_factory=list, sa_type=JSON)
    derived_from: List[str] = Field(default_factory=list, sa_type=JSON)
    version: int
    owner_id: int = Field(foreign_key="users.id")
    meta: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON, alias="metadata")
    tags: List[str] = Field(default_factory=list, sa_type=JSON)

    # Relationships
    owner: User = Relationship(back_populates="products")


# ============================================================================
# USER ACTIVITY STATS
# ============================================================================


class UserActivityStat(SQLModel, table=True):
    """Daily statistics for user activity"""

    __tablename__ = "user_activity_stats"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id")
    date: datetime  # Date of the statistics (normalized to day)
    total_conversations: int = 0  # Total conversations for the day
    total_messages: int = 0  # Total messages sent for the day
    total_tokens: int = 0  # Total tokens used for the day
    total_sql_queries: int = 0  # Total SQL queries generated for the day
    successful_queries: int = 0  # Number of successful SQL queries
    failed_queries: int = 0  # Number of failed SQL queries
    total_feedback: int = 0  # Total feedback provided
    positive_feedback: int = 0  # Positive feedback count
    negative_feedback: int = 0  # Negative feedback count
    total_retries: int = 0  # Total number of query retries
    total_processing_time: float = 0  # Total time spent processing queries in seconds
    avg_processing_time: float = 0  # Average time per query in seconds

    # Relationships
    user: User = Relationship(back_populates="user_activity_stats")


# ============================================================================
# DASHBOARD SHARE MODELS
# ============================================================================


class DashboardShare(SQLModel, table=True):
    """Represents a shared dashboard link"""

    __tablename__ = "dashboard_shares"

    id: Optional[int] = Field(default=None, primary_key=True)
    dashboard_id: int = Field(foreign_key="dashboards.id")
    share_token: str = Field(unique=True, index=True)  # Will be generated
    created_by: int = Field(foreign_key="users.id")
    expires_at: Optional[datetime] = None
    is_active: bool = True
    access_count: int = 0

    # Relationships
    dashboard: Dashboard = Relationship(back_populates="dashboard_shares")
    created_by_user: User = Relationship(back_populates="dashboard_shares")


# ============================================================================
# RESPONSE MODELS
# ============================================================================


class DashboardOwner(SQLModel):
    """Owner information for dashboard display"""

    id: int
    name: str
    email: str
    picture: Optional[str] = None


class DashboardShareStatus(SQLModel):
    """Share status for a dashboard"""

    is_shared: bool
    share_url: Optional[str] = None
    expires_at: Optional[datetime] = None


class PopulatedTileData(SQLModel):
    """Data populated for a tile when rendering"""

    value: Optional[float] = None
    quality_score: Optional[float] = None  # Quality score from validation table
    meta: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON, alias="metadata")
    error: Optional[str] = None  # Error message if the tile failed to load
    effective_date: Optional[datetime] = None  # Date for which the value was fetched
    reference_values: List[ReferenceValue] = Field(
        default_factory=list
    )  # Reference values and change percentages
    glow_metric: Optional[ReferenceMetricType] = (
        None  # Reference metric type to use for tile background color
    )


class PopulatedDashboardTile(SQLModel):
    """Dashboard tile with populated data"""

    tile_id: int
    name: Optional[str] = "Unnamed Tile"  # Make name optional with default value
    product_name: Optional[str] = None  # Associated product name
    unit: str = ""  # Unit of measurement
    data: PopulatedTileData
    change_direction: ChangeDirection = ChangeDirection.POSITIVE
    meta: Dict[str, Any] = Field(
        default_factory=dict, sa_type=JSON, alias="metadata"
    )  # Custom metadata (owner, team, notes, etc.)


# TODO: remove this?
class PopulatedDashboard(SQLModel):
    """Dashboard with populated tile data"""

    id: int
    name: str
    description: Optional[str] = None
    is_public: bool = False
    image_url: Optional[str] = None
    tiles: List[PopulatedDashboardTile] = Field(default_factory=list)
    last_refresh: datetime = Field(default_factory=lambda: datetime.now())
    error: Optional[str] = None
    created_by: Optional[int] = None
    meta: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON, alias="metadata")
    organization_id: Optional[int] = None
    tags: Optional[List[str]] = Field(default=None, sa_type=JSON)
    date_visibility: DateVisibility = (
        DateVisibility.SHOW_ALL
    )  # New field with default value

    @computed_field
    @property
    def effective_date(self) -> Optional[datetime]:
        """The latest effective_date among all tiles in the dashboard."""
        latest_date: Optional[datetime] = None
        for tile in self.tiles:
            if tile.data and tile.data.effective_date:
                if latest_date is None or tile.data.effective_date > latest_date:
                    latest_date = tile.data.effective_date
        return latest_date


# class DashboardWithTiles(DashboardResponse):
#     """Dashboard model that includes tiles for API responses"""

#     tiles: List[DashboardTileResponse] = Field(default_factory=list)

#     @computed_field
#     @property
#     def tile_count(self) -> int:
#         """Computed field for the number of tiles"""
#         return len(self.tiles)


# ============================================================================
# SEARCH AND FILTER MODELS
# ============================================================================


class DashboardSearch(SQLModel):
    """Model for dashboard search parameters (API input)"""

    query: Optional[str] = None
    owner_id: Optional[int] = None
    is_public: Optional[bool] = None
    created_after: Optional[date] = None
    created_before: Optional[date] = None
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


# ============================================================================
# GENERIC RESPONSE MODELS
# ============================================================================


class APIResponse(SQLModel, Generic[T]):
    """Generic API response wrapper"""

    success: bool
    data: Optional[T] = None
    message: Optional[str] = None
    errors: Optional[List[str]] = None
