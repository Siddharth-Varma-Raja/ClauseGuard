"""
Retraining records
==================
retrain_runs   : one row per "Retrain" click: progress, scores, and whether an admin made it current
model_versions : one row per saved classifier file (clause_classifier_vN.joblib) and its state

The model files themselves live in the folder CLAUSE_MODEL_PATH points at; this table only describes them.
"""
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
import uuid


def _now():
    return datetime.now(timezone.utc)


class RetrainRun(Base):
    __tablename__ = "retrain_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running")    # running | finished | failed
    step: Mapped[str] = mapped_column(String(16), nullable=False, default="adding")      # adding | training | testing | comparing
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    from_version: Mapped[str] = mapped_column(String(32), nullable=False)
    to_version: Mapped[str] = mapped_column(String(32), nullable=False)
    corrections_added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    old_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    new_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    deployed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    leases_tested: Mapped[int | None] = mapped_column(Integer, nullable=True)
    leases_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_file: Mapped[str | None] = mapped_column(String(255), nullable=True)


class ModelVersion(Base):
    __tablename__ = "model_versions"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)                   # "v2"
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    corrections_added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    macro_f1: Mapped[float | None] = mapped_column(Float, nullable=True)
    result: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")     # live | draft | kept | replaced | running | failed
    live_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
