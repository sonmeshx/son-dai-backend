"""Add Velora Organisation

Revision ID: 4d0f57b51e03
Revises:
Create Date: 2025-08-24 21:25:41.056259

"""

from datetime import datetime
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4d0f57b51e03"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Insert Velora Organisation
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "INSERT INTO organizations (name, logo_url, created_at, updated_at) VALUES ('Velora', NULL, :created_at, :updated_at)"
        ),
        {"created_at": datetime.utcnow(), "updated_at": datetime.utcnow()},
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Remove Velora Organisation
    connection = op.get_bind()
    connection.execute(sa.text("DELETE FROM organizations WHERE name = 'Velora'"))
