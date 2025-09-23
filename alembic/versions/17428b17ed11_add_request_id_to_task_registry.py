"""add_request_id_to_task_registry

Revision ID: 17428b17ed11
Revises: 
Create Date: 2025-09-22 20:23:56.321011

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '17428b17ed11'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add request_id column to task_registry table."""
    op.add_column('task_registry', sa.Column('request_id', sa.String(), nullable=False))
    op.create_index('ix_task_registry_request_id', 'task_registry', ['request_id'])


def downgrade() -> None:
    """Remove request_id column from task_registry table."""
    op.drop_index('ix_task_registry_request_id', 'task_registry')
    op.drop_column('task_registry', 'request_id')
