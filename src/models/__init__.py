# Import all models to ensure they are registered with SQLModel metadata
from .sql_dashboards import Dashboard
from .sql_dashboards_tiles import DashboardTile
from .sql_organisations import Organization
from .sql_pagination import PaginationInfo
from .sql_reference_metrics import ReferenceMetric
from .sql_tiles import Tile
from .sql_users import User
from .sql_users_organizations import UsersOrganizations

# Export all models
__all__ = [
    "User",
    "Organization",
    "UsersOrganizations",
    "Dashboard",
    "Tile",
    "DashboardTile",
    "ReferenceMetric",
    "PaginationInfo",
]
