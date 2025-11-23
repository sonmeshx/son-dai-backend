"""add_request_id_to_task_registry

Revision ID: 002_add_request_id_to_task_registry
Revises: 001_pinned_dashboards
Create Date: 2025-09-22 20:23:56.321011

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '002_add_request_id_to_task_registry'
down_revision: Union[str, Sequence[str], None] = '001_pinned_dashboards'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add request_id column to task_registry table."""
    # Check if column and index exist before adding (for idempotency)
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # Check if table exists
    if 'task_registry' in inspector.get_table_names():
        columns = [col['name'] for col in inspector.get_columns('task_registry')]

        if 'request_id' not in columns:
            op.add_column('task_registry', sa.Column('request_id', sa.String(), nullable=False))

        # Check if index exists before creating
        indexes = [idx['name'] for idx in inspector.get_indexes('task_registry')]
        if 'ix_task_registry_request_id' not in indexes:
            op.create_index('ix_task_registry_request_id', 'task_registry', ['request_id'])


def downgrade() -> None:
    """Remove request_id column from task_registry table."""
    op.drop_index('ix_task_registry_request_id', 'task_registry')
    op.drop_column('task_registry', 'request_id')
