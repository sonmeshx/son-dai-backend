# Import all models to ensure they are registered with SQLModel metadata
# This is required for Alembic to detect table changes

from .data_query import (
    DateRange,
    MetricQueryParams,
    MetricQueryRequest,
    MetricValueResponse,
    MetricValueUpdate,
    TaskResponse,
    UpdateResponse,
)

# Import existing models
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
from .sql_metric_cache import (
    MetricCache,
    MetricCacheCreate,
    MetricCacheResponse,
    MetricCacheUpdate,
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
)
from .sql_tiles import Tile, TileCreate, TileList, TileResponse, TileUpdate
from .sql_users import User, UserUpdate
from .sql_users_organizations import UsersOrganizations

# Export all models
__all__ = [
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
    "MetricCache",
    "MetricCacheCreate",
    "MetricCacheUpdate",
    "MetricCacheResponse",
    "DateRange",
    "MetricQueryParams",
    "MetricQueryRequest",
    "TaskResponse",
    "MetricValueUpdate",
    "MetricValueResponse",
    "UpdateResponse",
]
