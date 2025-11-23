"""Add conversation tables for TTYD

Revision ID: 003_add_conversation_tables
Revises: 002_add_request_id_to_task_registry
Create Date: 2025-01-28 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '003_add_conversation_tables'
down_revision = '002_add_request_id_to_task_registry'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # First, we need to add an id column to dashboard_tile if it doesn't exist
    # and change the primary key from composite to single column
    # Check if we need to modify dashboard_tile table
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # Check if dashboard_tile or dashboardtile table exists
    # (table name varies depending on when it was created)
    table_name = None
    if 'dashboard_tile' in inspector.get_table_names():
        table_name = 'dashboard_tile'
    elif 'dashboardtile' in inspector.get_table_names():
        table_name = 'dashboardtile'

    if table_name:
        # Get existing table structure
        dashboard_tile_cols = {col['name'] for col in inspector.get_columns(table_name)}

        # If 'id' column doesn't exist, we need to restructure the table
        if 'id' not in dashboard_tile_cols:
            # Add id column as primary key
            op.add_column(table_name, sa.Column('id', sa.Integer(), nullable=False))

            # Since we're changing primary key structure, we'll need to:
            # 1. Drop existing primary key constraint
            # 2. Add the new primary key on id
            # 3. Change dashboard_id and tile_id to regular indexed columns
            # 4. Add unique constraint on (dashboard_id, tile_id)

            # Get the constraint name
            pk_constraint = inspector.get_pk_constraint(table_name)
            if pk_constraint and pk_constraint['constrained_columns']:
                op.drop_constraint(pk_constraint['name'], table_name, type_='primary')

            # Create sequence for id column (use table name in sequence)
            seq_name = f"{table_name}_id_seq"
            op.execute(f"CREATE SEQUENCE IF NOT EXISTS {seq_name}")
            op.execute(f"ALTER TABLE {table_name} ALTER COLUMN id SET DEFAULT nextval('{seq_name}')")
            op.execute(f"SELECT setval('{seq_name}', COALESCE((SELECT MAX(id) FROM {table_name}), 0) + 1)")

            # Add new primary key
            pk_name = f"{table_name}_pkey"
            op.create_primary_key(pk_name, table_name, ['id'])

            # Create indexes on foreign keys
            op.create_index(f'ix_{table_name}_dashboard_id', table_name, ['dashboard_id'])
            op.create_index(f'ix_{table_name}_tile_id', table_name, ['tile_id'])

            # Add unique constraint to prevent duplicate (dashboard_id, tile_id) combinations
            op.create_unique_constraint(f'uq_{table_name}_dashboard_tile', table_name, ['dashboard_id', 'tile_id'])

    # Get existing tables for idempotency
    existing_tables = inspector.get_table_names()

    # Create conversation table
    if 'conversation' not in existing_tables:
        op.create_table(
        'conversation',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('dashboard_id', sa.Integer(), nullable=False),
        sa.Column('tile_id', sa.Integer(), nullable=True),
        sa.Column('title', sa.String(), nullable=True),
        sa.Column('wren_thread_id', sa.String(), nullable=True),
        sa.Column('deleted_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=True, default=sa.func.now()),
        sa.ForeignKeyConstraint(['dashboard_id'], ['dashboard.id'], ondelete='CASCADE'),
        # Note: tile_id has no FK constraint due to dashboard_tile composite key complexity
        # It's stored as an integer reference for filtering purposes
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )

    # Create conversation_message table
    if 'conversation_message' not in existing_tables:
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
    if 'conversation_artifact' not in existing_tables:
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

    # Create indexes for better query performance with idempotency checks
    existing_indexes = set()
    for table in ['conversation', 'conversation_message', 'conversation_artifact']:
        if table in existing_tables:
            existing_indexes.update([idx['name'] for idx in inspector.get_indexes(table)])

    if 'ix_conversation_user_id' not in existing_indexes:
        op.create_index('ix_conversation_user_id', 'conversation', ['user_id'])
    if 'ix_conversation_dashboard_id' not in existing_indexes:
        op.create_index('ix_conversation_dashboard_id', 'conversation', ['dashboard_id'])
    if 'ix_conversation_tile_id' not in existing_indexes:
        op.create_index('ix_conversation_tile_id', 'conversation', ['tile_id'])
    if 'ix_conversation_wren_thread_id' not in existing_indexes:
        op.create_index('ix_conversation_wren_thread_id', 'conversation', ['wren_thread_id'])
    if 'ix_conversation_created_at' not in existing_indexes:
        op.create_index('ix_conversation_created_at', 'conversation', ['created_at'])

    if 'ix_conversation_message_conversation_id' not in existing_indexes:
        op.create_index('ix_conversation_message_conversation_id', 'conversation_message', ['conversation_id'])
    if 'ix_conversation_message_created_at' not in existing_indexes:
        op.create_index('ix_conversation_message_created_at', 'conversation_message', ['created_at'])

    if 'ix_conversation_artifact_conversation_id' not in existing_indexes:
        op.create_index('ix_conversation_artifact_conversation_id', 'conversation_artifact', ['conversation_id'])
    if 'ix_conversation_artifact_message_id' not in existing_indexes:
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
