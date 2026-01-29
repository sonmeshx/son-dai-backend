"""Add context columns to ttyd_conversation_messages

Revision ID: 013_add_ttyd_message_context_fields
Revises: 012_add_ttyd_audit_logs
Create Date: 2026-01-29

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic
revision = '013_add_ttyd_message_context_fields'
down_revision = '012_add_ttyd_audit_logs'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    # Check if dashboard_id column exists
    result = conn.execute(sa.text(
        "SELECT EXISTS (SELECT FROM information_schema.columns "
        "WHERE table_name = 'ttyd_conversation_messages' AND column_name = 'dashboard_id')"
    ))
    if not result.scalar():
        op.add_column('ttyd_conversation_messages', sa.Column('dashboard_id', sa.Integer(), nullable=True))

    # Check if tile_id column exists
    result = conn.execute(sa.text(
        "SELECT EXISTS (SELECT FROM information_schema.columns "
        "WHERE table_name = 'ttyd_conversation_messages' AND column_name = 'tile_id')"
    ))
    if not result.scalar():
        op.add_column('ttyd_conversation_messages', sa.Column('tile_id', sa.Integer(), nullable=True))

    # Check if scope column exists
    result = conn.execute(sa.text(
        "SELECT EXISTS (SELECT FROM information_schema.columns "
        "WHERE table_name = 'ttyd_conversation_messages' AND column_name = 'scope')"
    ))
    if not result.scalar():
        op.add_column('ttyd_conversation_messages', sa.Column('scope', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('ttyd_conversation_messages', 'scope')
    op.drop_column('ttyd_conversation_messages', 'tile_id')
    op.drop_column('ttyd_conversation_messages', 'dashboard_id')
