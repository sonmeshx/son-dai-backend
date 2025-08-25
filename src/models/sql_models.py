# import uuid
# from datetime import date, datetime
# from enum import Enum
# from typing import Any, Dict, Generic, List, Optional, Set, TypeVar

# from pydantic import computed_field
# from sqlalchemy import JSON, select
# from sqlalchemy.ext.asyncio import AsyncSession
# from sqlalchemy.orm import selectinload
# from sqlmodel import Field, Relationship, SQLModel

# from db.database import BaseRepository

# # Type variable for generic models
# T = TypeVar("T")

# # ============================================================================
# # ENUMS
# # ============================================================================


# class MessageRole(str, Enum):
#     """Role of a message in a conversation"""

#     USER = "USER"
#     ASSISTANT = "ASSISTANT"
#     SYSTEM = "SYSTEM"
#     TOOL = "TOOL"


# class FeedbackType(str, Enum):
#     """Type of feedback given by a user"""

#     POSITIVE = "POSITIVE"
#     NEGATIVE = "NEGATIVE"


# class AggregationType(str, Enum):
#     """Type of aggregation to perform"""

#     SUM = "SUM"
#     AVG = "AVG"
#     MIN = "MIN"
#     MAX = "MAX"
#     COUNT = "COUNT"


# class TimeResolution(str, Enum):
#     """Time resolution for metrics"""

#     DAY = "DAY"
#     WEEK = "WEEK"
#     MONTH = "MONTH"


# class ChangeDirection(str, Enum):
#     """Direction of change for metrics"""

#     POSITIVE = "POSITIVE"  # Higher values are better (e.g., sales)
#     NEGATIVE = "NEGATIVE"  # Lower values are better (e.g., incidents)
#     NEUTRAL = "NEUTRAL"  # Direction doesn't matter


# class FilterOperator(str, Enum):
#     """Operators available for filtering data"""

#     EQUALS = "EQUALS"
#     NOT_EQUALS = "NOT_EQUALS"
#     GREATER_THAN = "GREATER_THAN"
#     GREATER_THAN_EQUALS = "GREATER_THAN_EQUALS"
#     LESS_THAN = "LESS_THAN"
#     LESS_THAN_EQUALS = "LESS_THAN_EQUALS"
#     CONTAINS = "CONTAINS"
#     NOT_CONTAINS = "NOT_CONTAINS"
#     IN = "IN"
#     NOT_IN = "NOT_IN"
#     IS_NULL = "IS_NULL"
#     IS_NOT_NULL = "IS_NOT_NULL"
#     STARTS_WITH = "STARTS_WITH"
#     ENDS_WITH = "ENDS_WITH"


# class TimePeriod(str, Enum):
#     """Time period for dashboard data"""

#     DAY = "DAY"
#     WEEK = "WEEK"
#     MONTH = "MONTH"


# class DateVisibility(str, Enum):
#     """Controls whether future dates are shown in the dashboard"""

#     SHOW_ALL = "SHOW_ALL"
#     HIDE_FUTURE = "HIDE_FUTURE"


# class DataType(str, Enum):
#     binary = "BINARY"
#     boolean = "BOOLEAN"
#     bytes = "BYTES"
#     date = "DATE"
#     number = "NUMBER"
#     string = "STRING"
#     struct = "STRUCT"
#     time = "TIME"


# # ============================================================================
# # BASE MODELS
# # ============================================================================


# class ReferenceValue(SQLModel):
#     """An actual reference value with comparison data"""

#     name: str  # Name of the reference metric (e.g., "Yesterday", "Target 90%")
#     type: Optional[ReferenceMetricType] = None  # Type of the reference metric
#     value: Optional[float] = None  # The reference value


# class Filter(SQLModel):
#     """Filter configuration for a tile metric"""

#     operator: FilterOperator = FilterOperator.EQUALS
#     value: Any


# class TileConfig(SQLModel):
#     """
#     Configuration for a tile metric, directly embedded in the Tile model.
#     Combines both table configuration and metric display configuration.
#     """

#     # Table configuration properties
#     table_name: str
#     product_name: Optional[str] = (
#         None  # Associated product name for reference and filtering
#     )
#     catalog: str = "iceberg"  # Trino catalog name
#     db_schema: str = "foundation"  # Schema name in the catalog
#     date_column: str
#     value_column: str
#     quality_table_suffix: str = (
#         "_validations"  # Suffix for quality table (e.g. _global_weather_validations)
#     )
#     aggregation: AggregationType
#     glow_metric: Optional[ReferenceMetricType] = (
#         None  # Reference metric type to use for tile background color
#     )
#     filters: Dict[str, Any] = Field(
#         default_factory=dict, sa_type=JSON
#     )  # Additional filters for the query

#     # Field for derived tiles functionality
#     secondary_dimension: Optional[str] = (
#         None  # Secondary dimension to group by (for derived tiles)
#     )
#     derived_values: List[str] = Field(
#         default_factory=list
#     )  # Values of secondary dimension to create derived tiles for

#     # Metric configuration properties
#     time_resolution: TimeResolution = TimeResolution.DAY
#     format: str = "number"
#     unit: str = ""
#     change_direction: ChangeDirection = (
#         ChangeDirection.POSITIVE
#     )  # Whether higher values are better or worse
#     options: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)


# class SchemaField(SQLModel):
#     name: str
#     data_type: DataType
#     classification: Optional[int] = None
#     description: Optional[str] = None
#     primary: bool
#     optional: bool
#     meta: str
#     sensitivity: Optional[int] = None


# class TileChartDataPoint(SQLModel):
#     # Using date type for cleaner charting on the frontend potentially
#     # Pydantic/FastAPI will serialize this to "YYYY-MM-DD" string
#     date: date
#     value: Optional[float]


# class TileChartData(SQLModel):
#     """Data structure for tile chart visualization"""

#     data: List[TileChartDataPoint] = Field(default_factory=list)
#     prediction: List[TileChartDataPoint] = Field(default_factory=list)


# # # TODO: finish splitting this into a different section out of the dashboard model - DashboardUserPreferences?
# # class EnhancedDashboard(SQLModel):
# #     """Enhanced dashboard with additional display information"""

# #     is_pinned: bool = False
# #     is_shared: bool = False
# #     share_status: Optional[DashboardShareStatus] = None
# #     display_order: Optional[int] = None


# class DashboardUpdate(SQLModel):
#     """Model for updating dashboard information"""

#     name: Optional[str] = None
#     description: Optional[str] = None
#     is_draft: Optional[bool] = None
#     is_public: Optional[bool] = None
#     image_url: Optional[str] = None
#     thumbnail_url: Optional[str] = None
#     color: Optional[str] = None
#     tags: Optional[Set[str]] = None
#     meta: Optional[Dict[str, Any]] = None


# # ============================================================================
# # CONVERSATION MODELS
# # ============================================================================


# class ConversationBase(SQLModel):
#     """Base conversation model"""

#     title: Optional[str] = None
#     is_active: bool = True


# class Conversation(ConversationBase, table=True):
#     """Conversation model for database operations"""

#     __tablename__ = "conversations"

#     id: int = Field(primary_key=True)
#     user_id: int = Field(foreign_key="users.id")
#     dashboard_id: Optional[int] = Field(default=None, foreign_key="dashboards.id")

#     # Relationships
#     user: User = Relationship(back_populates="conversations")
#     dashboard: Optional["Dashboard"] = Relationship(back_populates="conversations")
#     messages: List["Message"] = Relationship(back_populates="conversation")
#     feedback: List["UserFeedback"] = Relationship(back_populates="conversation")


# class ConversationCreate(ConversationBase):
#     """Model for creating a new conversation (API input)"""

#     user_id: int
#     dashboard_id: Optional[int] = None


# class ConversationUpdate(SQLModel):
#     """Model for updating conversation (API input)"""

#     title: Optional[str] = None
#     is_active: Optional[bool] = None


# class ConversationResponse(ConversationBase):
#     """Model for conversation API responses"""

#     id: int
#     user_id: int
#     dashboard_id: Optional[int] = None


# # ============================================================================
# # MESSAGE MODELS
# # ============================================================================


# class MessageBase(SQLModel):
#     """Base message model"""

#     role: MessageRole  # user, assistant, system, tool
#     content: str
#     timestamp: datetime = Field(default_factory=lambda: datetime.now())
#     tokens_used: Optional[int] = None
#     sql_generated: Optional[str] = None
#     execution_success: Optional[bool] = None
#     processing_time: Optional[float] = None
#     retries: Optional[int] = None
#     execution_result: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)
#     tool_name: Optional[str] = None
#     tool_input: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)
#     tool_output: Optional[Dict[str, Any]] = Field(default=None, sa_type=JSON)
#     schema_id: Optional[str] = None
#     schema_description: Optional[str] = None


# class Message(MessageBase, table=True):
#     """Message model for database operations"""

#     __tablename__ = "messages"

#     id: Optional[int] = Field(default=None, primary_key=True)
#     conversation_id: int = Field(foreign_key="conversations.id")
#     user_id: int = Field(foreign_key="users.id")

#     # Relationships
#     conversation: Conversation = Relationship(back_populates="messages")
#     user: User = Relationship(back_populates="messages")
#     feedback: List["UserFeedback"] = Relationship(back_populates="message")


# class MessageCreate(MessageBase):
#     """Model for creating a new message (API input)"""

#     conversation_id: int
#     user_id: int


# class MessageResponse(MessageBase):
#     """Model for message API responses"""

#     id: int
#     conversation_id: int
#     user_id: int


# # ============================================================================
# # USER PREFERENCE MODELS
# # ============================================================================


# class UserPreferenceBase(SQLModel):
#     """Base user preference model"""

#     preference_key: str
#     preference_value: str


# class UserPreference(UserPreferenceBase, table=True):
#     """User preference model for database operations"""

#     __tablename__ = "user_preferences"

#     id: Optional[int] = Field(default=None, primary_key=True)
#     user_id: int = Field(foreign_key="users.id")

#     # Relationships
#     user: User = Relationship(back_populates="preferences")


# class UserPreferenceCreate(UserPreferenceBase):
#     """Model for creating user preference (API input)"""

#     user_id: int


# class UserPreferenceUpdate(SQLModel):
#     """Model for updating user preference (API input)"""

#     preference_value: str


# class UserPreferenceResponse(UserPreferenceBase):
#     """Model for user preference API responses"""

#     id: int
#     user_id: int


# class UserDashboardPreference(SQLModel, table=True):
#     """User-specific preferences for a dashboard"""

#     __tablename__ = "user_dashboard_preferences"

#     id: Optional[int] = Field(default=None, primary_key=True)
#     user_id: int = Field(foreign_key="users.id")
#     dashboard_id: int = Field(foreign_key="dashboards.id")
#     is_pinned: bool = False
#     display_order: Optional[int] = None
#     color: Optional[str] = None  # Hex color code

#     # Relationships
#     user: User = Relationship(back_populates="user_dashboard_preferences")
#     dashboard: Dashboard = Relationship(back_populates="user_dashboard_preferences")


# class UserPreferences(SQLModel, table=True):
#     """Global user preferences for dashboard display"""

#     __tablename__ = "user_preferences_global"

#     id: Optional[int] = Field(default=None, primary_key=True)
#     user_id: int = Field(foreign_key="users.id")
#     default_sort: DashboardSortOption = DashboardSortOption.CREATED_DATE
#     default_view: DashboardViewMode = DashboardViewMode.GRID
#     show_thumbnails: bool = True

#     # Relationships
#     user: User = Relationship(back_populates="user_preferences")


# # ============================================================================
# # USER FEEDBACK MODELS
# # ============================================================================


# class UserFeedbackBase(SQLModel):
#     """Base user feedback model"""

#     feedback_type: FeedbackType  # positive, negative
#     comment: Optional[str] = None
#     timestamp: datetime = Field(default_factory=lambda: datetime.now())


# class UserFeedback(UserFeedbackBase, table=True):
#     """User feedback model for database operations"""

#     __tablename__ = "user_feedback"

#     id: Optional[int] = Field(default=None, primary_key=True)
#     conversation_id: int = Field(foreign_key="conversations.id")
#     message_id: int = Field(foreign_key="messages.id")
#     user_id: int = Field(foreign_key="users.id")

#     # Relationships
#     user: User = Relationship(back_populates="feedback")
#     conversation: "Conversation" = Relationship(back_populates="feedback")
#     message: "Message" = Relationship(back_populates="feedback")


# class UserFeedbackCreate(UserFeedbackBase):
#     """Model for creating user feedback (API input)"""

#     conversation_id: int
#     message_id: int
#     user_id: int


# class UserFeedbackResponse(UserFeedbackBase):
#     """Model for user feedback API responses"""

#     id: int
#     conversation_id: int
#     message_id: int
#     user_id: int


# class Feedback(SQLModel, table=True):
#     """Model for storing user feedback."""

#     __tablename__ = "feedback"

#     id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
#     page_url: str
#     rating: bool  # True for thumbs up, False for thumbs down
#     comments: Optional[str] = None
#     screenshot_filename: Optional[str] = None  # Store filename/path if saved separately
#     user_identifier: Optional[str] = None  # Optional user identifier if available


# # ============================================================================
# # PRODUCT MODELS
# # ============================================================================


# class Product(SQLModel, table=True):
#     """Data product model"""

#     __tablename__ = "products"

#     id: Optional[int] = Field(default=None, primary_key=True)
#     name: str
#     type: str
#     domain_id: str
#     data_schema: List[SchemaField] = Field(default_factory=list, sa_type=JSON)
#     derived_from: List[str] = Field(default_factory=list, sa_type=JSON)
#     version: int
#     owner_id: int = Field(foreign_key="users.id")
#     meta: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON, alias="metadata")
#     tags: List[str] = Field(default_factory=list, sa_type=JSON)

#     # Relationships
#     owner: User = Relationship(back_populates="products")


# # ============================================================================
# # USER ACTIVITY STATS
# # ============================================================================


# class UserActivityStat(SQLModel, table=True):
#     """Daily statistics for user activity"""

#     __tablename__ = "user_activity_stats"

#     id: Optional[int] = Field(default=None, primary_key=True)
#     user_id: int = Field(foreign_key="users.id")
#     date: datetime  # Date of the statistics (normalized to day)
#     total_conversations: int = 0  # Total conversations for the day
#     total_messages: int = 0  # Total messages sent for the day
#     total_tokens: int = 0  # Total tokens used for the day
#     total_sql_queries: int = 0  # Total SQL queries generated for the day
#     successful_queries: int = 0  # Number of successful SQL queries
#     failed_queries: int = 0  # Number of failed SQL queries
#     total_feedback: int = 0  # Total feedback provided
#     positive_feedback: int = 0  # Positive feedback count
#     negative_feedback: int = 0  # Negative feedback count
#     total_retries: int = 0  # Total number of query retries
#     total_processing_time: float = 0  # Total time spent processing queries in seconds
#     avg_processing_time: float = 0  # Average time per query in seconds

#     # Relationships
#     user: User = Relationship(back_populates="user_activity_stats")


# # ============================================================================
# # DASHBOARD SHARE MODELS
# # ============================================================================


# class DashboardShare(SQLModel, table=True):
#     """Represents a shared dashboard link"""

#     __tablename__ = "dashboard_shares"

#     id: Optional[int] = Field(default=None, primary_key=True)
#     dashboard_id: int = Field(foreign_key="dashboards.id")
#     share_token: str = Field(unique=True, index=True)  # Will be generated
#     created_by: int = Field(foreign_key="users.id")
#     expires_at: Optional[datetime] = None
#     is_active: bool = True
#     access_count: int = 0

#     # Relationships
#     dashboard: Dashboard = Relationship(back_populates="dashboard_shares")
#     created_by_user: User = Relationship(back_populates="dashboard_shares")


# # ============================================================================
# # RESPONSE MODELS
# # ============================================================================


# class DashboardOwner(SQLModel):
#     """Owner information for dashboard display"""

#     id: int
#     name: str
#     email: str
#     picture: Optional[str] = None


# class DashboardShareStatus(SQLModel):
#     """Share status for a dashboard"""

#     is_shared: bool
#     share_url: Optional[str] = None
#     expires_at: Optional[datetime] = None


# class PopulatedTileData(SQLModel):
#     """Data populated for a tile when rendering"""

#     value: Optional[float] = None
#     quality_score: Optional[float] = None  # Quality score from validation table
#     meta: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON, alias="metadata")
#     error: Optional[str] = None  # Error message if the tile failed to load
#     effective_date: Optional[datetime] = None  # Date for which the value was fetched
#     reference_values: List[ReferenceValue] = Field(
#         default_factory=list
#     )  # Reference values and change percentages
#     glow_metric: Optional[ReferenceMetricType] = (
#         None  # Reference metric type to use for tile background color
#     )


# class PopulatedDashboardTile(SQLModel):
#     """Dashboard tile with populated data"""

#     tile_id: int
#     name: Optional[str] = "Unnamed Tile"  # Make name optional with default value
#     product_name: Optional[str] = None  # Associated product name
#     unit: str = ""  # Unit of measurement
#     data: PopulatedTileData
#     change_direction: ChangeDirection = ChangeDirection.POSITIVE
#     meta: Dict[str, Any] = Field(
#         default_factory=dict, sa_type=JSON, alias="metadata"
#     )  # Custom metadata (owner, team, notes, etc.)


# # TODO: remove this?
# class PopulatedDashboard(SQLModel):
#     """Dashboard with populated tile data"""

#     id: int
#     name: str
#     description: Optional[str] = None
#     is_public: bool = False
#     image_url: Optional[str] = None
#     tiles: List[PopulatedDashboardTile] = Field(default_factory=list)
#     last_refresh: datetime = Field(default_factory=lambda: datetime.now())
#     error: Optional[str] = None
#     created_by: Optional[int] = None
#     meta: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON, alias="metadata")
#     organization_id: Optional[int] = None
#     tags: Optional[List[str]] = Field(default=None, sa_type=JSON)
#     date_visibility: DateVisibility = (
#         DateVisibility.SHOW_ALL
#     )  # New field with default value

#     @computed_field
#     @property
#     def effective_date(self) -> Optional[datetime]:
#         """The latest effective_date among all tiles in the dashboard."""
#         latest_date: Optional[datetime] = None
#         for tile in self.tiles:
#             if tile.data and tile.data.effective_date:
#                 if latest_date is None or tile.data.effective_date > latest_date:
#                     latest_date = tile.data.effective_date
#         return latest_date


# # class DashboardWithTiles(DashboardResponse):
# #     """Dashboard model that includes tiles for API responses"""

# #     tiles: List[DashboardTileResponse] = Field(default_factory=list)

# #     @computed_field
# #     @property
# #     def tile_count(self) -> int:
# #         """Computed field for the number of tiles"""
# #         return len(self.tiles)


# # ============================================================================
# # SEARCH AND FILTER MODELS
# # ============================================================================


# class DashboardSearch(SQLModel):
#     """Model for dashboard search parameters (API input)"""

#     query: Optional[str] = None
#     owner_id: Optional[int] = None
#     is_public: Optional[bool] = None
#     created_after: Optional[date] = None
#     created_before: Optional[date] = None
#     limit: int = Field(default=20, ge=1, le=100)
#     offset: int = Field(default=0, ge=0)


# # ============================================================================
# # GENERIC RESPONSE MODELS
# # ============================================================================


# class APIResponse(SQLModel, Generic[T]):
#     """Generic API response wrapper"""

#     success: bool
#     data: Optional[T] = None
#     message: Optional[str] = None
#     errors: Optional[List[str]] = None


# class OrganizationRole(SQLModel):
#     """Model for organization with role information"""

#     organization: OrganizationResponse
#     role: str


# class OrganizationUpdate(SQLModel):
#     """Model for updating an organization (API input)"""

#     name: Optional[str] = None
#     logo_url: Optional[str] = None


# class UserOrganizationCreate(SQLModel):
#     """Model for adding a user to an organization (API input)"""

#     user_id: int
#     organization_id: int
#     role: str = "member"


# class UserOrganizationUpdate(SQLModel):
#     """Model for updating user organization membership (API input)"""

#     role: Optional[str] = None


# class UserOrganizationResponse(SQLModel):
#     """Model for user organization API responses"""

#     id: int
#     user_id: int
#     organization_id: int
#     role: str
#     joined_at: datetime


# class UserOrganizationWithDetails(SQLModel):
#     """Model for user organization with organization details"""

#     id: int
#     organization: OrganizationResponse
#     role: str
#     joined_at: datetime


# class UserRole(SQLModel):
#     """Model for user with role information in an organization"""

#     user: "User"
#     role: str
#     joined_at: datetime


# class OrganizationRepository(BaseRepository):
#     """Repository for Organization-specific database operations"""

#     def __init__(self, session: AsyncSession):
#         super().__init__(session)

#     async def get_by_name(self, name: str) -> Organization | None:
#         """Get an organization by its name"""
#         organizations = await self.find_by(Organization, name=name)
#         return organizations[0] if organizations else None

#     async def get_organization_users(self, organization_id: int) -> List["User"]:
#         """Get all users in an organization"""
#         statement = (
#             select(UserOrganization)
#             .where(UserOrganization.organization_id == organization_id)
#             .options(selectinload(UserOrganization.user))
#         )
#         result = await self.session.execute(statement)
#         user_orgs = result.scalars().all()

#         return [user_org.user for user_org in user_orgs if user_org.user]

#     async def get_organization_users_with_roles(
#         self, organization_id: int
#     ) -> List[dict]:
#         """Get all users in an organization with their roles"""
#         statement = (
#             select(UserOrganization)
#             .where(UserOrganization.organization_id == organization_id)
#             .options(selectinload(UserOrganization.user))
#         )
#         result = await self.session.execute(statement)
#         user_orgs = result.scalars().all()

#         return [
#             {
#                 "user": user_org.user,
#                 "role": user_org.role,
#                 "joined_at": user_org.joined_at,
#             }
#             for user_org in user_orgs
#             if user_org.user
#         ]

#     async def get_organization_users_by_role(
#         self, organization_id: int, role: str
#     ) -> List["User"]:
#         """Get all users in an organization with a specific role"""
#         statement = (
#             select(UserOrganization)
#             .where(
#                 UserOrganization.organization_id == organization_id,
#                 UserOrganization.role == role,
#             )
#             .options(selectinload(UserOrganization.user))
#         )
#         result = await self.session.execute(statement)
#         user_orgs = result.scalars().all()

#         return [user_org.user for user_org in user_orgs if user_org.user]

#     async def get_organization_users_with_roles_structured(
#         self, organization_id: int
#     ) -> List[UserRole]:
#         """Get all users in an organization with their roles using UserRole model"""
#         statement = (
#             select(UserOrganization)
#             .where(UserOrganization.organization_id == organization_id)
#             .options(selectinload(UserOrganization.user))
#         )
#         result = await self.session.execute(statement)
#         user_orgs = result.scalars().all()

#         return [
#             UserRole(
#                 user=user_org.user,
#                 role=user_org.role,
#                 joined_at=user_org.joined_at,
#             )
#             for user_org in user_orgs
#             if user_org.user
#         ]

#     async def user_has_role_in_organization(
#         self, user_id: int, organization_id: int, role: str
#     ) -> bool:
#         """Check if a user has a specific role in an organization"""
#         statement = select(UserOrganization).where(
#             UserOrganization.user_id == user_id,
#             UserOrganization.organization_id == organization_id,
#             UserOrganization.role == role,
#         )
#         result = await self.session.execute(statement)
#         return result.scalar_one_or_none() is not None


# # TODO review
