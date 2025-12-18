# Import all models to ensure they are registered with SQLModel metadata
# This is required for Alembic to detect table changes

# Import existing models
from .sql_conversations import (
    Conversation,
    ConversationCreate,
    ConversationUpdate,
    ConversationResponse,
    ConversationDetailResponse,
)
from .sql_conversation_messages import (
    ConversationMessage,
    ConversationMessageCreate,
    ConversationMessageResponse,
    MessageRole,
)
from .sql_conversation_artifacts import (
    ConversationArtifact,
    ConversationArtifactCreate,
    ConversationArtifactResponse,
    ArtifactType,
)
from .sql_dashboards import (
    Dashboard,
    DashboardCreate,
    DashboardList,
    DashboardResponse,
    DashboardUpdate,
)
from .sql_dashboards_tiles import (
    DashboardTile,
    DashboardTilesUpdateRequest,
    DashboardTileUpdate,
)
from .sql_data_cache import (
    DataCache,
    DataCacheCreate,
    DataCacheResponse,
    DataCacheUpdate,
)
from .sql_metric_value import MetricValue
from .sql_metrics import Metric, MetricCreate, MetricList, MetricResponse, MetricUpdate
from .sql_metrics_tile import MetricTile, TileWithMetricsResponse
from .sql_organisations import Organization, OrganizationCreate
from .sql_product import Product, ProductPaginatedResponse

# Import new models for data reading endpoints
from .sql_task_registry import (
    TaskRegistry,
    TaskRegistryCreate,
    TaskRegistryResponse,
    TaskRegistryUpdate,
    TaskResponse,
)
from .sql_tiles import Tile, TileCreate, TileList, TileResponse, TileUpdate
from .sql_users import User, UserUpdate
from .sql_users_organizations import UsersOrganizations
from .sql_user_dashboard_preferences import (
    UserDashboardPreference,
    UserDashboardPreferenceCreate,
    UserDashboardPreferenceUpdate,
    UserDashboardPreferenceResponse,
)
from .sql_user_tile_metric_preference import (
    UserTileMetricPreference,
    UserTileMetricPreferenceCreate,
    UserTileMetricPreferenceUpdate,
    UserMetricOrderUpdate,
    UserMetricOrderUpdateRequest,
    UserMetricOrderResponse,
)
from .sql_user_preferences import (
    UserPreferences,
    UserPreferencesUpdate,
    UserPreferencesResponse,
)
from .sql_dashboard_shares import (
    DashboardShare,
    DashboardShareCreate,
    DashboardShareResponse,
)

# Export all models
__all__ = [
    # Conversation models
    "Conversation",
    "ConversationCreate",
    "ConversationUpdate",
    "ConversationResponse",
    "ConversationDetailResponse",
    "ConversationMessage",
    "ConversationMessageCreate",
    "ConversationMessageResponse",
    "MessageRole",
    "ConversationArtifact",
    "ConversationArtifactCreate",
    "ConversationArtifactResponse",
    "ArtifactType",
    # Existing models
    "Dashboard",
    "DashboardCreate",
    "DashboardUpdate",
    "DashboardResponse",
    "DashboardList",
    "Metric",
    "MetricCreate",
    "MetricUpdate",
    "MetricList",
    "MetricResponse",
    "MetricTile",
    "TileWithMetricsResponse",
    "MetricValue",
    "Organization",
    "OrganizationCreate",
    "Product",
    "ProductPaginatedResponse",
    "Tile",
    "TileCreate",
    "TileUpdate",
    "TileResponse",
    "TileList",
    "User",
    "UserUpdate",
    "UsersOrganizations",
    "DashboardTile",
    "DashboardTileUpdate",
    "DashboardTilesUpdateRequest",
    # New models for data reading endpoints
    "TaskRegistry",
    "TaskRegistryCreate",
    "TaskRegistryUpdate",
    "TaskRegistryResponse",
    "DataCache",
    "DataCacheCreate",
    "DataCacheUpdate",
    "DataCacheResponse",
    "TaskResponse",
    "UserDashboardPreference",
    "UserDashboardPreferenceCreate",
    "UserDashboardPreferenceUpdate",
    "UserDashboardPreferenceResponse",
    "UserTileMetricPreference",
    "UserTileMetricPreferenceCreate",
    "UserTileMetricPreferenceUpdate",
    "UserMetricOrderUpdate",
    "UserMetricOrderUpdateRequest",
    "UserMetricOrderResponse",
    "UserPreferences",
    "UserPreferencesUpdate",
    "UserPreferencesResponse",
    "DashboardShare",
    "DashboardShareCreate",
    "DashboardShareResponse",
]
