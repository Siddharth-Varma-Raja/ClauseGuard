"""
Topic feedback: GET /topics and POST .../topic-correction, plus topic and correction on GET /analyses/{id}.
SQLite in memory; GCS, Firebase and Gemini are stubbed.
"""
import asyncio
import itertools
import re
import types

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import noload

from app.api import feedback_router as fr
from app.api import translation_router as tr
from app.api.deps import get_current_user
from app.core.rate_limit import limiter
from app.database import Base, get_db
from app.models.document import Document
from app.models.user import User

LEASE = """1. The monthly rent is €1,800 per month.

2. The Tenant shall pay a deposit of €3,600 on signing.

3. The Landlord may enter the property at any time without prior notice.
"""


@pytest.fixture
def ctx(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with AsyncSession(engine) as s:
            s.add(User(id="user-1", firebase_uid="fb-1", email="tenant@example.com", display_name="Test Tenant"))
            await s.commit()

    asyncio.run(setup())

    async def db_override():
        async with AsyncSession(engine, expire_on_commit=False) as s:
            yield s

    async def user_override(db: AsyncSession = Depends(get_db)):
        # Same query as app.api.deps.get_current_user.
        stmt = select(User).options(noload(User.documents)).where(User.id == "user-1")
        return (await db.execute(stmt)).scalar_one()

    app = FastAPI()
    app.state.limiter = limiter
    app.include_router(tr.router, prefix="/api")
    app.include_router(fr.router, prefix="/api")
    app.dependency_overrides[get_db] = db_override
    app.dependency_overrides[get_current_user] = user_override
    app.dependency_overrides[tr.get_genai_client] = lambda: object()

    deleted, revoked, n = [], [], itertools.count(1)
    monkeypatch.setattr(tr, "delete_from_gcs", deleted.append)
    monkeypatch.setattr(tr, "revoke_refresh_tokens", revoked.append)
    monkeypatch.setattr(tr.magic, "from_buffer", lambda b, mime=True: "application/pdf")

    def fake_pipeline(**kw):
        key = f"documents/user-1/{next(n)}.txt"
        return {"gcs_uri": f"gs://clauseguard-leases-prod/{key}", "gcs_key": key,
                "char_count": len(LEASE), "redacted_text": LEASE}

    monkeypatch.setattr(tr, "run_upload_pipeline", fake_pipeline)

    async def query(stmt):
        async with AsyncSession(engine) as s:
            return (await s.execute(stmt)).scalars().all()

    ns = types.SimpleNamespace(
        client=TestClient(app), deleted=deleted, revoked=revoked, engine=engine,
        query=lambda stmt: asyncio.run(query(stmt)),
    )
    yield ns
    asyncio.run(engine.dispose())


def upload(c) -> dict:
    r = c.client.post("/api/analyses", files={"file": ("lease.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()


def first_clause(c, aid, topic=None):
    clauses = c.client.get(f"/api/analyses/{aid}").json()["clauses"]
    return next(x for x in clauses if topic is None or x["topic"] == topic)


def test_topics_list(ctx):
    r = ctx.client.get("/api/topics")
    assert r.status_code == 200
    keys = [t["key"] for t in r.json()]
    assert "deposit" in keys and "other" in keys and all(t["title"] for t in r.json())


def test_clauses_have_topic_and_no_correction_at_first(ctx):
    aid = upload(ctx)["id"]
    clauses = ctx.client.get(f"/api/analyses/{aid}").json()["clauses"]
    assert clauses and all(c["topic"] for c in clauses)
    assert all(c["correction"] is None for c in clauses)


def test_send_correction_then_it_shows_on_the_clause(ctx):
    aid = upload(ctx)["id"]
    clause = first_clause(ctx, aid)
    new = "fees" if clause["topic"] != "fees" else "repairs"
    r = ctx.client.post(f"/api/analyses/{aid}/clauses/{clause['id']}/topic-correction",
                        json={"topic": new, "note": "  This is about fees.  "})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["topic"] == new and body["note"] == "This is about fees." and body["status"] == "pending"
    again = first_clause(ctx, aid)
    assert again["correction"]["id"] == body["id"] and again["correction"]["topic"] == new


def test_second_correction_for_same_clause_is_409(ctx):
    aid = upload(ctx)["id"]
    clause = first_clause(ctx, aid)
    new = "fees" if clause["topic"] != "fees" else "repairs"
    url = f"/api/analyses/{aid}/clauses/{clause['id']}/topic-correction"
    assert ctx.client.post(url, json={"topic": new}).status_code == 201
    r = ctx.client.post(url, json={"topic": "waiver"})
    assert r.status_code == 409 and "already" in r.json()["detail"]


def test_correction_stores_the_clause_text_and_both_topics(ctx):
    from app.models.topic_correction import TopicCorrection
    aid = upload(ctx)["id"]
    clause = first_clause(ctx, aid)
    new = "fees" if clause["topic"] != "fees" else "repairs"
    ctx.client.post(f"/api/analyses/{aid}/clauses/{clause['id']}/topic-correction", json={"topic": new})
    row = ctx.query(select(TopicCorrection))[0]
    assert row.clause_text == clause["text"] and row.model_topic == clause["topic"] and row.user_topic == new
    assert row.status == "pending" and row.user_id == "user-1"


def test_bad_requests(ctx):
    aid = upload(ctx)["id"]
    clause = first_clause(ctx, aid)
    url = f"/api/analyses/{aid}/clauses/{clause['id']}/topic-correction"
    assert ctx.client.post(url, json={"topic": "not-a-topic"}).status_code == 422       # unknown topic
    assert ctx.client.post(url, json={"topic": clause["topic"]}).status_code == 422     # same topic
    assert ctx.client.post(url, json={"topic": "fees", "note": "x" * 1001}).status_code == 422   # note too long
    assert ctx.client.post(f"/api/analyses/{aid}/clauses/nope/topic-correction",
                           json={"topic": "fees"}).status_code == 404                   # no such clause
    assert ctx.client.post(f"/api/analyses/other/clauses/{clause['id']}/topic-correction",
                           json={"topic": "fees"}).status_code == 404                   # wrong analysis
