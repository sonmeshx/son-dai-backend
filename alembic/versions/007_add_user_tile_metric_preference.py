"""Add user tile metric preference table

Revision ID: 007_user_tile_metric_pref
Revises: 006_add_ttyd_tables
Create Date: 2024-12-18 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '007_user_tile_metric_pref'
down_revision = '006_add_ttyd_tables'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Get connection and inspector for idempotency checks
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # Create user_tile_metric_preference table
    if 'user_tile_metric_preference' not in existing_tables:
        op.create_table(
            'user_tile_metric_preference',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('tile_id', sa.Integer(), nullable=False),
            sa.Column('metric_id', sa.Integer(), nullable=False),
            sa.Column('display_order', sa.Integer(), nullable=False, default=0),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=True, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['tile_id'], ['tile.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['metric_id'], ['metric.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('user_id', 'tile_id', 'metric_id', name='uq_user_tile_metric'),
        )

    # Create indexes with idempotency checks
    existing_indexes = set()
    if 'user_tile_metric_preference' in existing_tables:
        existing_indexes.update([idx['name'] for idx in inspector.get_indexes('user_tile_metric_preference')])

    if 'idx_user_tile_metric_pref_user_id' not in existing_indexes:
        op.create_index(
            'idx_user_tile_metric_pref_user_id',
            'user_tile_metric_preference',
            ['user_id']
        )

    if 'idx_user_tile_metric_pref_tile_id' not in existing_indexes:
        op.create_index(
            'idx_user_tile_metric_pref_tile_id',
            'user_tile_metric_preference',
            ['tile_id']
        )

    if 'idx_user_tile_metric_pref_user_tile' not in existing_indexes:
        op.create_index(
            'idx_user_tile_metric_pref_user_tile',
            'user_tile_metric_preference',
            ['user_id', 'tile_id']
        )

    if 'idx_user_tile_metric_pref_user_tile_order' not in existing_indexes:
        op.create_index(
            'idx_user_tile_metric_pref_user_tile_order',
            'user_tile_metric_preference',
            ['user_id', 'tile_id', 'display_order']
        )


def downgrade() -> None:
    # Drop indexes first
    op.drop_index('idx_user_tile_metric_pref_user_tile_order', table_name='user_tile_metric_preference')
    op.drop_index('idx_user_tile_metric_pref_user_tile', table_name='user_tile_metric_preference')
    op.drop_index('idx_user_tile_metric_pref_tile_id', table_name='user_tile_metric_preference')
    op.drop_index('idx_user_tile_metric_pref_user_id', table_name='user_tile_metric_preference')

    # Drop table
    op.drop_table('user_tile_metric_preference')
