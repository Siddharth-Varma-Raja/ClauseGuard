"""Add clause topic and topic_corrections table

clause_reviews.topic       : the topic the classifier gave the clause
topic_corrections          : a tenant's correction of that topic, waiting for admin approval

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03
"""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "topic" not in {c["name"] for c in insp.get_columns("clause_reviews")}:
        op.add_column("clause_reviews", sa.Column("topic", sa.String(32), nullable=True))
    if "topic_corrections" not in insp.get_table_names():
        op.create_table(
            "topic_corrections",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("clause_review_id", sa.String(36), sa.ForeignKey("clause_reviews.id", ondelete="SET NULL"), nullable=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("clause_text", sa.Text, nullable=False),
            sa.Column("model_topic", sa.String(32), nullable=False),
            sa.Column("user_topic", sa.String(32), nullable=False),
            sa.Column("note", sa.Text, nullable=True),
            sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("clause_review_id", "user_id", name="uq_topic_corrections_clause_user"),
        )
        op.create_index("ix_topic_corrections_status", "topic_corrections", ["status"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "topic_corrections" in insp.get_table_names():
        op.drop_index("ix_topic_corrections_status", table_name="topic_corrections")
        op.drop_table("topic_corrections")
    if "topic" in {c["name"] for c in insp.get_columns("clause_reviews")}:
        op.drop_column("clause_reviews", "topic")
