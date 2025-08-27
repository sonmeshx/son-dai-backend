# Import all models to ensure they are registered with SQLModel metadata
from .common import PaginationInfo
from .sql_dashboards import Dashboard
from .sql_dashboards_tiles import DashboardTile
from .sql_metrics import (
    Metric,
    MetricCreate,
    MetricList,
    MetricResponse,
    MetricTile,
    MetricUpdate,
)
from .sql_organisations import Organization
from .sql_tiles import Tile, TileCreate, TileList, TileResponse, TileUpdate
from .sql_users import User
from .sql_users_organizations import UsersOrganizations

# Export all models
__all__ = [
    "User",
    "Organization",
    "UsersOrganizations",
    "Dashboard",
    "Tile",
    "TileCreate",
    "TileList",
    "TileResponse",
    "TileUpdate",
    "DashboardTile",
    "Metric",
    "MetricCreate",
    "MetricList",
    "MetricResponse",
    "MetricTile",
    "MetricUpdate",
    "PaginationInfo",
]
