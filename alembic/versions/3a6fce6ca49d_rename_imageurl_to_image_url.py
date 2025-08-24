"""rename_imageUrl_to_image_url

Revision ID: 3a6fce6ca49d
Revises: 464bf38748b7
Create Date: 2025-08-24 23:04:14.876695

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3a6fce6ca49d"
down_revision: Union[str, Sequence[str], None] = "464bf38748b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Rename imageUrl column to image_url for consistency with snake_case naming
    op.alter_column("dashboards", "imageUrl", new_column_name="image_url")


def downgrade() -> None:
    """Downgrade schema."""
    # Rename image_url column back to imageUrl
    op.alter_column("dashboards", "image_url", new_column_name="imageUrl")
