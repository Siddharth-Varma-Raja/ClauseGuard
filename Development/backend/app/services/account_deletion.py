"""Shared GDPR account-deletion helper."""
import logging
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.models.chat import ChatMessage
from app.models.document import Document
from app.models.notice import Notice
from app.models.preference import UserPreference
from app.models.review import ClauseReview, ClauseSource, DocumentReview
from app.models.timeline import TimelineEvent
from app.models.topic_correction import TopicCorrection
from app.models.user import User

logger = logging.getLogger(__name__)


async def purge_user_account(
    db: AsyncSession,
    user: User,
    *,
    delete_file: Callable[[str], None],
    revoke_tokens: Callable[[str], None],
    delete_auth_user: Callable[[str], None],
) -> str:
    """
    Permanently remove all stored files and user-owned records (leases, reviews,
    clauses, sources, chats, topic corrections, notices, timeline events,
    preferences), anonymize the deactivated User row, and revoke/delete Firebase Auth.

    Returns the user's pre-anonymization email address for optional notifications.
    """
    original_email = user.email
    firebase_uid = user.firebase_uid

    docs = (
        await db.execute(select(Document).where(Document.user_id == user.id))
    ).scalars().all()
    for doc in docs:
        if doc.s3_key:
            try:
                delete_file(doc.s3_key)
            except Exception as e:
                logger.error("Error deleting stored file %s: %s", doc.s3_key, e)

    doc_ids = [doc.id for doc in docs]
    if doc_ids:
        review_ids = list(
            (
                await db.execute(
                    select(DocumentReview.id).where(DocumentReview.document_id.in_(doc_ids))
                )
            )
            .scalars()
            .all()
        )
        if review_ids:
            clause_ids = list(
                (
                    await db.execute(
                        select(ClauseReview.id).where(ClauseReview.review_id.in_(review_ids))
                    )
                )
                .scalars()
                .all()
            )
            if clause_ids:
                await db.execute(
                    delete(TopicCorrection).where(TopicCorrection.clause_review_id.in_(clause_ids))
                )
                await db.execute(
                    delete(ClauseSource).where(ClauseSource.clause_review_id.in_(clause_ids))
                )
                await db.execute(delete(ClauseReview).where(ClauseReview.id.in_(clause_ids)))
            await db.execute(delete(DocumentReview).where(DocumentReview.id.in_(review_ids)))
        await db.execute(delete(ChatMessage).where(ChatMessage.document_id.in_(doc_ids)))

    await db.execute(delete(TopicCorrection).where(TopicCorrection.user_id == user.id))
    await db.execute(delete(ChatMessage).where(ChatMessage.user_id == user.id))
    await db.execute(delete(Document).where(Document.user_id == user.id))
    await db.execute(delete(Notice).where(Notice.user_id == user.id))
    await db.execute(delete(TimelineEvent).where(TimelineEvent.user_id == user.id))
    await db.execute(delete(UserPreference).where(UserPreference.user_id == user.id))

    user.is_active = False
    user.email = f"deleted-{user.id}@deleted.local"
    user.display_name = None
    user.phone_number = None
    user.updated_at = datetime.now(timezone.utc)

    await db.commit()

    try:
        await run_in_threadpool(revoke_tokens, firebase_uid)
    except Exception as e:
        logger.warning("Failed to revoke Firebase tokens for %s: %s", firebase_uid, e)

    try:
        await run_in_threadpool(delete_auth_user, firebase_uid)
    except Exception as e:
        logger.warning("Failed to delete Firebase Auth user %s: %s", firebase_uid, e)

    return original_email
