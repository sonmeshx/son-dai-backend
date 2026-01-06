"""Add result_summary and intent columns to ttyd_conversation_messages

Revision ID: 010_add_ttyd_result_summary
Revises: 009_add_ttyd_answer_columns
Create Date: 2025-01-06

These columns enable richer conversation context for follow-up questions:
- result_summary: Captures key findings from query results (e.g., "headcount increased 45→59")
- intent: Stores the classified intent (TEXT_TO_SQL, TILE_DATA, etc.)
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

# revision identifiers, used by Alembic
revision = '010_add_ttyd_result_summary'
down_revision = '009_add_ttyd_answer_columns'
branch_labels = None
depends_on = None


def column_exists(table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table."""
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = [c['name'] for c in inspector.get_columns(table_name)]
    return column_name in columns


def upgrade() -> None:
    # Add result_summary column for storing query result summaries
    if not column_exists('ttyd_conversation_messages', 'result_summary'):
        op.add_column(
            'ttyd_conversation_messages',
            sa.Column('result_summary', sa.Text(), nullable=True)
        )
    # Add intent column for storing classified intent
    if not column_exists('ttyd_conversation_messages', 'intent'):
        op.add_column(
            'ttyd_conversation_messages',
            sa.Column('intent', sa.String(), nullable=True)
        )


def downgrade() -> None:
    if column_exists('ttyd_conversation_messages', 'intent'):
        op.drop_column('ttyd_conversation_messages', 'intent')
    if column_exists('ttyd_conversation_messages', 'result_summary'):
        op.drop_column('ttyd_conversation_messages', 'result_summary')
