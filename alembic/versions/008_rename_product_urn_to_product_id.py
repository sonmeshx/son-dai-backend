"""Rename product_urn to product_id in tile table

Revision ID: 008_rename_product_urn_to_product_id
Revises: 007_user_tile_metric_pref
Create Date: 2024-12-19

This migration renames the product_urn column to product_id for better
API alignment with Foundation backend which uses identifier (UUID) for
product lookups.
"""

from alembic import op


# revision identifiers, used by Alembic.
revision = "008_rename_product_urn_to_product_id"
down_revision = "007_user_tile_metric_pref"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Rename product_urn column to product_id in tile table."""
    op.alter_column("tile", "product_urn", new_column_name="product_id")


def downgrade() -> None:
    """Revert: rename product_id back to product_urn."""
    op.alter_column("tile", "product_id", new_column_name="product_urn")
