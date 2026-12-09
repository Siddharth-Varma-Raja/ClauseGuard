"""
/auth/register must take the account from the Firebase ID token and always
create a tenant. Before this, the body chose firebase_uid and role, so anyone
could register as "admin". SQLite in memory; Firebase is stubbed.
"""
import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.endpoints import auth as auth_endpoint
from app.core.rate_limit import limiter
from app.database import Base, get_db
from app.models.user import User, UserRole

TOKENS = {
    "good-token": {"uid": "fb-new", "email": "new@example.com"},
    "recreated-token": {"uid": "fb-recreated", "email": "new@example.com"},
}


@pytest.fixture
def ctx(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(setup())

    async def db_override():
        async with AsyncSession(engine, expire_on_commit=False) as s:
            yield s

    def fake_verify(token):
        if token not in TOKENS:
            raise ValueError("bad token")
        return TOKENS[token]

    monkeypatch.setattr(auth_endpoint, "verify_id_token", fake_verify)
    limiter.enabled = False

    app = FastAPI()
    app.state.limiter = limiter
    app.include_router(auth_endpoint.router, prefix="/api")
    app.dependency_overrides[get_db] = db_override

    async def users():
        async with AsyncSession(engine) as s:
            return (await s.execute(select(User))).scalars().all()

    async def deactivate_all():
        async with AsyncSession(engine) as s:
            rows = (await s.execute(select(User))).scalars().all()
            for u in rows:
                u.is_active = False
            await s.commit()

    yield TestClient(app), lambda: asyncio.run(users()), lambda: asyncio.run(deactivate_all())
    limiter.enabled = True


def register(client, body, token="good-token"):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.post("/api/auth/register", json=body, headers=headers)


def test_role_in_body_is_ignored(ctx):
    client, users, _ = ctx
    res = register(client, {"role": "admin", "gdpr_consent": True, "display_name": "Eve"})
    assert res.status_code == 201
    assert res.json()["role"] == "tenant"
    [user] = users()
    assert user.role is UserRole.TENANT
    assert (user.firebase_uid, user.email) == ("fb-new", "new@example.com")


def test_uid_and_email_come_from_token(ctx):
    client, users, _ = ctx
    res = register(client, {"firebase_uid": "fb-new", "email": "spoof@example.com", "gdpr_consent": True})
    assert res.status_code == 201
    assert users()[0].email == "new@example.com"


def test_other_persons_uid_is_rejected(ctx):
    client, users, _ = ctx
    res = register(client, {"firebase_uid": "fb-someone-else", "gdpr_consent": True})
    assert res.status_code == 403
    assert users() == []


@pytest.mark.parametrize("token", [None, "forged-token"])
def test_missing_or_bad_token_is_rejected(ctx, token):
    client, users, _ = ctx
    res = register(client, {"firebase_uid": "fb-new", "email": "new@example.com", "gdpr_consent": True}, token=token)
    assert res.status_code in (401, 403)
    assert users() == []


def test_reregister_after_deactivation_frees_email(ctx):
    client, users, deactivate_all = ctx
    assert register(client, {"gdpr_consent": True, "display_name": "Old"}).status_code == 201
    deactivate_all()

    res = register(client, {"gdpr_consent": True, "display_name": "New"}, token="recreated-token")
    assert res.status_code == 201
    all_users = users()
    assert len(all_users) == 2
    old_user = next(u for u in all_users if u.firebase_uid == "fb-new")
    new_user = next(u for u in all_users if u.firebase_uid == "fb-recreated")
    assert old_user.is_active is False
    assert old_user.email.startswith("deleted-")
    assert new_user.is_active is True
    assert new_user.email == "new@example.com"
    assert new_user.display_name == "New"


def test_duplicate_active_email_returns_409(ctx):
    client, users, _ = ctx
    assert register(client, {"gdpr_consent": True}).status_code == 201
    res = register(client, {"gdpr_consent": True}, token="recreated-token")
    assert res.status_code == 409
    assert len(users()) == 1
