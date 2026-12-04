"""
Retraining records
==================
training_runs  : one row per "Retrain" click. The API adds it as "queued"; the Cloud Run Job picks it up.
model_versions : one row per model the job saved successfully (where the file is, its sha256, its scores)
current_model  : one row: which version tenants get. "Make current" only updates this row.

The API never writes model files. The job writes each model once, into its own folder under MODEL_ROOT.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class TrainingRun(Base):
    __tablename__ = "training_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")   # queued | running | succeeded | failed
    step: Mapped[str] = mapped_column(String(16), nullable=False, default="adding")     # adding | training | testing | comparing
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    from_version: Mapped[str] = mapped_column(String(32), nullable=False)
    to_version: Mapped[str] = mapped_column(String(32), nullable=False)
    corrections_added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    old_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    new_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    leases_tested: Mapped[int | None] = mapped_column(Integer, nullable=True)
    leases_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)                      # error type only, never clause text


class ModelVersion(Base):
    __tablename__ = "model_versions"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)                  # "v3"
    path: Mapped[str] = mapped_column(String(255), nullable=False)                      # relative to MODEL_ROOT: "v3/clause_classifier_v3.joblib"
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    metrics: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)           # {"macro_f1": .., "old_macro_f1": .., "leases": ..}
    corrections_added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    made_current_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CurrentModel(Base):
    __tablename__ = "current_model"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)               # always 1
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    set_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
