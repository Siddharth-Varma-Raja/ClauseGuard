"""Retraining, API side: queue a run, start the Cloud Run Job, show progress, make a version current.

The API never trains and never writes model files. Training happens in the retraining job
(app/jobs/retrain_job.py), which has its own service account, reads the private labelled data and writes
each model once into its own folder. The API only:
  * adds a "queued" row to training_runs and starts the job (POST /admin/retrain),
  * reads progress the job writes to training_runs,
  * updates the current_model row (POST /admin/retrain/{id}/deploy), which the loader checks every few minutes.
Needs RETRAIN_JOB_NAME (projects/<project>/locations/<region>/jobs/<job>) to start the job.
"""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.models.retrain import CurrentModel, ModelVersion, TrainingRun
from app.models.topic_correction import CorrectionStatus, TopicCorrection

log = logging.getLogger(__name__)

STALE_QUEUED = timedelta(minutes=30)       # the job never picked it up
STALE_RUNNING = timedelta(minutes=100)     # the job started but never finished (the job task times out at 90 minutes)
DEFAULT_MIN_SCORE = 0.47                   # a version scoring below this cannot be made current (the keyword baseline scores 0.471)
TOLERANCE = 0.01                           # ...and it may not score more than this below the model it replaces


class SetupError(Exception):
    """Retraining is not set up on this server. The message is safe to show to an admin."""


class JobStartError(Exception):
    """The retraining job could not be started."""


def _now():
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def min_score() -> float:
    try:
        return float(os.getenv("MIN_MODEL_MACRO_F1", DEFAULT_MIN_SCORE))
    except ValueError:
        return DEFAULT_MIN_SCORE


# ── starting the job ────────────────────────────────────────────────────────

def trigger_job() -> None:
    """Ask Cloud Run to start the retraining job (blocking; call it in a worker thread)."""
    name = os.getenv("RETRAIN_JOB_NAME", "").strip()
    if not name:
        raise SetupError("Retraining is not set up on this server: RETRAIN_JOB_NAME is not set.")
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    resp = AuthorizedSession(creds).post(f"https://run.googleapis.com/v2/{name}:run", json={}, timeout=30)
    resp.raise_for_status()


# ── what is current ─────────────────────────────────────────────────────────

def fallback_version() -> str | None:
    """The model shipped with the deployment (CLAUSE_MODEL_PATH), named like clause_classifier_v2.joblib -> v2."""
    m = re.search(r"_v(\d+)\.joblib$", os.getenv("CLAUSE_MODEL_PATH", "").strip())
    return f"v{m.group(1)}" if m else None


async def current_info(db: AsyncSession) -> dict | None:
    """{"version", "since", "score"} for the model tenants get now, or None if only the keyword baseline."""
    cm = await db.get(CurrentModel, 1)
    if cm:
        mv = await db.get(ModelVersion, cm.version)
        return {"version": cm.version, "since": _aware(cm.set_at),
                "score": (mv.metrics or {}).get("macro_f1") if mv else None}
    fb = fallback_version()
    if fb is None:
        return None
    # The fallback model has no row. Its score is known once a run has tested it.
    score = (await db.execute(
        select(TrainingRun.old_score).where(TrainingRun.from_version == fb, TrainingRun.status == "succeeded",
                                            TrainingRun.corrections_added > 0)
        .order_by(TrainingRun.created_at.desc()).limit(1)
    )).scalars().first()
    return {"version": fb, "since": None, "score": score}


async def next_version(db: AsyncSession) -> str:
    nums = [int(v[1:]) for v in (await db.execute(select(ModelVersion.version))).scalars() if v[1:].isdigit()]
    nums += [int(v[1:]) for v in (await db.execute(select(TrainingRun.to_version))).scalars() if v[1:].isdigit()]
    fb = fallback_version()
    if fb:
        nums.append(int(fb[1:]))
    return f"v{max(nums, default=1) + 1}"


# ── corrections ─────────────────────────────────────────────────────────────

async def count_approved_unused(db: AsyncSession) -> int:
    return (await db.execute(
        select(func.count()).select_from(TopicCorrection).where(
            TopicCorrection.status == CorrectionStatus.APPROVED.value,
            TopicCorrection.used_in_version.is_(None),
            TopicCorrection.user_topic.is_not(None),      # a suggested risk alone does not train the topic model
        )
    )).scalar_one()


# ── runs ────────────────────────────────────────────────────────────────────

async def latest_run(db: AsyncSession) -> TrainingRun | None:
    return (await db.execute(select(TrainingRun).order_by(TrainingRun.created_at.desc()).limit(1))).scalars().first()


async def active_run(db: AsyncSession) -> TrainingRun | None:
    """The queued or running run, if any. One that has been stuck too long is closed as failed."""
    runs = (await db.execute(select(TrainingRun).where(TrainingRun.status.in_(["queued", "running"])))).scalars().all()
    alive = None
    for run in runs:
        age_from = _aware(run.started_at) if run.status == "running" else _aware(run.created_at)
        limit = STALE_RUNNING if run.status == "running" else STALE_QUEUED
        if _now() - age_from > limit:
            run.status, run.finished_at = "failed", _now()
            run.error = "The retrain did not finish. Start it again."
        else:
            alive = run
    await db.commit()
    return alive


async def start_run(db: AsyncSession, admin_id: str | None = None) -> TrainingRun:
    """Queue a run and start the job. Raises RuntimeError (already active), SetupError or JobStartError."""
    if not os.getenv("RETRAIN_JOB_NAME", "").strip():
        raise SetupError("Retraining is not set up on this server: RETRAIN_JOB_NAME is not set.")
    if await active_run(db):
        raise RuntimeError("A retrain is already queued or running.")
    info = await current_info(db)
    from_version = info["version"] if info else "baseline"
    old_known = (info or {}).get("score") or 0.0
    unused = await count_approved_unused(db)

    if unused == 0:                       # nothing new to learn from: record it, do not start a job
        run = TrainingRun(from_version=from_version, to_version=from_version, status="succeeded", step="comparing",
                          corrections_added=0, old_score=old_known, new_score=old_known, finished_at=_now(),
                          requested_by=admin_id)
        db.add(run)
        await db.commit()
        return run

    run = TrainingRun(from_version=from_version, to_version=await next_version(db), status="queued",
                      step="adding", corrections_added=unused, old_score=old_known, requested_by=admin_id)
    db.add(run)
    await db.commit()
    try:
        await run_in_threadpool(trigger_job)
    except Exception as exc:
        log.warning("Retraining job not started (%s)", type(exc).__name__)
        run.status, run.finished_at = "failed", _now()
        run.error = "The retraining job could not be started."
        await db.commit()
        if isinstance(exc, SetupError):
            raise
        raise JobStartError("The retraining job could not be started.") from exc
    return run


# ── versions and making one current ─────────────────────────────────────────

def version_result(run_status: str | None, is_current: bool, made_current_at, new_score, old_score) -> str:
    if run_status in ("queued", "running"):
        return "running"
    if run_status == "failed":
        return "failed"
    if is_current:
        return "live"
    if made_current_at is not None:
        return "replaced"
    return "draft" if (new_score or 0) >= (old_score or 0) else "kept"


async def list_versions(db: AsyncSession) -> list[dict]:
    cm = await db.get(CurrentModel, 1)
    current = cm.version if cm else None
    out: list[dict] = []
    fb = fallback_version()
    runs = {r.to_version: r for r in (await db.execute(select(TrainingRun))).scalars() if r.corrections_added > 0}
    if fb and fb not in runs:
        score = next((r.old_score for r in sorted(runs.values(), key=lambda r: r.created_at, reverse=True)
                      if r.from_version == fb and r.status == "succeeded"), None)
        out.append({"version": fb, "created_at": None, "corrections_added": 0, "macro_f1": score,
                    "result": "live" if current is None else "replaced"})
    for mv in (await db.execute(select(ModelVersion))).scalars():
        run = runs.get(mv.version)
        out.append({"version": mv.version, "created_at": _aware(mv.created_at), "corrections_added": mv.corrections_added,
                    "macro_f1": (mv.metrics or {}).get("macro_f1"),
                    "result": version_result("succeeded", mv.version == current, mv.made_current_at,
                                             (mv.metrics or {}).get("macro_f1"), (mv.metrics or {}).get("old_macro_f1"))})
    have = {v["version"] for v in out}
    for r in runs.values():                       # queued, running and failed runs have no model row yet
        if r.to_version not in have and r.status != "succeeded":
            out.append({"version": r.to_version, "created_at": _aware(r.created_at), "corrections_added": r.corrections_added,
                        "macro_f1": None, "result": version_result(r.status, False, None, None, None)})
    return out


async def is_deployed(db: AsyncSession, run: TrainingRun) -> bool:
    mv = await db.get(ModelVersion, run.to_version)
    return bool(mv and mv.made_current_at is not None)


async def deploy_run(db: AsyncSession, run: TrainingRun, admin_id: str | None = None) -> TrainingRun:
    """Make a succeeded run's model current. Raises ValueError with a message safe to show."""
    mv = await db.get(ModelVersion, run.to_version)
    if run.status != "succeeded" or mv is None:
        raise ValueError("This retrain has no new model to make current.")
    if await is_deployed(db, run):
        return run
    score = (mv.metrics or {}).get("macro_f1")
    old = (mv.metrics or {}).get("old_macro_f1")
    if score is None or score < min_score():
        raise ValueError(f"{run.to_version} scored below the minimum of {min_score():.2f}, so it cannot be made current.")
    if old is not None and score < old - TOLERANCE:
        raise ValueError(f"{run.to_version} scored {score:.2f}, more than {TOLERANCE:.2f} below {run.from_version} ({old:.2f}), "
                         "so it cannot be made current.")
    cm = await db.get(CurrentModel, 1)
    if cm is None:
        db.add(CurrentModel(id=1, version=mv.version, set_at=_now(), set_by=admin_id))
    else:
        cm.version, cm.set_at, cm.set_by = mv.version, _now(), admin_id
    mv.made_current_at = _now()
    await db.commit()
    from language_stream import classifier
    classifier.check_now()                # this server looks at the pointer straight away; others within minutes
    return run
