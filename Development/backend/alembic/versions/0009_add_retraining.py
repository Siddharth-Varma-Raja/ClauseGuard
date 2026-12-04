"""Add retraining tables

topic_corrections.used_in_version : first retrained version that included the correction
retrain_runs                      : one row per retrain
model_versions                    : one row per saved classifier file

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-03
"""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "used_in_version" not in {c["name"] for c in insp.get_columns("topic_corrections")}:
        op.add_column("topic_corrections", sa.Column("used_in_version", sa.String(32), nullable=True))
    if "retrain_runs" not in insp.get_table_names():
        op.create_table(
            "retrain_runs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("status", sa.String(16), nullable=False, server_default="running"),
            sa.Column("step", sa.String(16), nullable=False, server_default="adding"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("from_version", sa.String(32), nullable=False),
            sa.Column("to_version", sa.String(32), nullable=False),
            sa.Column("corrections_added", sa.Integer, nullable=False, server_default="0"),
            sa.Column("old_score", sa.Float, nullable=False, server_default="0"),
            sa.Column("new_score", sa.Float, nullable=True),
            sa.Column("deployed", sa.Boolean, nullable=False, server_default=sa.false()),
            sa.Column("leases_tested", sa.Integer, nullable=True),
            sa.Column("leases_total", sa.Integer, nullable=True),
            sa.Column("error", sa.Text, nullable=True),
            sa.Column("model_file", sa.String(255), nullable=True),
        )
    if "model_versions" not in insp.get_table_names():
        op.create_table(
            "model_versions",
            sa.Column("version", sa.String(32), primary_key=True),
            sa.Column("file_name", sa.String(255), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("corrections_added", sa.Integer, nullable=False, server_default="0"),
            sa.Column("macro_f1", sa.Float, nullable=True),
            sa.Column("result", sa.String(16), nullable=False, server_default="draft"),
            sa.Column("live_since", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table in ("model_versions", "retrain_runs"):
        if table in insp.get_table_names():
            op.drop_table(table)
    if "used_in_version" in {c["name"] for c in insp.get_columns("topic_corrections")}:
        op.drop_column("topic_corrections", "used_in_version")
