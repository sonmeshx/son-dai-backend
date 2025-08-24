"""add_missing_is_draft_column

Revision ID: 464bf38748b7
Revises: 273ed3a28470
Create Date: 2025-08-24 22:45:34.291499

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "464bf38748b7"
down_revision: Union[str, Sequence[str], None] = "273ed3a28470"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add the missing is_draft column to dashboards table
    op.add_column(
        "dashboards",
        sa.Column("is_draft", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Remove the is_draft column from dashboards table
    op.drop_column("dashboards", "is_draft")
