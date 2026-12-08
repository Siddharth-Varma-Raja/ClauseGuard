"""Delete topic corrections together with their clause (GDPR deletes)

0008 created topic_corrections.clause_review_id with ON DELETE SET NULL, which kept the clause text after the
lease was deleted. It now cascades, so deleting a lease deletes the corrections made on it.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-04
"""

from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

NAMING = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}
NAME = "fk_topic_corrections_clause_review_id_clause_reviews"


def _swap(ondelete: str) -> None:
    insp = sa.inspect(op.get_bind())
    old = next((f["name"] for f in insp.get_foreign_keys("topic_corrections")
                if f["constrained_columns"] == ["clause_review_id"]), None)
    with op.batch_alter_table("topic_corrections", naming_convention=NAMING) as batch:
        if old:
            batch.drop_constraint(old, type_="foreignkey")
        batch.create_foreign_key(NAME, "clause_reviews", ["clause_review_id"], ["id"], ondelete=ondelete)


def upgrade() -> None:
    _swap("CASCADE")


def downgrade() -> None:
    _swap("SET NULL")
