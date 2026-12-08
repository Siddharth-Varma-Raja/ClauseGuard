"""
Topic feedback
==============
GET  /api/topics                                             the topics a tenant can pick from
POST /api/analyses/{analysis_id}/clauses/{clause_id}/topic-correction   a tenant says the topic and/or risk is wrong

The body has an optional "topic" and an optional "suggestedRisk" ("high", "medium", "low" or "info"); at least
one is needed (400 if both are missing). A correction starts as "pending". An admin approves or rejects it
(added in the admin routes); only approved corrections with a topic are used to retrain the classifier.
A suggested risk is kept for the admin: the risk level comes from the rules, not the classifier.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.document import Document
from app.models.review import ClauseReview, DocumentReview
from app.models.topic_correction import TopicCorrection
from app.models.user import User
from app.schemas.translation import CorrectionOut, TopicCorrectionRequest, TopicItem
from language_stream.feedback import LABELS

router = APIRouter(tags=["Feedback"])

# Plain-English names shown to tenants. The keys must match language_stream.feedback.LABELS.
TOPIC_TITLES = {
    "deposit": "Deposit",
    "notice_period": "Notice period",
    "rent_review": "Rent review",
    "termination": "Ending the tenancy",
    "repairs": "Repairs",
    "access": "Landlord access",
    "fees": "Fees and charges",
    "waiver": "Giving up your rights",
    "other": "Something else",
}
assert set(TOPIC_TITLES) == LABELS

# The four levels the app shows, and what each backend risk level is called in them.
RISK_CHOICES = {"high", "medium", "low", "info"}
RISK_OF_LEVEL = {"likely_unenforceable": "high", "needs_review": "medium", "compliant": "low", "informational": "info"}


def model_risk_of(risk_level) -> str:
    """High / medium / low / info for a clause's backend risk level."""
    value = risk_level.value if hasattr(risk_level, "value") else str(risk_level)
    return RISK_OF_LEVEL.get(value, "info")


@router.get("/topics", response_model=list[TopicItem])
async def list_topics(current_user: User = Depends(get_current_user)) -> list[TopicItem]:
    return [TopicItem(key=k, title=t) for k, t in TOPIC_TITLES.items()]


@router.post(
    "/analyses/{analysis_id}/clauses/{clause_id}/topic-correction",
    response_model=CorrectionOut,
    status_code=status.HTTP_201_CREATED,
)
async def send_topic_correction(
    analysis_id: str,
    clause_id: str,
    body: TopicCorrectionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CorrectionOut:
    if body.topic is None and body.suggested_risk is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Send a topic, a risk level, or both.")
    if body.topic is not None and body.topic not in TOPIC_TITLES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="That topic is not one we know.")
    if body.suggested_risk is not None and body.suggested_risk not in RISK_CHOICES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="That risk level is not one we know.")

    clause = (await db.execute(
        select(ClauseReview)
        .join(DocumentReview, ClauseReview.review_id == DocumentReview.id)
        .join(Document, DocumentReview.document_id == Document.id)
        .where(
            ClauseReview.id == clause_id,
            DocumentReview.document_id == analysis_id,
            Document.user_id == current_user.id,
            Document.is_deleted == False,  # noqa: E712
        )
    )).scalar_one_or_none()
    if clause is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Clause or analysis not found.")
    if body.topic is not None and not clause.topic:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="This clause has no topic to correct.")
    # A value that matches what we already show is not a correction: it is dropped, and if nothing is left, refused.
    topic = body.topic if body.topic != clause.topic else None
    risk = body.suggested_risk if body.suggested_risk != model_risk_of(clause.risk_level) else None
    if topic is None and risk is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="That is already the topic and risk level we gave this clause.",
        )

    already = (await db.execute(
        select(TopicCorrection.id).where(
            TopicCorrection.clause_review_id == clause.id,
            TopicCorrection.user_id == current_user.id,
        )
    )).first()
    if already:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="You have already sent a correction for this clause.")

    note = (body.note or "").strip() or None
    row = TopicCorrection(
        clause_review_id=clause.id,
        user_id=current_user.id,
        clause_text=clause.clause_text,          # already redacted when the analysis was saved
        model_topic=clause.topic,
        user_topic=topic,
        suggested_risk=risk,
        note=note,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return CorrectionOut(
        id=row.id, topic=row.user_topic, suggested_risk=row.suggested_risk, note=row.note,
        status=row.status, created_at=row.created_at.isoformat(),
    )
