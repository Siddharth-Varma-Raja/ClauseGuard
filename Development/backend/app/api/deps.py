from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import make_transient_to_detached, noload
from starlette.concurrency import run_in_threadpool

from app.core import user_cache
from app.core.firebase import verify_id_token
from app.database import get_db
from app.models.user import AuditLog, User

_bearer = HTTPBearer()
DAILY_CHAT_LIMIT = 3


async def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        # A cache miss is a blocking network call to Firebase: run it in a
        # worker thread so parallel requests don't queue behind each other.
        decoded = await run_in_threadpool(verify_id_token, creds.credentials)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Firebase ID token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    firebase_uid: str = decoded["uid"]

    # Account endpoints (/me) always read the row, so a user sees their own
    # profile changes at once even when another process holds a cached copy.
    fresh = request.url.path.rstrip("/").endswith("/me")
    cached = None if fresh else user_cache.get(firebase_uid)

    user: User | None
    if cached is not None:
        # Attach a copy to this request's session without a query, so the
        # handler can use and change it like a loaded row.
        user = User(**cached)
        make_transient_to_detached(user)
        user = await db.merge(user, load=False)
    else:
        # noload: never load the user's documents here; nothing reads them.
        result = await db.execute(
            select(User).options(noload(User.documents)).where(User.firebase_uid == firebase_uid)
        )
        user = result.scalar_one_or_none()
        if user is not None:
            user_cache.put(user)

    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User profile not found.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    request.state.current_user = user
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    from app.models.user import UserRole

    if user.role is not UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required.")
    return user


async def enforce_daily_chat_limit(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Allow at most 3 chatbot questions per user per UTC day."""
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    used_today = await db.scalar(
        select(func.count(AuditLog.id)).where(
            AuditLog.actor_uid == current_user.firebase_uid,
            AuditLog.action == "AI_CHAT_QUESTION",
            AuditLog.created_at >= today_start,
        )
    )

    if (used_today or 0) >= DAILY_CHAT_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"You've reached your daily limit of {DAILY_CHAT_LIMIT} chatbot questions. Please try again tomorrow.",
        )

    return current_user