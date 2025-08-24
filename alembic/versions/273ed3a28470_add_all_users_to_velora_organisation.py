"""Add all users to Velora Organisation

Revision ID: 273ed3a28470
Revises: 21c414703556
Create Date: 2025-08-24 21:34:01.755561

"""

from datetime import datetime
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "273ed3a28470"
down_revision: Union[str, Sequence[str], None] = "21c414703556"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add all existing users to the Velora Organisation (ID: 1)
    connection = op.get_bind()

    # Get all user IDs
    result = connection.execute(sa.text("SELECT id FROM users"))
    user_ids = [row[0] for row in result.fetchall()]

    # Insert each user into the Velora Organisation
    for user_id in user_ids:
        connection.execute(
            sa.text(
                "INSERT INTO user_organizations (user_id, organization_id, role, joined_at) VALUES (:user_id, 1, 'member', :joined_at)"
            ),
            {"user_id": user_id, "joined_at": datetime.utcnow()},
        )


def downgrade() -> None:
    """Downgrade schema."""
    # Remove all users from the Velora Organisation
    connection = op.get_bind()
    connection.execute(
        sa.text("DELETE FROM user_organizations WHERE organization_id = 1")
    )
