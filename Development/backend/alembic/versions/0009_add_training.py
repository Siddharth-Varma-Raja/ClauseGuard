"""Add retraining tables

topic_corrections.used_in_version : first trained version that included the correction
training_runs                     : one row per retrain (queued by the API, run by the Cloud Run Job)
model_versions                    : each saved model: path, sha256, scores
current_model                     : which version tenants get (one row)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-04
"""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    tables = insp.get_table_names()
    if "used_in_version" not in {c["name"] for c in insp.get_columns("topic_corrections")}:
        op.add_column("topic_corrections", sa.Column("used_in_version", sa.String(32), nullable=True))
    if "training_runs" not in tables:
        op.create_table(
            "training_runs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
            sa.Column("step", sa.String(16), nullable=False, server_default="adding"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("requested_by", sa.String(36), nullable=True),
            sa.Column("from_version", sa.String(32), nullable=False),
            sa.Column("to_version", sa.String(32), nullable=False),
            sa.Column("corrections_added", sa.Integer, nullable=False, server_default="0"),
            sa.Column("old_score", sa.Float, nullable=False, server_default="0"),
            sa.Column("new_score", sa.Float, nullable=True),
            sa.Column("leases_tested", sa.Integer, nullable=True),
            sa.Column("leases_total", sa.Integer, nullable=True),
            sa.Column("error", sa.Text, nullable=True),
        )
        op.create_index("ix_training_runs_status", "training_runs", ["status"])
    if "model_versions" not in tables:
        op.create_table(
            "model_versions",
            sa.Column("version", sa.String(32), primary_key=True),
            sa.Column("path", sa.String(255), nullable=False),
            sa.Column("sha256", sa.String(64), nullable=False),
            sa.Column("metrics", sa.JSON, nullable=False),
            sa.Column("corrections_added", sa.Integer, nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("made_current_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "current_model" not in tables:
        op.create_table(
            "current_model",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
            sa.Column("version", sa.String(32), nullable=False),
            sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("set_by", sa.String(36), nullable=True),
        )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table in ("current_model", "model_versions", "training_runs"):
        if table in insp.get_table_names():
            op.drop_table(table)
    if "used_in_version" in {c["name"] for c in insp.get_columns("topic_corrections")}:
        op.drop_column("topic_corrections", "used_in_version")
