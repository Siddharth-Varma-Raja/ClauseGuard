"""Admin routes: corrections, model, versions, queueing a retrain, making a version current.
SQLite file in a temp folder; a tiny model and tiny labelled file stand in for the real private ones."""
import asyncio
import json
from datetime import datetime, timedelta, timezone

import joblib
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api import admin_router, feedback_router
from app.api.deps import get_current_user
from app.core.rate_limit import limiter
from app.database import Base, get_db
from app.jobs import retrain_job
from app.models.retrain import CurrentModel, ModelVersion, TrainingRun
from app.models.topic_correction import TopicCorrection
from app.models.user import User, UserRole
from app.services.analysis import retrain_service as rs
from app.services.analysis.model_pointer import read_current
from language_stream import classifier
from language_stream.train_tfidf import make_hybrid_model

DEPOSIT = ["The tenant shall pay a deposit of one month's rent.", "A security deposit is payable before the keys are handed over.",
           "The deposit will be held by the landlord.", "The landlord returns the deposit at the end."]
OTHER = ["Keep the garden tidy.", "No pets are allowed in the property.", "The tenant must not smoke indoors.", "Bins go out on Tuesdays."]


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    models = tmp_path / "models"
    models.mkdir()
    fallback = tmp_path / "clause_classifier_v2.joblib"
    model = make_hybrid_model()
    model.fit(DEPOSIT + OTHER, ["deposit"] * 4 + ["other"] * 4)
    joblib.dump(model, fallback)
    rows = []
    for lease in ("L1", "L2", "L3"):
        rows += [{"lease_id": lease, "idx": i, "text": f"{t} ({lease})", "category": "deposit"} for i, t in enumerate(DEPOSIT)]
        rows += [{"lease_id": lease, "idx": 10 + i, "text": f"{t} ({lease})", "category": "other"} for i, t in enumerate(OTHER)]
    labelled = tmp_path / "labelled.jsonl"
    labelled.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")

    monkeypatch.setenv("CLAUSE_MODEL_PATH", str(fallback))
    monkeypatch.setenv("RETRAIN_JOB_NAME", "projects/p/locations/l/jobs/retrain")
    monkeypatch.delenv("MIN_MODEL_MACRO_F1", raising=False)
    triggered = []
    monkeypatch.setattr(rs, "trigger_job", lambda: triggered.append(1))
    classifier.set_pointer_source(None)

    url = tmp_path / "test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{url}")
    sync_engine = create_engine(f"sqlite:///{url}")
    sessions = async_sessionmaker(engine, expire_on_commit=False)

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

    def run(fn):
        async def go():
            async with sessions() as s:
                return await fn(s)
        return asyncio.run(go())

    class Ctx: pass
    c = Ctx()
    c.client, c.who, c.models, c.run = TestClient(app), who, models, run
    c.labelled, c.sync_engine, c.triggered, c.fallback = str(labelled), sync_engine, triggered, fallback
    yield c
    classifier.set_pointer_source(None)
    asyncio.run(engine.dispose())


def add_correction(c, text, topic, status="pending", used=None):
    async def go(s):
        row = TopicCorrection(user_id="tenant-1", clause_text=text, model_topic="other", user_topic=topic,
                              status=status, used_in_version=used)
        s.add(row)
        await s.commit()
        return row.id
    return c.run(go)


# ── access ───────────────────────────────────────────────────────────────────

def test_only_admins_can_use_admin_routes(ctx):
    ctx.who["id"] = "tenant-1"
    for method, url in [("get", "/api/admin/corrections"), ("get", "/api/admin/model"),
                        ("get", "/api/admin/model/versions"), ("post", "/api/admin/retrain"),
                        ("get", "/api/admin/retrain/latest"), ("post", "/api/admin/retrain/x/deploy")]:
        assert getattr(ctx.client, method)(url).status_code == 403, url


# ── corrections ──────────────────────────────────────────────────────────────

def test_review_queue_approve_reject_and_undo(ctx):
    a = add_correction(ctx, "Money held as security.", "deposit")
    add_correction(ctx, "Already decided.", "fees", status="rejected")
    queue = ctx.client.get("/api/admin/corrections?status=pending").json()
    assert [q["id"] for q in queue] == [a]
    assert set(queue[0]) == {"id", "clauseText", "modelTopic", "userTopic", "modelRisk", "suggestedRisk", "note", "status", "createdAt"}
    for new in ("approved", "rejected", "pending"):
        r = ctx.client.patch(f"/api/admin/corrections/{a}", json={"status": new})
        assert r.status_code == 200 and r.json()["status"] == new
    assert ctx.client.patch("/api/admin/corrections/nope", json={"status": "approved"}).status_code == 404
    assert ctx.client.patch(f"/api/admin/corrections/{a}", json={"status": "bogus"}).status_code == 422
    assert len(ctx.client.get("/api/admin/corrections").json()) == 2


def test_a_correction_already_used_cannot_be_changed(ctx):
    a = add_correction(ctx, "Used already.", "deposit", status="approved", used="v3")
    r = ctx.client.patch(f"/api/admin/corrections/{a}", json={"status": "rejected"})
    assert r.status_code == 409 and "v3" in r.json()["detail"]


# ── model ────────────────────────────────────────────────────────────────────

def test_the_fallback_model_is_current_until_a_version_is_made_current(ctx):
    add_correction(ctx, "waiting 1", "deposit")
    add_correction(ctx, "approved", "deposit", status="approved")
    m = ctx.client.get("/api/admin/model").json()
    assert m["version"] == "v2" and m["waiting"] == 1 and m["approvedSinceRetrain"] == 1
    assert m["liveSince"] is None and m["macroF1"] is None
    assert [(v["version"], v["result"]) for v in ctx.client.get("/api/admin/model/versions").json()] == [("v2", "live")]


def test_nothing_to_retrain_with_starts_no_job(ctx):
    body = ctx.client.post("/api/admin/retrain").json()
    assert body["status"] == "finished" and body["correctionsAdded"] == 0 and body["deployed"] is False
    assert ctx.triggered == []
    assert [v["version"] for v in ctx.client.get("/api/admin/model/versions").json()] == ["v2"]


def test_retrain_without_a_job_configured_is_503(ctx, monkeypatch):
    add_correction(ctx, "x", "deposit", status="approved")
    monkeypatch.delenv("RETRAIN_JOB_NAME")
    r = ctx.client.post("/api/admin/retrain")
    assert r.status_code == 503 and "RETRAIN_JOB_NAME" in r.json()["detail"]


def test_retrain_queues_a_run_starts_the_job_once_and_blocks_a_second(ctx):
    add_correction(ctx, "x", "deposit", status="approved")
    r = ctx.client.post("/api/admin/retrain")
    assert r.status_code == 202
    body = r.json()
    assert (body["status"], body["step"], body["fromVersion"], body["toVersion"], body["correctionsAdded"]) == ("running", "adding", "v2", "v3", 1)
    assert len(ctx.triggered) == 1
    again = ctx.client.post("/api/admin/retrain")
    assert again.status_code == 409 and "already" in again.json()["detail"]
    assert len(ctx.triggered) == 1
    versions = {v["version"]: v["result"] for v in ctx.client.get("/api/admin/model/versions").json()}
    assert versions == {"v2": "live", "v3": "running"}
    assert ctx.client.get("/api/admin/retrain/latest").json()["id"] == body["id"]


def test_if_the_job_cannot_be_started_the_run_fails_and_a_new_one_can_be_tried(ctx, monkeypatch):
    add_correction(ctx, "x", "deposit", status="approved")
    def refuse():
        raise ConnectionError("no permission")
    monkeypatch.setattr(rs, "trigger_job", refuse)
    r = ctx.client.post("/api/admin/retrain")
    assert r.status_code == 502
    latest = ctx.client.get("/api/admin/retrain/latest").json()
    assert latest["status"] == "failed" and "could not be started" in latest["error"]
    monkeypatch.setattr(rs, "trigger_job", lambda: ctx.triggered.append(1))
    assert ctx.client.post("/api/admin/retrain").status_code == 202


def test_a_run_that_never_started_is_closed_instead_of_waiting_forever(ctx):
    async def add(s):
        s.add(TrainingRun(from_version="v2", to_version="v3", status="queued", corrections_added=1,
                          created_at=datetime.now(timezone.utc) - timedelta(hours=2)))
        await s.commit()
    ctx.run(add)
    latest = ctx.client.get("/api/admin/retrain/latest").json()
    assert latest["status"] == "failed"


def test_latest_retrain_is_null_before_any_run(ctx):
    r = ctx.client.get("/api/admin/retrain/latest")
    assert r.status_code == 200 and r.json() is None


# ── queue → job → make current ───────────────────────────────────────────────

def test_a_whole_retrain_then_make_current(ctx, monkeypatch):
    monkeypatch.setenv("MODEL_ROOT", str(ctx.models))
    add_correction(ctx, "Money kept as security for the home.", "deposit", status="approved")
    run_id = ctx.client.post("/api/admin/retrain").json()["id"]

    assert retrain_job.run_next(ctx.sync_engine, ctx.labelled, str(ctx.models)) == run_id      # the job runs on its own

    latest = ctx.client.get("/api/admin/retrain/latest").json()
    assert latest["status"] == "finished" and latest["deployed"] is False and latest["error"] is None
    assert latest["leasesTested"] == latest["leasesTotal"] == 3 and latest["newScore"] is not None
    versions = {v["version"]: v["result"] for v in ctx.client.get("/api/admin/model/versions").json()}
    assert versions["v2"] == "live" and versions["v3"] in ("draft", "kept")                    # still a draft
    assert ctx.client.get("/api/admin/model").json()["version"] == "v2"
    assert classifier.classifier_name() == "hybrid-clause_classifier_v2"                       # tenants unchanged

    r = ctx.client.post(f"/api/admin/retrain/{run_id}/deploy")
    assert r.status_code == 200 and r.json()["deployed"] is True
    assert ctx.client.post(f"/api/admin/retrain/{run_id}/deploy").status_code == 200           # again: still fine
    versions = {v["version"]: v["result"] for v in ctx.client.get("/api/admin/model/versions").json()}
    assert versions == {"v2": "replaced", "v3": "live"}
    m = ctx.client.get("/api/admin/model").json()
    assert m["version"] == "v3" and m["macroF1"] == latest["newScore"] and m["liveSince"]

    # The loader reads the pointer from the database and checks the file's checksum.
    classifier.set_pointer_source(lambda: read_current(ctx.sync_engine, str(ctx.models)))
    assert classifier.classifier_name() == "hybrid-clause_classifier_v3"


def test_a_version_below_the_minimum_score_cannot_be_made_current(ctx, monkeypatch):
    add_correction(ctx, "x", "deposit", status="approved")
    run_id = ctx.client.post("/api/admin/retrain").json()["id"]
    retrain_job.run_next(ctx.sync_engine, ctx.labelled, str(ctx.models))
    monkeypatch.setenv("MIN_MODEL_MACRO_F1", "1.5")
    r = ctx.client.post(f"/api/admin/retrain/{run_id}/deploy")
    assert r.status_code == 409 and "minimum" in r.json()["detail"]
    assert ctx.client.get("/api/admin/model").json()["version"] == "v2"


def test_deploy_needs_a_succeeded_run_with_a_model(ctx):
    async def add(s):
        r = TrainingRun(from_version="v2", to_version="v3", status="failed", error="x")
        s.add(r)
        await s.commit()
        return r.id
    rid = ctx.run(add)
    assert ctx.client.post(f"/api/admin/retrain/{rid}/deploy").status_code == 409
    assert ctx.client.post("/api/admin/retrain/nope/deploy").status_code == 404


def _version_row(c, version, new, old, run_status="succeeded"):
    async def go(s):
        s.add(ModelVersion(version=version, path=f"{version}/m.joblib", sha256="ab" * 32, created_at=datetime.now(timezone.utc),
                           metrics={"macro_f1": new, "old_macro_f1": old}, corrections_added=1))
        r = TrainingRun(from_version="v2", to_version=version, status=run_status, corrections_added=1, old_score=old, new_score=new)
        s.add(r)
        await s.commit()
        return r.id
    return c.run(go)


def test_a_version_clearly_worse_than_the_one_it_replaces_cannot_be_made_current(ctx):
    rid = _version_row(ctx, "v3", new=0.60, old=0.70)                  # above the floor, but 0.10 below the current model
    r = ctx.client.post(f"/api/admin/retrain/{rid}/deploy")
    assert r.status_code == 409 and "below v2" in r.json()["detail"]
    assert ctx.client.get("/api/admin/model").json()["version"] == "v2"


def test_a_version_within_one_point_of_the_current_model_can_be_made_current(ctx):
    rid = _version_row(ctx, "v3", new=0.695, old=0.70)
    assert ctx.client.post(f"/api/admin/retrain/{rid}/deploy").status_code == 200
    assert ctx.client.get("/api/admin/model").json()["version"] == "v3"


def test_the_default_floor_is_just_under_the_current_model_score(ctx):
    rid = _version_row(ctx, "v3", new=0.46, old=0.46)                  # not worse than its predecessor, but under the 0.47 floor
    r = ctx.client.post(f"/api/admin/retrain/{rid}/deploy")
    assert r.status_code == 409 and "minimum of 0.47" in r.json()["detail"]


def test_a_suggested_risk_alone_never_counts_as_a_training_correction(ctx):
    async def go(s):
        s.add(TopicCorrection(user_id="tenant-1", clause_text="Only the risk was disputed.", model_topic="other",
                              user_topic=None, suggested_risk="low", status="approved"))
        await s.commit()
    ctx.run(go)
    add_correction(ctx, "A topic correction.", "deposit", status="approved")
    assert ctx.client.get("/api/admin/model").json()["approvedSinceRetrain"] == 1      # only the one with a topic
    queue = ctx.client.get("/api/admin/corrections?status=approved").json()
    risk_only = next(q for q in queue if q["clauseText"] == "Only the risk was disputed.")
    assert risk_only["userTopic"] is None and risk_only["suggestedRisk"] == "low" and risk_only["modelRisk"] is None
