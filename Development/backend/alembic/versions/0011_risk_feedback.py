"""Risk feedback: a tenant can suggest a risk level, with or without a topic

topic_corrections.user_topic and model_topic become optional, and suggested_risk (high, medium, low, info) is added.
A correction with only a suggested risk is kept for the admin to read; it is never used to train the classifier.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-08
"""

from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("topic_corrections") as batch:
        batch.alter_column("model_topic", existing_type=sa.String(32), nullable=True)
        batch.alter_column("user_topic", existing_type=sa.String(32), nullable=True)
        batch.add_column(sa.Column("suggested_risk", sa.String(8), nullable=True))


def downgrade() -> None:
    # Rows that only carry a risk (no topic) cannot exist in the old shape, so they are removed.
    op.execute("DELETE FROM topic_corrections WHERE user_topic IS NULL OR model_topic IS NULL")
    with op.batch_alter_table("topic_corrections") as batch:
        batch.drop_column("suggested_risk")
        batch.alter_column("user_topic", existing_type=sa.String(32), nullable=False)
        batch.alter_column("model_topic", existing_type=sa.String(32), nullable=False)
