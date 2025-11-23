"""Add TTYD tables

Revision ID: 005_add_ttyd_tables
Revises: 004_add_product_warehouse_tables
Create Date: 2025-01-21

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic
revision = '005_add_ttyd_tables'
down_revision = '004_add_product_warehouse_tables'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create ttyd_mdl_storage table
    op.create_table(
        'ttyd_mdl_storage',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organization', sa.String(), nullable=False),
        sa.Column('mdl_json', postgresql.JSON(astext_type=sa.Text()), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('indexed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_ttyd_mdl_storage_organization', 'ttyd_mdl_storage', ['organization'])

    # Create ttyd_conversation_threads table
    op.create_table(
        'ttyd_conversation_threads',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('organization', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_ttyd_conversation_threads_user_id', 'ttyd_conversation_threads', ['user_id'])
    op.create_index('ix_ttyd_conversation_threads_organization', 'ttyd_conversation_threads', ['organization'])

    # Create ttyd_conversation_messages table
    op.create_table(
        'ttyd_conversation_messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('thread_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('question', sa.String(), nullable=True),
        sa.Column('sql', sa.Text(), nullable=True),
        sa.Column('reasoning', sa.Text(), nullable=True),
        sa.Column('data', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('retrieved_tables', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['thread_id'], ['ttyd_conversation_threads.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_ttyd_conversation_messages_thread_id', 'ttyd_conversation_messages', ['thread_id'])


def downgrade() -> None:
    op.drop_index('ix_ttyd_conversation_messages_thread_id', table_name='ttyd_conversation_messages')
    op.drop_table('ttyd_conversation_messages')

    op.drop_index('ix_ttyd_conversation_threads_organization', table_name='ttyd_conversation_threads')
    op.drop_index('ix_ttyd_conversation_threads_user_id', table_name='ttyd_conversation_threads')
    op.drop_table('ttyd_conversation_threads')

    op.drop_index('ix_ttyd_mdl_storage_organization', table_name='ttyd_mdl_storage')
    op.drop_table('ttyd_mdl_storage')
