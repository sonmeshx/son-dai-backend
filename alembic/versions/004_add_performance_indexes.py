"""Add performance indexes for tiles and metrics

Revision ID: 004_add_performance_indexes
Revises: 003_add_conversation_tables
Create Date: 2025-01-10 00:00:00.000000

This migration adds database indexes to improve query performance for:
- Tile and metric lookups by organization/owner
- Filtered queries on common columns
- Full-text search on tile names
- Sorting by created_at timestamps
- Junction table joins
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '004_add_performance_indexes'
down_revision = '003_add_conversation_tables'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add performance indexes to tiles, metrics, and junction tables"""

    # Disable transaction for CONCURRENTLY operations
    connection = op.get_bind()
    # Commit any existing transaction before setting AUTOCOMMIT
    if connection.in_transaction():
        connection.commit()
    connection.execution_options(isolation_level="AUTOCOMMIT")

    # Helper function to create index if it doesn't exist
    def create_index_if_not_exists(index_name, table_name, columns, **kwargs):
        """Create index only if table and index don't already exist"""
        # Check if table exists
        table_check = connection.execute(sa.text(
            f"SELECT 1 FROM information_schema.tables WHERE table_name = '{table_name}'"
        ))
        if not table_check.fetchone():
            return  # Skip if table doesn't exist

        # Check if index exists
        index_check = connection.execute(sa.text(
            f"SELECT 1 FROM pg_indexes WHERE indexname = '{index_name}'"
        ))
        if not index_check.fetchone():
            op.create_index(index_name, table_name, columns, **kwargs)

    # ====================
    # TILES TABLE INDEXES
    # ====================

    # Index for filtering tiles by organization (very common query)
    create_index_if_not_exists(
        'idx_tile_organization_id',
        'tile',
        ['organization_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Index for filtering tiles by owner
    create_index_if_not_exists(
        'idx_tile_owner_id',
        'tile',
        ['owner_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Index for sorting tiles by creation date (used in get_by_organization)
    create_index_if_not_exists(
        'idx_tile_created_at',
        'tile',
        ['created_at'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Composite index for organization + created_at (optimizes common query pattern)
    create_index_if_not_exists(
        'idx_tile_org_created',
        'tile',
        ['organization_id', 'created_at'],
        unique=False,
        postgresql_concurrently=True,
    )

    # GIN index for full-text search on tile names (for ILIKE queries)
    # Note: Requires pg_trgm extension
    op.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
    create_index_if_not_exists(
        'idx_tile_name_trgm',
        'tile',
        ['name'],
        unique=False,
        postgresql_using='gin',
        postgresql_ops={'name': 'gin_trgm_ops'},
    )

    # ====================
    # METRICS TABLE INDEXES
    # ====================

    # Index for filtering metrics by owner
    create_index_if_not_exists(
        'idx_metric_owner_id',
        'metric',
        ['owner_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Index for filtering metrics by type
    create_index_if_not_exists(
        'idx_metric_type',
        'metric',
        ['type'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Index for sorting metrics by creation date
    create_index_if_not_exists(
        'idx_metric_created_at',
        'metric',
        ['created_at'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Composite index for owner + created_at
    create_index_if_not_exists(
        'idx_metric_owner_created',
        'metric',
        ['owner_id', 'created_at'],
        unique=False,
        postgresql_concurrently=True,
    )

    # GIN index for full-text search on metric names
    create_index_if_not_exists(
        'idx_metric_name_trgm',
        'metric',
        ['name'],
        unique=False,
        postgresql_using='gin',
        postgresql_ops={'name': 'gin_trgm_ops'},
    )

    # ====================
    # METRIC_TILE TABLE INDEXES (Junction Table)
    # ====================

    # Index for finding all metrics for a tile (very common)
    create_index_if_not_exists(
        'idx_metric_tile_tile_id',
        'metric_tile',
        ['tile_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Index for finding all tiles for a metric
    create_index_if_not_exists(
        'idx_metric_tile_metric_id',
        'metric_tile',
        ['metric_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Composite index for tile + order (optimizes ordered metric retrieval)
    create_index_if_not_exists(
        'idx_metric_tile_tile_order',
        'metric_tile',
        ['tile_id', 'order'],
        unique=False,
        postgresql_concurrently=True,
    )

    # ====================
    # DASHBOARD_TILE TABLE INDEXES (Junction Table)
    # ====================

    # Index for finding all tiles in a dashboard
    create_index_if_not_exists(
        'idx_dashboard_tile_dashboard_id',
        'dashboard_tile',
        ['dashboard_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Index for finding all dashboards containing a tile
    create_index_if_not_exists(
        'idx_dashboard_tile_tile_id',
        'dashboard_tile',
        ['tile_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # ====================
    # USERS_ORGANIZATIONS TABLE INDEXES (CRITICAL for Authorization)
    # ====================

    # Index for checking user's organizations (very common)
    create_index_if_not_exists(
        'idx_users_orgs_user_id',
        'users_organizations',
        ['user_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Index for checking organization's users
    create_index_if_not_exists(
        'idx_users_orgs_org_id',
        'users_organizations',
        ['organization_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Composite index for authorization checks (most critical!)
    create_index_if_not_exists(
        'idx_users_orgs_user_org',
        'users_organizations',
        ['user_id', 'organization_id'],
        unique=False,
        postgresql_concurrently=True,
    )

    # ====================
    # DATA CACHE TABLE INDEXES
    # ====================

    # The cache_key index should already exist (defined in model with index=True)
    # But let's ensure the expires_at index exists for cleanup queries
    create_index_if_not_exists(
        'idx_data_cache_expires_at',
        'metric_cache',
        ['expires_at'],
        unique=False,
        postgresql_concurrently=True,
    )

    # Composite index for user + cache_key (common lookup pattern)
    create_index_if_not_exists(
        'idx_data_cache_user_key',
        'metric_cache',
        ['user_id', 'cache_key'],
        unique=False,
        postgresql_concurrently=True,
    )


def downgrade() -> None:
    """Remove performance indexes"""

    # Drop all indexes in reverse order

    # Data cache indexes
    op.drop_index('idx_data_cache_user_key', table_name='metric_cache')
    op.drop_index('idx_data_cache_expires_at', table_name='metric_cache')

    # Users organizations indexes
    op.drop_index('idx_users_orgs_user_org', table_name='users_organizations')
    op.drop_index('idx_users_orgs_org_id', table_name='users_organizations')
    op.drop_index('idx_users_orgs_user_id', table_name='users_organizations')

    # Dashboard tile indexes
    op.drop_index('idx_dashboard_tile_tile_id', table_name='dashboard_tile')
    op.drop_index('idx_dashboard_tile_dashboard_id', table_name='dashboard_tile')

    # Metric tile indexes
    op.drop_index('idx_metric_tile_tile_order', table_name='metric_tile')
    op.drop_index('idx_metric_tile_metric_id', table_name='metric_tile')
    op.drop_index('idx_metric_tile_tile_id', table_name='metric_tile')

    # Metric indexes
    op.drop_index('idx_metric_name_trgm', table_name='metric')
    op.drop_index('idx_metric_owner_created', table_name='metric')
    op.drop_index('idx_metric_created_at', table_name='metric')
    op.drop_index('idx_metric_type', table_name='metric')
    op.drop_index('idx_metric_owner_id', table_name='metric')

    # Tile indexes
    op.drop_index('idx_tile_name_trgm', table_name='tile')
    op.drop_index('idx_tile_org_created', table_name='tile')
    op.drop_index('idx_tile_created_at', table_name='tile')
    op.drop_index('idx_tile_owner_id', table_name='tile')
    op.drop_index('idx_tile_organization_id', table_name='tile')
