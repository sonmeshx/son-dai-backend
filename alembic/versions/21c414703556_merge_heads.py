"""Merge heads

Revision ID: 21c414703556
Revises: 4aaf71c17d88, 4d0f57b51e03
Create Date: 2025-08-24 21:33:37.203957

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '21c414703556'
down_revision: Union[str, Sequence[str], None] = ('4aaf71c17d88', '4d0f57b51e03')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
