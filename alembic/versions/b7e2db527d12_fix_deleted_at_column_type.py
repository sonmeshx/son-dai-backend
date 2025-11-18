"""fix_deleted_at_column_type

Revision ID: b7e2db527d12
Revises: 004_add_product_warehouse_tables
Create Date: 2025-11-18 21:33:13.879295

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7e2db527d12'
down_revision: Union[str, Sequence[str], None] = '004_add_product_warehouse_tables'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Change deleted_at column from String to DateTime."""
    # Change the column type from String to DateTime
    # First, we need to handle any existing string values
    op.execute("""
        UPDATE conversation
        SET deleted_at = NULL
        WHERE deleted_at IS NOT NULL AND deleted_at != ''
    """)

    # Now alter the column type to DateTime
    op.alter_column(
        'conversation',
        'deleted_at',
        existing_type=sa.String(),
        type_=sa.DateTime(),
        existing_nullable=True,
        nullable=True
    )


def downgrade() -> None:
    """Downgrade schema."""
    pass
