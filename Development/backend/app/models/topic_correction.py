"""
Topic corrections
=================
A tenant says the topic ClauseGuard gave a clause is wrong, or that its risk level is wrong, or both.
An admin approves or rejects it. Only approved corrections that carry a topic are used when the clause
classifier is retrained (language_stream/retrain.py): the risk level comes from the rules, not the classifier,
so a suggested risk is only kept for the admin to read and use when reviewing rules.

The clause text is copied into the row (it is already redacted when the analysis is saved). If the lease
or the user is deleted, the correction is deleted with it (GDPR). A model that was already trained from it is
not changed.
"""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class CorrectionStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class TopicCorrection(Base):
    __tablename__ = "topic_corrections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    clause_review_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("clause_reviews.id", ondelete="CASCADE"), nullable=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    clause_text: Mapped[str] = mapped_column(Text, nullable=False)
    # None when the tenant only suggested a different risk level (or the clause was saved without a topic).
    model_topic: Mapped[str | None] = mapped_column(String(32), nullable=True)
    user_topic: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # high, medium, low or info; None when the tenant only corrected the topic. Never used for training.
    suggested_risk: Mapped[str | None] = mapped_column(String(8), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=CorrectionStatus.PENDING.value)
    # The first retrained version that included this correction (None until a retrain has used it).
    used_in_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        # One correction per tenant per clause (the API answers 409 for a second one).
        UniqueConstraint("clause_review_id", "user_id", name="uq_topic_corrections_clause_user"),
        Index("ix_topic_corrections_status", "status"),
    )
