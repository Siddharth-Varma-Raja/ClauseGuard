"""
Topic feedback
==============
GET  /api/topics                                             the topics a tenant can pick from
POST /api/analyses/{analysis_id}/clauses/{clause_id}/topic-correction   a tenant says the topic is wrong

A correction starts as "pending". An admin approves or rejects it (added in the admin routes); only
approved corrections are used to retrain the classifier.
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
    if body.topic not in TOPIC_TITLES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="That topic is not one we know.")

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
    if not clause.topic:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="This clause has no topic to correct.")
    if body.topic == clause.topic:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="That is already the topic we gave this clause.")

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
        user_topic=body.topic,
        note=note,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return CorrectionOut(
        id=row.id, topic=row.user_topic, note=row.note, status=row.status,
        created_at=row.created_at.isoformat(),
    )
