"""Add product warehouse tables for persistent NATS data storage

Revision ID: 005_add_product_warehouse_tables
Revises: 004_add_performance_indexes
Create Date: 2025-01-11

This migration creates the product data warehouse - persistent storage for all
products, metadata, and quality scores from NATS/Foundation.

This is NOT a cache. This is the source of truth for product data.
API requests query these tables directly (never NATS).
Background sync jobs update these tables from NATS periodically.

Tables created:
- product_warehouse: Core product data
- product_metadata_warehouse: Product metadata (schema, quality, lineage)
- product_quality_score_warehouse: Product quality scores
- product_sync_log: Sync operation history/audit log
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "005_add_product_warehouse_tables"
down_revision = "004_add_performance_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create product warehouse tables with indexes"""

    # Disable transaction for CONCURRENTLY operations
    connection = op.get_bind()
    if connection.in_transaction():
        connection.commit()
    connection.execution_options(isolation_level="AUTOCOMMIT")

    # Helper functions
    def create_table_if_not_exists(table_name, create_fn):
        """Create table only if it doesn't already exist"""
        table_check = connection.execute(
            sa.text(
                f"SELECT 1 FROM information_schema.tables WHERE table_name = '{table_name}'"
            )
        )
        if not table_check.fetchone():
            create_fn()

    def create_index_if_not_exists(index_name, table_name, columns, **kwargs):
        """Create index only if table and index don't already exist"""
        table_check = connection.execute(
            sa.text(
                f"SELECT 1 FROM information_schema.tables WHERE table_name = '{table_name}'"
            )
        )
        if not table_check.fetchone():
            return

        index_check = connection.execute(
            sa.text(f"SELECT 1 FROM pg_indexes WHERE indexname = '{index_name}'")
        )
        if not index_check.fetchone():
            op.create_index(index_name, table_name, columns, **kwargs)

    # 1. Create product_warehouse table
    def create_product_warehouse_table():
        op.create_table(
            "product_warehouse",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("product_uuid", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("product_data", postgresql.JSON(astext_type=sa.Text()), nullable=False),
            sa.Column("name", sa.String(), nullable=True),
            sa.Column("sanitized_name", sa.String(), nullable=True),
            sa.Column("urn", sa.String(), nullable=True),
            sa.Column("description", sa.String(), nullable=True),
            sa.Column("owner", sa.String(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("last_synced_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("sync_status", sa.String(), nullable=False, server_default="pending"),
            sa.Column("sync_error", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_product_warehouse")),
            sa.UniqueConstraint("product_uuid", name=op.f("uq_product_warehouse_product_uuid")),
        )

    create_table_if_not_exists("product_warehouse", create_product_warehouse_table)

    # Indexes for product_warehouse
    create_index_if_not_exists(
        "idx_product_warehouse_uuid",
        "product_warehouse",
        ["product_uuid"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_product_warehouse_org_id",
        "product_warehouse",
        ["organization_id"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_product_warehouse_name",
        "product_warehouse",
        ["name"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_product_warehouse_urn",
        "product_warehouse",
        ["urn"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_product_warehouse_active",
        "product_warehouse",
        ["is_active"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_product_warehouse_sync_status",
        "product_warehouse",
        ["sync_status"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_product_warehouse_last_synced",
        "product_warehouse",
        ["last_synced_at"],
        postgresql_concurrently=True,
    )
    # Composite index for common query: org + active products
    create_index_if_not_exists(
        "idx_product_warehouse_org_active",
        "product_warehouse",
        ["organization_id", "is_active"],
        postgresql_concurrently=True,
    )

    # 2. Create product_metadata_warehouse table
    def create_metadata_warehouse_table():
        op.create_table(
            "product_metadata_warehouse",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("product_uuid", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("metadata_data", postgresql.JSON(astext_type=sa.Text()), nullable=False),
            sa.Column("schema_data", postgresql.JSON(astext_type=sa.Text()), nullable=True),
            sa.Column("quality", sa.String(), nullable=True),
            sa.Column("rows", sa.Integer(), nullable=True),
            sa.Column("columns", sa.Integer(), nullable=True),
            sa.Column("update_frequency", sa.String(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("sync_status", sa.String(), nullable=False, server_default="pending"),
            sa.Column("sync_error", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_product_metadata_warehouse")),
            sa.UniqueConstraint("product_uuid", name=op.f("uq_product_metadata_warehouse_product_uuid")),
        )

    create_table_if_not_exists("product_metadata_warehouse", create_metadata_warehouse_table)

    # Indexes for metadata warehouse
    create_index_if_not_exists(
        "idx_metadata_warehouse_uuid",
        "product_metadata_warehouse",
        ["product_uuid"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_metadata_warehouse_org_id",
        "product_metadata_warehouse",
        ["organization_id"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_metadata_warehouse_sync_status",
        "product_metadata_warehouse",
        ["sync_status"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_metadata_warehouse_last_synced",
        "product_metadata_warehouse",
        ["last_synced_at"],
        postgresql_concurrently=True,
    )

    # 3. Create product_quality_score_warehouse table
    def create_quality_warehouse_table():
        op.create_table(
            "product_quality_score_warehouse",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("product_uuid", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("quality_score", sa.Float(), nullable=False),
            sa.Column("quality_score_percentage", sa.Float(), nullable=True),
            sa.Column("quality_data", postgresql.JSON(astext_type=sa.Text()), nullable=True),
            sa.Column("data_quality_scores_by_dimension", postgresql.JSON(astext_type=sa.Text()), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("sync_status", sa.String(), nullable=False, server_default="pending"),
            sa.Column("sync_error", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_product_quality_score_warehouse")),
            sa.UniqueConstraint("product_uuid", name=op.f("uq_product_quality_score_warehouse_product_uuid")),
        )

    create_table_if_not_exists("product_quality_score_warehouse", create_quality_warehouse_table)

    # Indexes for quality warehouse
    create_index_if_not_exists(
        "idx_quality_warehouse_uuid",
        "product_quality_score_warehouse",
        ["product_uuid"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_quality_warehouse_org_id",
        "product_quality_score_warehouse",
        ["organization_id"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_quality_warehouse_sync_status",
        "product_quality_score_warehouse",
        ["sync_status"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_quality_warehouse_last_synced",
        "product_quality_score_warehouse",
        ["last_synced_at"],
        postgresql_concurrently=True,
    )

    # 4. Create product_sync_log table
    def create_sync_log_table():
        op.create_table(
            "product_sync_log",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("sync_type", sa.String(), nullable=False),
            sa.Column("organization_id", sa.String(), nullable=False),
            sa.Column("started_at", sa.DateTime(), nullable=False),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("products_total", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("products_created", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("products_updated", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("products_deleted", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("products_failed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_message", sa.String(), nullable=True),
            sa.Column("error_details", postgresql.JSON(astext_type=sa.Text()), nullable=True),
            sa.Column("duration_seconds", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_product_sync_log")),
        )

    create_table_if_not_exists("product_sync_log", create_sync_log_table)

    # Indexes for sync log
    create_index_if_not_exists(
        "idx_sync_log_type",
        "product_sync_log",
        ["sync_type"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_sync_log_org_id",
        "product_sync_log",
        ["organization_id"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_sync_log_status",
        "product_sync_log",
        ["status"],
        postgresql_concurrently=True,
    )
    create_index_if_not_exists(
        "idx_sync_log_started_at",
        "product_sync_log",
        ["started_at"],
        postgresql_concurrently=True,
    )


def downgrade() -> None:
    """Drop product warehouse tables"""
    op.drop_table("product_sync_log")
    op.drop_table("product_quality_score_warehouse")
    op.drop_table("product_metadata_warehouse")
    op.drop_table("product_warehouse")
