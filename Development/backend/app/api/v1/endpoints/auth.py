from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.config import settings
from app.core.firebase import revoke_refresh_tokens, send_password_reset_email, verify_id_token
from app.core.rate_limit import limiter
from app.database import get_db
from app.models.user import AuditLog, User, UserRole
from app.schemas.user import MessageResponse, RegisterRequest, UserResponse
from app.services.email_sender import send_password_reset_email as deliver_reset_email

router = APIRouter(prefix="/auth", tags=["Auth"])
_bearer = HTTPBearer()


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


def _build_custom_reset_link(email: str) -> str:
    """Rewrites Firebase's default action URL to clauseguard.ie while keeping the valid oobCode."""
    firebase_link = send_password_reset_email(email)
    oob_code = parse_qs(urlparse(firebase_link).query).get("oobCode", [None])[0]
    if not oob_code:
        raise ValueError("Firebase did not return an oobCode.")
    return f"https://clauseguard.ie/reset-password?mode=resetPassword&oobCode={oob_code}"


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(settings.rate_limit_auth)
async def register(
    request: Request,
    body: RegisterRequest,
    creds: HTTPAuthorizationCredentials = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    # Who is registering comes from the verified Firebase ID token. Trusting
    # firebase_uid from the body let anyone create the profile for another
    # person's Firebase account.
    try:
        decoded = await run_in_threadpool(verify_id_token, creds.credentials)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Firebase ID token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    firebase_uid: str = decoded["uid"]
    email: str | None = decoded.get("email")
    if body.firebase_uid and body.firebase_uid != firebase_uid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token does not match this account.")
    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This account has no email address.")

    if not body.gdpr_consent:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="GDPR consent is required to create an account.",
        )

    result = await db.execute(select(User).where(User.firebase_uid == firebase_uid))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User already registered.")

    existing_by_email = (
        await db.execute(select(User).where(User.email == email))
    ).scalar_one_or_none()
    if existing_by_email is not None:
        if existing_by_email.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )
        # Free the unique email on a previously deactivated row so a re-created
        # Firebase account with the same email starts with a fresh profile.
        existing_by_email.email = f"deleted-{existing_by_email.id}@deleted.local"
        existing_by_email.display_name = None
        existing_by_email.phone_number = None
        await db.flush()

    user = User(
        firebase_uid=firebase_uid,
        email=email,
        display_name=body.display_name,
        role=UserRole.TENANT,  # never from the request; admins are set by hand in Cloud SQL
        gdpr_consent_at=datetime.now(timezone.utc),
    )
    db.add(user)

    db.add(
        AuditLog(
            actor_uid=firebase_uid,
            action="REGISTER",
            resource=f"user:{firebase_uid}",
            ip_address=_client_ip(request),
        )
    )

    await db.commit()
    await db.refresh(user)
    return UserResponse.model_validate(user)


@router.post("/logout", response_model=MessageResponse)
@limiter.limit(settings.rate_limit_auth)
async def logout(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    revoke_refresh_tokens(current_user.firebase_uid)

    db.add(
        AuditLog(
            actor_uid=current_user.firebase_uid,
            action="LOGOUT",
            resource=f"user:{current_user.firebase_uid}",
            ip_address=_client_ip(request),
        )
    )
    await db.commit()
    return MessageResponse(message="Session revoked. Please sign in again.")


@router.post("/forgot-password", response_model=MessageResponse)
@limiter.limit(settings.rate_limit_auth)
async def forgot_password(
    request: Request,
    body: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    result = await db.execute(select(User).where(User.email == body.email))
    user: User | None = result.scalar_one_or_none()

    if user:
        try:
            reset_link = await run_in_threadpool(_build_custom_reset_link, body.email)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to generate reset link. Try again later.",
            )

        background_tasks.add_task(deliver_reset_email, body.email, reset_link)

        db.add(
            AuditLog(
                actor_uid=user.firebase_uid,
                action="PASSWORD_RESET_REQUESTED",
                resource=f"user:{user.firebase_uid}",
                ip_address=_client_ip(request),
            )
        )
        await db.commit()

    return MessageResponse(
        message="If an account with that email exists, a reset link has been sent."
    )


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"