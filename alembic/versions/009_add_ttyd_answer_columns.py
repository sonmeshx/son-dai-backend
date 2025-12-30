"""Add answer_content and answer_status columns to ttyd_conversation_messages

Revision ID: 009_add_ttyd_answer_columns
Revises: 008_rename_product_urn_to_product_id
Create Date: 2025-01-30

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

# revision identifiers, used by Alembic
revision = '009_add_ttyd_answer_columns'
down_revision = '008_rename_product_urn_to_product_id'
branch_labels = None
depends_on = None


def column_exists(table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table."""
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = [c['name'] for c in inspector.get_columns(table_name)]
    return column_name in columns


def upgrade() -> None:
    # Add answer_content column for natural language answers (if not exists)
    if not column_exists('ttyd_conversation_messages', 'answer_content'):
        op.add_column(
            'ttyd_conversation_messages',
            sa.Column('answer_content', sa.Text(), nullable=True)
        )
    # Add answer_status column for answer state tracking (if not exists)
    if not column_exists('ttyd_conversation_messages', 'answer_status'):
        op.add_column(
            'ttyd_conversation_messages',
            sa.Column('answer_status', sa.String(), nullable=True)
        )


def downgrade() -> None:
    if column_exists('ttyd_conversation_messages', 'answer_status'):
        op.drop_column('ttyd_conversation_messages', 'answer_status')
    if column_exists('ttyd_conversation_messages', 'answer_content'):
        op.drop_column('ttyd_conversation_messages', 'answer_content')
