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

TOKENS = {"good-token": {"uid": "fb-new", "email": "new@example.com"}}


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

    yield TestClient(app), lambda: asyncio.run(users())
    limiter.enabled = True


def register(client, body, token="good-token"):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.post("/api/auth/register", json=body, headers=headers)


def test_role_in_body_is_ignored(ctx):
    client, users = ctx
    res = register(client, {"role": "admin", "gdpr_consent": True, "display_name": "Eve"})
    assert res.status_code == 201
    assert res.json()["role"] == "tenant"
    [user] = users()
    assert user.role is UserRole.TENANT
    assert (user.firebase_uid, user.email) == ("fb-new", "new@example.com")


def test_uid_and_email_come_from_token(ctx):
    client, users = ctx
    res = register(client, {"firebase_uid": "fb-new", "email": "spoof@example.com", "gdpr_consent": True})
    assert res.status_code == 201
    assert users()[0].email == "new@example.com"


def test_other_persons_uid_is_rejected(ctx):
    client, users = ctx
    res = register(client, {"firebase_uid": "fb-someone-else", "gdpr_consent": True})
    assert res.status_code == 403
    assert users() == []


@pytest.mark.parametrize("token", [None, "forged-token"])
def test_missing_or_bad_token_is_rejected(ctx, token):
    client, users = ctx
    res = register(client, {"firebase_uid": "fb-new", "email": "new@example.com", "gdpr_consent": True}, token=token)
    assert res.status_code in (401, 403)
    assert users() == []
