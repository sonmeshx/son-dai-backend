# SQLModel Models - Primary models for database operations and API validation
from .sql_models import (
    # Enums
    MessageRole, FeedbackType, AggregationType, TimeResolution, ChangeDirection,
    ReferenceMetricType, FilterOperator, TimePeriod, DateVisibility, DataType,
    DashboardSortOption, DashboardViewMode,
    
    # Base Models
    ReferenceMetric, ReferenceValue, Filter, TileConfig, SchemaField,
    TileChartDataPoint, TileChartData,
    
    # User Models
    User, UserCreate, UserUpdate, UserResponse,
    
    # Dashboard Models
    Dashboard, DashboardCreate, DashboardUpdate, DashboardResponse,
    
    # Tile Models
    Tile, TileBase, DashboardTile, DashboardTileCreate, DashboardTileUpdate, DashboardTileResponse,
    
    # Conversation Models
    Conversation, ConversationCreate, ConversationUpdate, ConversationResponse,
    
    # Message Models
    Message, MessageCreate, MessageResponse,
    
    # User Preference Models
    UserPreference, UserPreferenceCreate, UserPreferenceUpdate, UserResponse,
    UserDashboardPreference, UserPreferences,
    
    # User Feedback Models
    UserFeedback, UserFeedbackCreate, UserFeedbackResponse, Feedback,
    
    # Product Models
    Product,
    
    # User Activity Stats
    UserActivityStat,
    
    # Dashboard Share Models
    DashboardShare,
    
    # Response Models
    DashboardOwner, DashboardShareStatus, EnhancedDashboard, DashboardListResponse,
    PopulatedTileData, PopulatedDashboardTile, PopulatedDashboard, DashboardWithTiles,
    
    # Search and Filter Models
    DashboardSearch, BulkDashboardUpdate,
    
    # Generic Response Models
    APIResponse, PaginatedResponse,
)

# Export all SQLModel models as the primary interface
__all__ = [
    # SQLModel Models (Primary)
    "MessageRole", "FeedbackType", "AggregationType", "TimeResolution", "ChangeDirection",
    "ReferenceMetricType", "FilterOperator", "TimePeriod", "DateVisibility", "DataType",
    "DashboardSortOption", "DashboardViewMode",
    "ReferenceMetric", "ReferenceValue", "Filter", "TileConfig", "SchemaField",
    "TileChartDataPoint", "TileChartData",
    "User", "UserCreate", "UserUpdate", "UserResponse",
    "Dashboard", "DashboardCreate", "DashboardUpdate", "DashboardResponse",
    "Tile", "TileBase", "DashboardTile", "DashboardTileCreate", "DashboardTileUpdate", "DashboardTileResponse",
    "Conversation", "ConversationCreate", "ConversationUpdate", "ConversationResponse",
    "Message", "MessageCreate", "MessageResponse",
    "UserPreference", "UserPreferenceCreate", "UserPreferenceUpdate", "UserResponse",
    "UserDashboardPreference", "UserPreferences",
    "UserFeedback", "UserFeedbackCreate", "UserFeedbackResponse", "Feedback",
    "Product", "UserActivityStat", "DashboardShare",
    "DashboardOwner", "DashboardShareStatus", "EnhancedDashboard", "DashboardListResponse",
    "PopulatedTileData", "PopulatedDashboardTile", "PopulatedDashboard", "DashboardWithTiles",
    "DashboardSearch", "BulkDashboardUpdate",
    "APIResponse", "PaginatedResponse",
]

# Version information
__version__ = "2.0.0"
__status__ = "sqlmodel_only"
