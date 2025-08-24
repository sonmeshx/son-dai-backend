"""rename_full_name_to_name

Revision ID: 61b651d41a8f
Revises: 3a6fce6ca49d
Create Date: 2025-08-25 00:18:53.591712

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "61b651d41a8f"
down_revision: Union[str, Sequence[str], None] = "3a6fce6ca49d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Rename full_name column to name in users table
    op.alter_column("users", "full_name", new_column_name="name")


def downgrade() -> None:
    """Downgrade schema."""
    # Rename name column back to full_name in users table
    op.alter_column("users", "name", new_column_name="full_name")
