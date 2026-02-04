"""Add TTYD message feedback table

Revision ID: 014_add_ttyd_message_feedback
Revises: 013_add_ttyd_message_context_fields
Create Date: 2026-02-01

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic
revision = '014_add_ttyd_message_feedback'
down_revision = '013_add_ttyd_message_context_fields'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    # Check if table already exists
    result = conn.execute(sa.text(
        "SELECT EXISTS (SELECT FROM information_schema.tables "
        "WHERE table_name = 'ttyd_message_feedback')"
    ))
    if result.scalar():
        return

    op.create_table(
        'ttyd_message_feedback',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('message_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('organization', sa.String(), nullable=False),
        sa.Column('rating', sa.String(), nullable=False),
        sa.Column('remarks', sa.Text(), nullable=True),
        sa.Column('question_snapshot', sa.Text(), nullable=False),
        sa.Column('response_snapshot', sa.Text(), nullable=True),
        sa.Column('sql_snapshot', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(
            ['message_id'],
            ['ttyd_conversation_messages.id'],
            ondelete='CASCADE'
        ),
    )

    # Create indexes for common queries
    op.create_index(
        'ix_ttyd_message_feedback_message_id',
        'ttyd_message_feedback',
        ['message_id']
    )
    op.create_index(
        'ix_ttyd_message_feedback_user_id',
        'ttyd_message_feedback',
        ['user_id']
    )
    op.create_index(
        'ix_ttyd_message_feedback_organization',
        'ttyd_message_feedback',
        ['organization']
    )
    op.create_index(
        'ix_ttyd_message_feedback_rating',
        'ttyd_message_feedback',
        ['rating']
    )
    op.create_index(
        'ix_ttyd_message_feedback_created_at',
        'ttyd_message_feedback',
        ['created_at']
    )

    # Unique constraint: one feedback per user per message
    op.create_unique_constraint(
        'uq_ttyd_message_feedback_user_message',
        'ttyd_message_feedback',
        ['message_id', 'user_id']
    )


def downgrade() -> None:
    op.drop_constraint(
        'uq_ttyd_message_feedback_user_message',
        'ttyd_message_feedback',
        type_='unique'
    )
    op.drop_index('ix_ttyd_message_feedback_created_at', table_name='ttyd_message_feedback')
    op.drop_index('ix_ttyd_message_feedback_rating', table_name='ttyd_message_feedback')
    op.drop_index('ix_ttyd_message_feedback_organization', table_name='ttyd_message_feedback')
    op.drop_index('ix_ttyd_message_feedback_user_id', table_name='ttyd_message_feedback')
    op.drop_index('ix_ttyd_message_feedback_message_id', table_name='ttyd_message_feedback')
    op.drop_table('ttyd_message_feedback')
