"""Tenancy end date: the end date written in the lease, kept as it is

Before this, only the start and a whole number of months were stored, so the end date was rebuilt from
them and came out wrong for leases that do not run whole months. Older reviews keep NULL here.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("document_reviews") as batch:
        batch.add_column(sa.Column("tenancy_end", sa.String(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("document_reviews") as batch:
        batch.drop_column("tenancy_end")
