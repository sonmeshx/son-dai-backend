"""add_prediction_metadata_column_to_metric_table

Revision ID: f9ba9d52036b
Revises: 7dbb5fb82b3e
Create Date: 2025-09-05 02:00:04.309754

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f9ba9d52036b"
down_revision: Union[str, Sequence[str], None] = "7dbb5fb82b3e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add prediction_metadata column to metric table
    op.add_column(
        "metric",
        sa.Column(
            "prediction_metadata",
            sa.JSON(),
            nullable=True,
            comment="Prediction metadata for ML models",
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Remove prediction_metadata column from metric table
    op.drop_column("metric", "prediction_metadata")
