"""add_source_column_to_metric_table

Revision ID: 7dbb5fb82b3e
Revises: 07c3223384e8
Create Date: 2025-09-03 16:03:07.639140

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7dbb5fb82b3e"
down_revision: Union[str, Sequence[str], None] = "07c3223384e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add source column to metric table
    op.add_column(
        "metric",
        sa.Column(
            "source", sa.String(), nullable=False, server_default="FOUNDATION_API"
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Remove source column from metric table
    op.drop_column("metric", "source")
