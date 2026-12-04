"""Admin routes and retraining. SQLite file in a temp folder; a tiny labelled file and a tiny model stand in
for the real private ones, so nothing here touches real lease text."""
import asyncio
import json

import joblib
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app import database
from app.api import admin_router, feedback_router
from app.api.deps import get_current_user
from app.core.rate_limit import limiter
from app.database import Base, get_db
from app.models.retrain import ModelVersion, RetrainRun
from app.models.topic_correction import TopicCorrection
from app.models.user import User, UserRole
from app.services.analysis import retrain_service as rs
from language_stream import classifier
from language_stream.train_tfidf import make_hybrid_model

DEPOSIT = ["The tenant shall pay a deposit of one month's rent.", "A security deposit is payable before the keys are handed over.",
           "The deposit will be held by the landlord.", "The landlord returns the deposit at the end."]
OTHER = ["Keep the garden tidy.", "No pets are allowed in the property.", "The tenant must not smoke indoors.", "Bins go out on Tuesdays."]


def _write_labelled(path):
    rows = []
    for lease in ("L1", "L2", "L3"):
        for i, t in enumerate(DEPOSIT):
            rows.append({"lease_id": lease, "idx": i, "text": f"{t} ({lease})", "category": "deposit"})
        for i, t in enumerate(OTHER):
            rows.append({"lease_id": lease, "idx": 10 + i, "text": f"{t} ({lease})", "category": "other"})
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")


def _write_model(path):
    model = make_hybrid_model()
    model.fit(DEPOSIT + OTHER, ["deposit"] * 4 + ["other"] * 4)
    joblib.dump(model, path)


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    models = tmp_path / "models"
    models.mkdir()
    _write_model(models / "clause_classifier_v2.joblib")
    (models / "current.json").write_text(json.dumps({"file": "clause_classifier_v2.joblib", "version": "v2",
                                                     "since": "2026-12-01T10:00:00+00:00"}))
    labelled = tmp_path / "labelled.jsonl"
    _write_labelled(labelled)
    monkeypatch.setenv("CLAUSE_MODEL_PATH", str(models))
    monkeypatch.setenv("LABELLED_CLAUSES_PATH", str(labelled))
    classifier.reset()

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(database, "AsyncSessionLocal", sessions)

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with sessions() as s:
            s.add(User(id="admin-1", firebase_uid="fb-a", email="admin@example.com", role=UserRole.ADMIN))
            s.add(User(id="tenant-1", firebase_uid="fb-t", email="tenant@example.com", role=UserRole.TENANT))
            await s.commit()

    asyncio.run(setup())
    who = {"id": "admin-1"}

    async def db_override():
        async with sessions() as s:
            yield s

    async def user_override(db: AsyncSession = Depends(get_db)):
        return (await db.execute(select(User).where(User.id == who["id"]))).scalar_one()

    app = FastAPI()
    app.state.limiter = limiter
    app.include_router(admin_router.router, prefix="/api")
    app.include_router(feedback_router.router, prefix="/api")
    app.dependency_overrides[get_db] = db_override
    app.dependency_overrides[get_current_user] = user_override

    def run(coro_fn):
        async def go():
            async with sessions() as s:
                return await coro_fn(s)
        return asyncio.run(go())

    class Ctx: pass
    c = Ctx()
    c.client, c.who, c.models, c.run, c.sessions, c.engine = TestClient(app), who, models, run, sessions, engine
    yield c
    classifier.reset()
    asyncio.run(engine.dispose())


async def add_correction_async(c, text, topic, status="pending", used=None):
    async with c.sessions() as s:
        row = TopicCorrection(user_id="tenant-1", clause_text=text, model_topic="other", user_topic=topic,
                              status=status, used_in_version=used)
        s.add(row)
        await s.commit()
        return row.id


def add_correction(c, text, topic, status="pending", used=None):
    return c.run(lambda s: _add(s, text, topic, status, used))


async def _add(s, text, topic, status, used):
    row = TopicCorrection(user_id="tenant-1", clause_text=text, model_topic="other", user_topic=topic,
                          status=status, used_in_version=used)
    s.add(row)
    await s.commit()
    return row.id


# ── access ───────────────────────────────────────────────────────────────────

def test_only_admins_can_use_admin_routes(ctx):
    ctx.who["id"] = "tenant-1"
    for method, url in [("get", "/api/admin/corrections"), ("get", "/api/admin/model"),
                        ("get", "/api/admin/model/versions"), ("post", "/api/admin/retrain"),
                        ("get", "/api/admin/retrain/latest")]:
        assert getattr(ctx.client, method)(url).status_code == 403, url


# ── corrections ──────────────────────────────────────────────────────────────

def test_review_queue_approve_reject_and_undo(ctx):
    a = add_correction(ctx, "Money held as security.", "deposit")
    add_correction(ctx, "Already decided.", "fees", status="rejected")
    queue = ctx.client.get("/api/admin/corrections?status=pending").json()
    assert [q["id"] for q in queue] == [a]
    assert set(queue[0]) == {"id", "clauseText", "modelTopic", "userTopic", "note", "status", "createdAt"}
    for new in ("approved", "rejected", "pending"):
        r = ctx.client.patch(f"/api/admin/corrections/{a}", json={"status": new})
        assert r.status_code == 200 and r.json()["status"] == new
    assert ctx.client.patch("/api/admin/corrections/nope", json={"status": "approved"}).status_code == 404
    assert ctx.client.patch(f"/api/admin/corrections/{a}", json={"status": "bogus"}).status_code == 422
    assert len(ctx.client.get("/api/admin/corrections").json()) == 2          # no filter: all


def test_a_correction_already_used_cannot_be_changed(ctx):
    a = add_correction(ctx, "Used already.", "deposit", status="approved", used="v3")
    r = ctx.client.patch(f"/api/admin/corrections/{a}", json={"status": "rejected"})
    assert r.status_code == 409 and "v3" in r.json()["detail"]


# ── model ────────────────────────────────────────────────────────────────────

def test_model_summary_and_versions(ctx):
    add_correction(ctx, "waiting 1", "deposit")
    add_correction(ctx, "waiting 2", "deposit")
    add_correction(ctx, "approved", "deposit", status="approved")
    m = ctx.client.get("/api/admin/model").json()
    assert m["version"] == "v2" and m["waiting"] == 2 and m["approvedSinceRetrain"] == 1
    assert m["liveSince"].startswith("2026-12-01") and m["macroF1"] is None
    versions = ctx.client.get("/api/admin/model/versions").json()
    assert [(v["version"], v["result"]) for v in versions] == [("v2", "live")]


def test_nothing_to_retrain_with(ctx):
    r = ctx.client.post("/api/admin/retrain")
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "finished" and body["correctionsAdded"] == 0 and body["deployed"] is False
    assert [v["version"] for v in ctx.client.get("/api/admin/model/versions").json()] == ["v2"]


def test_retrain_setup_errors_are_clear(ctx, monkeypatch):
    add_correction(ctx, "x", "deposit", status="approved")
    monkeypatch.setenv("LABELLED_CLAUSES_PATH", "")
    r = ctx.client.post("/api/admin/retrain")
    assert r.status_code == 503 and "LABELLED_CLAUSES_PATH" in r.json()["detail"]


def test_second_retrain_while_one_runs_is_409(ctx, monkeypatch):
    add_correction(ctx, "x", "deposit", status="approved")
    async def add(s):
        s.add(RetrainRun(from_version="v2", to_version="v3", status="running", corrections_added=1))
        await s.commit()
    ctx.run(add)
    r = ctx.client.post("/api/admin/retrain")
    assert r.status_code == 409 and "already running" in r.json()["detail"]


# ── a whole retrain, then make it current ────────────────────────────────────

@pytest.mark.asyncio
async def test_retrain_saves_a_draft_then_deploy_makes_it_current(ctx):
    await add_correction_async(ctx, "Money kept as security for the home.", "deposit", status="approved")
    await add_correction_async(ctx, "Not yet approved.", "deposit", status="pending")

    async with ctx.sessions() as db:
        run = await rs.start_run(db)
        assert run.status == "running" and run.to_version == "v3" and run.corrections_added == 1
        run_id = run.id
    await asyncio.gather(*rs._tasks)

    async with ctx.sessions() as db:
        run = await db.get(RetrainRun, run_id)
        assert run.status == "finished" and run.error is None and run.deployed is False
        assert run.new_score is not None and run.old_score is not None
        assert run.leases_tested == run.leases_total == 3
        assert (ctx.models / "clause_classifier_v3.joblib").is_file()
        v3 = await db.get(ModelVersion, "v3")
        assert v3.result in ("draft", "kept") and v3.macro_f1 == run.new_score
        v2 = await db.get(ModelVersion, "v2")
        assert v2.result == "live" and v2.macro_f1 == run.old_score          # the live model got its score
        used = (await db.execute(select(TopicCorrection.used_in_version).where(TopicCorrection.status == "approved"))).scalars().all()
        assert used == ["v3"]
        pending_used = (await db.execute(select(TopicCorrection.used_in_version).where(TopicCorrection.status == "pending"))).scalars().all()
        assert pending_used == [None]

    # Nothing changed for tenants yet
    assert json.loads((ctx.models / "current.json").read_text())["file"] == "clause_classifier_v2.joblib"
    assert classifier.classifier_name() == "hybrid-clause_classifier_v2"

    r = ctx.client.post(f"/api/admin/retrain/{run_id}/deploy")
    assert r.status_code == 200 and r.json()["deployed"] is True
    assert json.loads((ctx.models / "current.json").read_text())["file"] == "clause_classifier_v3.joblib"
    assert classifier.classifier_name() == "hybrid-clause_classifier_v3"
    results = {v["version"]: v["result"] for v in ctx.client.get("/api/admin/model/versions").json()}
    assert results == {"v2": "replaced", "v3": "live"}
    assert ctx.client.get("/api/admin/model").json()["version"] == "v3"
    assert ctx.client.post(f"/api/admin/retrain/{run_id}/deploy").status_code == 200   # again: still fine
    latest = ctx.client.get("/api/admin/retrain/latest").json()
    assert latest["id"] == run_id and latest["deployed"] is True


def test_deploy_needs_a_finished_run_with_a_model(ctx):
    async def add(s):
        r = RetrainRun(from_version="v2", to_version="v3", status="failed", error="x")
        s.add(r)
        await s.commit()
        return r.id
    rid = ctx.run(add)
    assert ctx.client.post(f"/api/admin/retrain/{rid}/deploy").status_code == 409
    assert ctx.client.post("/api/admin/retrain/nope/deploy").status_code == 404


def test_latest_retrain_is_null_before_any_run(ctx):
    r = ctx.client.get("/api/admin/retrain/latest")
    assert r.status_code == 200 and r.json() is None


@pytest.mark.asyncio
async def test_a_failed_retrain_is_recorded_without_clause_text(ctx, monkeypatch):
    await add_correction_async(ctx, "Secret clause text.", "deposit", status="approved")
    def boom(*a, **k):
        raise ValueError("Secret clause text.")
    monkeypatch.setattr(rs, "_phase_prepare", boom)
    async with ctx.sessions() as db:
        run_id = (await rs.start_run(db)).id
    await asyncio.gather(*rs._tasks)
    async with ctx.sessions() as db:
        run = await db.get(RetrainRun, run_id)
        assert run.status == "failed" and "ValueError" in run.error and "Secret" not in run.error
        assert (await db.get(ModelVersion, "v3")).result == "failed"
