"""Rename product_urn to product_id in tile table

Revision ID: 008_rename_product_urn_to_product_id
Revises: 007_user_tile_metric_pref
Create Date: 2024-12-19

This migration:
1. Renames the product_urn column to product_id
2. Converts URN format to just the UUID identifier

Foundation URN format: urn:meshx:{env}:data:{org}:data_product:{uuid}
Example: urn:meshx:prod:data:velora:data_product:abc123-def456-789

This aligns with Foundation backend which uses identifier (UUID) for
product lookups.
"""

from alembic import op
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision = "008_rename_product_urn_to_product_id"
down_revision = "007_user_tile_metric_pref"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Rename product_urn column to product_id and convert URN to UUID."""
    # Step 1: Extract UUID from URN format (last segment after colon)
    # URN format: urn:meshx:{env}:data:{org}:data_product:{uuid} -> extract {uuid}
    # If already a UUID (no colons), keep as-is
    connection = op.get_bind()
    connection.execute(
        text("""
            UPDATE tile
            SET product_urn = CASE
                WHEN product_urn LIKE 'urn:%' THEN
                    REVERSE(SPLIT_PART(REVERSE(product_urn), ':', 1))
                ELSE product_urn
            END
        """)
    )

    # Step 2: Rename the column
    op.alter_column("tile", "product_urn", new_column_name="product_id")


def downgrade() -> None:
    """Revert: rename product_id back to product_urn (data format not reverted)."""
    # Note: We don't convert back to URN format because we don't have
    # the original URN prefix information
    op.alter_column("tile", "product_id", new_column_name="product_urn")
