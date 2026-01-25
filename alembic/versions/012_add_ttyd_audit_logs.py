"""Add TTYD audit logs table

Revision ID: 012_add_ttyd_audit_logs
Revises: 011_add_ttyd_thread_summary
Create Date: 2026-01-25

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic
revision = '012_add_ttyd_audit_logs'
down_revision = '011_add_ttyd_thread_summary'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Check if table already exists
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'ttyd_audit_logs')"
    ))
    table_exists = result.scalar()

    if table_exists:
        return

    op.create_table(
        'ttyd_audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('request_id', sa.String(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('organization', sa.String(), nullable=False),
        sa.Column('thread_id', sa.Integer(), nullable=True),

        # Request details
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('intent', sa.String(), nullable=True),
        sa.Column('rephrased_question', sa.Text(), nullable=True),

        # Context
        sa.Column('dashboard_id', sa.Integer(), nullable=True),
        sa.Column('tile_id', sa.Integer(), nullable=True),
        sa.Column('scope', sa.String(), nullable=True),

        # Schema retrieval
        sa.Column('retrieved_tables', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('required_tables', postgresql.JSON(astext_type=sa.Text()), nullable=True),

        # SQL generation
        sa.Column('reasoning', sa.Text(), nullable=True),
        sa.Column('generated_sql', sa.Text(), nullable=True),
        sa.Column('corrected_sql', sa.Text(), nullable=True),

        # Validation
        sa.Column('validation_status', sa.String(), nullable=True),
        sa.Column('validation_error', sa.Text(), nullable=True),

        # Execution
        sa.Column('execution_task_id', sa.String(), nullable=True),
        sa.Column('execution_status', sa.String(), nullable=True),
        sa.Column('execution_error', sa.Text(), nullable=True),
        sa.Column('row_count', sa.Integer(), nullable=True),

        # Response
        sa.Column('answer_generated', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('final_status', sa.String(), nullable=False, server_default='pending'),
        sa.Column('error_message', sa.Text(), nullable=True),

        # Performance metrics (milliseconds)
        sa.Column('duration_intent_ms', sa.Integer(), nullable=True),
        sa.Column('duration_schema_ms', sa.Integer(), nullable=True),
        sa.Column('duration_reasoning_ms', sa.Integer(), nullable=True),
        sa.Column('duration_sql_gen_ms', sa.Integer(), nullable=True),
        sa.Column('duration_validation_ms', sa.Integer(), nullable=True),
        sa.Column('duration_execution_ms', sa.Integer(), nullable=True),
        sa.Column('duration_answer_ms', sa.Integer(), nullable=True),
        sa.Column('duration_total_ms', sa.Integer(), nullable=True),

        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )

    # Create indexes for common query patterns
    op.create_index('ix_ttyd_audit_logs_request_id', 'ttyd_audit_logs', ['request_id'])
    op.create_index('ix_ttyd_audit_logs_user_id', 'ttyd_audit_logs', ['user_id'])
    op.create_index('ix_ttyd_audit_logs_organization', 'ttyd_audit_logs', ['organization'])
    op.create_index('ix_ttyd_audit_logs_thread_id', 'ttyd_audit_logs', ['thread_id'])
    op.create_index('ix_ttyd_audit_logs_intent', 'ttyd_audit_logs', ['intent'])
    op.create_index('ix_ttyd_audit_logs_final_status', 'ttyd_audit_logs', ['final_status'])
    op.create_index('ix_ttyd_audit_logs_created_at', 'ttyd_audit_logs', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_ttyd_audit_logs_created_at', table_name='ttyd_audit_logs')
    op.drop_index('ix_ttyd_audit_logs_final_status', table_name='ttyd_audit_logs')
    op.drop_index('ix_ttyd_audit_logs_intent', table_name='ttyd_audit_logs')
    op.drop_index('ix_ttyd_audit_logs_thread_id', table_name='ttyd_audit_logs')
    op.drop_index('ix_ttyd_audit_logs_organization', table_name='ttyd_audit_logs')
    op.drop_index('ix_ttyd_audit_logs_user_id', table_name='ttyd_audit_logs')
    op.drop_index('ix_ttyd_audit_logs_request_id', table_name='ttyd_audit_logs')
    op.drop_table('ttyd_audit_logs')
