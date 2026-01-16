"""Add summary column to ttyd_conversation_threads

Revision ID: 011_add_ttyd_thread_summary
Revises: 010_add_ttyd_result_summary
Create Date: 2026-01-13

This column stores a summary of the conversation thread,
which can be auto-generated from the first question or set manually.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

# revision identifiers, used by Alembic
revision = '011_add_ttyd_thread_summary'
down_revision = '010_add_ttyd_result_summary'
branch_labels = None
depends_on = None


def column_exists(table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table."""
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = [c['name'] for c in inspector.get_columns(table_name)]
    return column_name in columns


def upgrade() -> None:
    # Add summary column to conversation threads
    if not column_exists('ttyd_conversation_threads', 'summary'):
        op.add_column(
            'ttyd_conversation_threads',
            sa.Column('summary', sa.String(), nullable=True)
        )


def downgrade() -> None:
    if column_exists('ttyd_conversation_threads', 'summary'):
        op.drop_column('ttyd_conversation_threads', 'summary')
