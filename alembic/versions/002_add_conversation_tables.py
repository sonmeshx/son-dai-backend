"""Add conversation tables for TTYD

Revision ID: 002_conversation_tables
Revises: 001_pinned_dashboards, 17428b17ed11
Create Date: 2025-01-28 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '002_conversation_tables'
down_revision = ('001_pinned_dashboards', '17428b17ed11')
branch_labels = None
depends_on = None


def upgrade() -> None:
    # First, we need to add an id column to dashboard_tile if it doesn't exist
    # and change the primary key from composite to single column
    # Check if we need to modify dashboard_tile table
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # Check if dashboard_tile table exists
    if 'dashboard_tile' in inspector.get_table_names():
        # Get existing dashboard_tile structure
        dashboard_tile_cols = {col['name'] for col in inspector.get_columns('dashboard_tile')}

        # If 'id' column doesn't exist, we need to restructure the table
        if 'id' not in dashboard_tile_cols:
            # Add id column as primary key
            op.add_column('dashboard_tile', sa.Column('id', sa.Integer(), nullable=False))

            # Since we're changing primary key structure, we'll need to:
            # 1. Drop existing primary key constraint
            # 2. Add the new primary key on id
            # 3. Change dashboard_id and tile_id to regular indexed columns

            # Get the constraint name
            pk_constraint = inspector.get_pk_constraint('dashboard_tile')
            if pk_constraint and pk_constraint['constrained_columns']:
                op.drop_constraint(pk_constraint['name'], 'dashboard_tile', type_='primary')

            # Create sequence for id column
            op.execute("CREATE SEQUENCE dashboard_tile_id_seq")
            op.execute("ALTER TABLE dashboard_tile ALTER COLUMN id SET DEFAULT nextval('dashboard_tile_id_seq')")
            op.execute("SELECT setval('dashboard_tile_id_seq', COALESCE((SELECT MAX(id) FROM dashboard_tile), 0) + 1)")

            # Add new primary key
            op.create_primary_key('dashboard_tile_pkey', 'dashboard_tile', ['id'])

            # Create indexes on foreign keys
            op.create_index('ix_dashboard_tile_dashboard_id', 'dashboard_tile', ['dashboard_id'])
            op.create_index('ix_dashboard_tile_tile_id', 'dashboard_tile', ['tile_id'])

    # Create conversation table
    op.create_table(
        'conversation',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('dashboard_id', sa.Integer(), nullable=False),
        sa.Column('tile_id', sa.Integer(), nullable=True),
        sa.Column('title', sa.String(), nullable=True),
        sa.Column('wren_thread_id', sa.String(), nullable=True),
        sa.Column('deleted_at', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=True, default=sa.func.now()),
        sa.ForeignKeyConstraint(['dashboard_id'], ['dashboard.id'], ondelete='CASCADE'),
        # Note: tile_id has no FK constraint due to dashboard_tile composite key complexity
        # It's stored as an integer reference for filtering purposes
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )

    # Create conversation_message table
    op.create_table(
        'conversation_message',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conversation_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('meta', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=True, default=sa.func.now()),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversation.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint("role IN ('user', 'assistant', 'system')", name='valid_message_role')
    )

    # Create conversation_artifact table
    op.create_table(
        'conversation_artifact',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conversation_id', sa.Integer(), nullable=False),
        sa.Column('message_id', sa.Integer(), nullable=True),
        sa.Column('artifact_type', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=True),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('data', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('meta', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=True, default=sa.func.now()),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversation.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['message_id'], ['conversation_message.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(
            "artifact_type IN ('sql_query', 'chart', 'table', 'insight', 'visualization', 'other')",
            name='valid_artifact_type'
        )
    )

    # Create indexes for better query performance
    op.create_index('ix_conversation_user_id', 'conversation', ['user_id'])
    op.create_index('ix_conversation_dashboard_id', 'conversation', ['dashboard_id'])
    op.create_index('ix_conversation_tile_id', 'conversation', ['tile_id'])
    op.create_index('ix_conversation_wren_thread_id', 'conversation', ['wren_thread_id'])
    op.create_index('ix_conversation_created_at', 'conversation', ['created_at'])

    op.create_index('ix_conversation_message_conversation_id', 'conversation_message', ['conversation_id'])
    op.create_index('ix_conversation_message_created_at', 'conversation_message', ['created_at'])

    op.create_index('ix_conversation_artifact_conversation_id', 'conversation_artifact', ['conversation_id'])
    op.create_index('ix_conversation_artifact_message_id', 'conversation_artifact', ['message_id'])


def downgrade() -> None:
    # Drop indexes
    op.drop_index('ix_conversation_artifact_message_id', table_name='conversation_artifact')
    op.drop_index('ix_conversation_artifact_conversation_id', table_name='conversation_artifact')

    op.drop_index('ix_conversation_message_created_at', table_name='conversation_message')
    op.drop_index('ix_conversation_message_conversation_id', table_name='conversation_message')

    op.drop_index('ix_conversation_created_at', table_name='conversation')
    op.drop_index('ix_conversation_wren_thread_id', table_name='conversation')
    op.drop_index('ix_conversation_tile_id', table_name='conversation')
    op.drop_index('ix_conversation_dashboard_id', table_name='conversation')
    op.drop_index('ix_conversation_user_id', table_name='conversation')

    # Drop tables (in reverse order due to foreign keys)
    op.drop_table('conversation_artifact')
    op.drop_table('conversation_message')
    op.drop_table('conversation')

    # Note: We're not reverting the dashboard_tile changes as that could break existing data
    # If needed, that should be handled in a separate migration
