"""Add pinned dashboard features

Revision ID: 001_pinned_dashboards
Revises:
Create Date: 2025-01-17 21:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001_pinned_dashboards'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Get connection and inspector for idempotency checks
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # Increase alembic_version.version_num column length to support descriptive revision IDs
    # Only run if alembic_version exists (it's created by Alembic before running migrations)
    if 'alembic_version' in existing_tables:
        # Check current column length
        columns = {col['name']: col for col in inspector.get_columns('alembic_version')}
        if 'version_num' in columns:
            col_type = columns['version_num'].get('type')
            # Only alter if it's the default VARCHAR(32)
            if hasattr(col_type, 'length') and col_type.length and col_type.length < 128:
                op.execute("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)")

    # Create user_dashboard_preference table
    if 'user_dashboard_preference' not in existing_tables:
        op.create_table(
        'user_dashboard_preference',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('dashboard_id', sa.Integer(), nullable=False),
        sa.Column('is_pinned', sa.Boolean(), nullable=True, default=False),
        sa.Column('pinned_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=True),
        sa.Column('color', sa.String(length=7), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True, default=sa.func.now()),
        sa.ForeignKeyConstraint(['dashboard_id'], ['dashboard.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'dashboard_id'),
        sa.CheckConstraint("color IS NULL OR color ~ '^#[0-9A-Fa-f]{6}$'", name='valid_hex_color')
        )

    # Create user_preferences table
    if 'user_preferences' not in existing_tables:
        op.create_table(
        'user_preferences',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('default_sort', sa.String(length=20), nullable=True, default='CREATED_DATE'),
        sa.Column('default_view', sa.String(length=10), nullable=True, default='GRID'),
        sa.Column('show_thumbnails', sa.Boolean(), nullable=True, default=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True, default=sa.func.now()),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id'),
        sa.CheckConstraint("default_sort IN ('MANUAL', 'CREATED_DATE', 'UPDATED_DATE', 'NAME', 'OWNER')", name='valid_sort_option'),
        sa.CheckConstraint("default_view IN ('GRID', 'LIST')", name='valid_view_mode')
        )

    # Create dashboard_share table
    if 'dashboard_share' not in existing_tables:
        op.create_table(
        'dashboard_share',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dashboard_id', sa.Integer(), nullable=False),
        sa.Column('share_token', sa.String(length=255), nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True, default=True),
        sa.Column('access_count', sa.Integer(), nullable=True, default=0),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True, default=sa.func.now()),
        sa.ForeignKeyConstraint(['created_by'], ['user.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['dashboard_id'], ['dashboard.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('share_token')
        )

    # Create indexes with idempotency checks
    existing_indexes = set()
    for table in ['user_dashboard_preference', 'user_preferences', 'dashboard_share']:
        if table in existing_tables:
            existing_indexes.update([idx['name'] for idx in inspector.get_indexes(table)])

    if 'idx_user_dashboard_preference_user_id' not in existing_indexes:
        op.create_index('idx_user_dashboard_preference_user_id', 'user_dashboard_preference', ['user_id'])
    if 'idx_user_dashboard_preference_dashboard_id' not in existing_indexes:
        op.create_index('idx_user_dashboard_preference_dashboard_id', 'user_dashboard_preference', ['dashboard_id'])
    if 'idx_user_dashboard_preference_pinned' not in existing_indexes:
        op.create_index('idx_user_dashboard_preference_pinned', 'user_dashboard_preference', ['user_id', 'is_pinned', 'pinned_at'],
                       postgresql_where=sa.text('is_pinned = true'))

    if 'idx_user_preferences_user_id' not in existing_indexes:
        op.create_index('idx_user_preferences_user_id', 'user_preferences', ['user_id'])

    if 'idx_dashboard_share_token' not in existing_indexes:
        op.create_index('idx_dashboard_share_token', 'dashboard_share', ['share_token'])
    if 'idx_dashboard_share_dashboard_id' not in existing_indexes:
        op.create_index('idx_dashboard_share_dashboard_id', 'dashboard_share', ['dashboard_id'])
    if 'idx_dashboard_share_expires_at' not in existing_indexes:
        op.create_index('idx_dashboard_share_expires_at', 'dashboard_share', ['expires_at'],
                       postgresql_where=sa.text('expires_at IS NOT NULL'))
    if 'idx_dashboard_share_active' not in existing_indexes:
        op.create_index('idx_dashboard_share_active', 'dashboard_share', ['dashboard_id', 'is_active'],
                       postgresql_where=sa.text('is_active = true'))


def downgrade() -> None:
    # Drop indexes first
    op.drop_index('idx_dashboard_share_active', table_name='dashboard_share')
    op.drop_index('idx_dashboard_share_expires_at', table_name='dashboard_share')
    op.drop_index('idx_dashboard_share_dashboard_id', table_name='dashboard_share')
    op.drop_index('idx_dashboard_share_token', table_name='dashboard_share')

    op.drop_index('idx_user_preferences_user_id', table_name='user_preferences')

    op.drop_index('idx_user_dashboard_preference_pinned', table_name='user_dashboard_preference')
    op.drop_index('idx_user_dashboard_preference_dashboard_id', table_name='user_dashboard_preference')
    op.drop_index('idx_user_dashboard_preference_user_id', table_name='user_dashboard_preference')

    # Drop tables
    op.drop_table('dashboard_share')
    op.drop_table('user_preferences')
    op.drop_table('user_dashboard_preference')