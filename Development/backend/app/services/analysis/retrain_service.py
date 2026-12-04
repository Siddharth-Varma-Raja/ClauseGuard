"""Retrain the clause classifier from approved tenant corrections, and make a new version current.

Folder layout (CLAUSE_MODEL_PATH must be a folder for any of this to work):
    clause_classifier_v2.joblib, clause_classifier_v3.joblib, ...   saved versions
    current.json                                                    which one tenants get (see language_stream.classifier)

Needs LABELLED_CLAUSES_PATH: the private labelled clauses file used for training. It is never in the repo.
A finished run is only a draft: nothing changes for tenants until an admin makes it current (deploy_run).
Progress for a running run is kept in memory, so with several server instances the progress bar is only
exact on the instance running the job. The saved result is in the database either way.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.models.retrain import ModelVersion, RetrainRun
from app.models.topic_correction import CorrectionStatus, TopicCorrection

log = logging.getLogger(__name__)

FILE_RE = re.compile(r"^clause_classifier_v(\d+)\.joblib$")
STALE_AFTER = timedelta(minutes=45)       # a "running" run older than this is treated as dead
_progress: dict[str, dict] = {}           # run id -> {"tested": n, "total": m}
_tasks: set = set()                       # keeps background tasks alive until they finish


class SetupError(Exception):
    """Retraining is not set up on this server. The message is safe to show to an admin."""


def _now():
    return datetime.now(timezone.utc)


def model_dir() -> Path:
    path = os.getenv("CLAUSE_MODEL_PATH", "").strip()
    if not path or not os.path.isdir(path):
        raise SetupError("Retraining is not set up on this server: CLAUSE_MODEL_PATH must be a folder of model files.")
    return Path(path)


def labelled_path() -> str:
    path = os.getenv("LABELLED_CLAUSES_PATH", "").strip()
    if not path or not os.path.isfile(path):
        raise SetupError("Retraining is not set up on this server: LABELLED_CLAUSES_PATH does not point to the labelled clauses file.")
    return path


def read_pointer(folder: Path) -> dict | None:
    try:
        data = json.loads((folder / "current.json").read_text(encoding="utf-8"))
        return data if os.path.basename(data["file"]) == data["file"] else None
    except Exception:
        return None


def write_pointer(folder: Path, file_name: str, version: str) -> None:
    """Write current.json in one step, so a reader never sees half a file."""
    text = json.dumps({"file": file_name, "version": version, "since": _now().isoformat()})
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".current-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, folder / "current.json")


# ── versions ────────────────────────────────────────────────────────────────

async def ensure_versions(db: AsyncSession) -> None:
    """Add a row for every model file in the folder that has none yet (for example v2, trained by hand)."""
    try:
        folder = model_dir()
    except SetupError:
        return
    known = set((await db.execute(select(ModelVersion.file_name))).scalars())
    pointer = read_pointer(folder)
    changed = False
    for f in sorted(folder.iterdir(), key=lambda p: p.name):
        m = FILE_RE.match(f.name)
        if not m or f.name in known:
            continue
        live = bool(pointer and pointer["file"] == f.name)
        db.add(ModelVersion(
            version=f"v{m.group(1)}", file_name=f.name,
            created_at=datetime.fromtimestamp(f.stat().st_mtime, timezone.utc),
            result="live" if live else "replaced",
            live_since=datetime.fromisoformat(pointer["since"]) if live and pointer.get("since") else None,
        ))
        changed = True
    if changed:
        await db.commit()


async def live_version(db: AsyncSession) -> ModelVersion | None:
    await ensure_versions(db)
    return (await db.execute(select(ModelVersion).where(ModelVersion.result == "live"))).scalars().first()


async def next_version(db: AsyncSession) -> str:
    nums = [int(v[1:]) for v in (await db.execute(select(ModelVersion.version))).scalars() if v[1:].isdigit()]
    nums += [int(r[1:]) for r in (await db.execute(select(RetrainRun.to_version))).scalars() if r[1:].isdigit()]
    return f"v{max(nums, default=1) + 1}"


# ── corrections ─────────────────────────────────────────────────────────────

async def approved_corrections(db: AsyncSession) -> list[TopicCorrection]:
    return list((await db.execute(
        select(TopicCorrection).where(TopicCorrection.status == CorrectionStatus.APPROVED.value)
        .order_by(TopicCorrection.created_at)
    )).scalars())


async def count_approved_unused(db: AsyncSession) -> int:
    return (await db.execute(
        select(func.count()).select_from(TopicCorrection).where(
            TopicCorrection.status == CorrectionStatus.APPROVED.value,
            TopicCorrection.used_in_version.is_(None),
        )
    )).scalar_one()


# ── runs ────────────────────────────────────────────────────────────────────

async def latest_run(db: AsyncSession) -> RetrainRun | None:
    return (await db.execute(select(RetrainRun).order_by(RetrainRun.started_at.desc()).limit(1))).scalars().first()


async def running_run(db: AsyncSession) -> RetrainRun | None:
    run = (await db.execute(select(RetrainRun).where(RetrainRun.status == "running"))).scalars().first()
    if run and _now() - _aware(run.started_at) > STALE_AFTER:
        run.status, run.error, run.finished_at = "failed", "The retrain stopped before it finished.", _now()
        await _mark_version(db, run.to_version, result="failed")
        await db.commit()
        return None
    return run


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def _mark_version(db: AsyncSession, version: str, **fields) -> None:
    row = await db.get(ModelVersion, version)
    if row:
        for k, v in fields.items():
            setattr(row, k, v)


def run_with_progress(run: RetrainRun) -> RetrainRun:
    """Add the in-memory progress of a running run (not saved, so not part of the row)."""
    p = _progress.get(run.id)
    if p and run.status == "running":
        run.leases_tested, run.leases_total = p["tested"], p["total"]
    return run


async def start_run(db: AsyncSession) -> RetrainRun:
    """Create the run row and start the work in the background. Raises SetupError or RuntimeError."""
    folder = model_dir()
    lab = labelled_path()
    if await running_run(db):
        raise RuntimeError("A retrain is already running.")
    live = await live_version(db)
    from_version = live.version if live else "baseline"
    old_known = live.macro_f1 if live and live.macro_f1 is not None else 0.0
    unused = await count_approved_unused(db)
    to_version = await next_version(db)

    if unused == 0:
        run = RetrainRun(from_version=from_version, to_version=from_version, status="finished", step="comparing",
                         corrections_added=0, old_score=old_known, new_score=old_known, deployed=False,
                         finished_at=_now())
        db.add(run)
        await db.commit()
        return run

    run = RetrainRun(from_version=from_version, to_version=to_version, status="running", step="adding",
                     corrections_added=unused, old_score=old_known)
    db.add(run)
    db.add(ModelVersion(version=to_version, file_name=f"clause_classifier_{to_version}.joblib",
                        corrections_added=unused, result="running"))
    await db.commit()
    task = asyncio.create_task(_execute(run.id, folder, lab))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return run


# The four phases run in a worker thread (they use the CPU for a while); each is a plain function.

def _phase_prepare(lab: str, approved: list[dict]) -> dict:
    from language_stream.labels import read_jsonl
    from language_stream.train_tfidf import MIN_EXAMPLES
    rows = read_jsonl(lab)
    counts = Counter(r["category"] for r in rows)
    keep = {c for c, n in counts.items() if n >= MIN_EXAMPLES}
    rows = [r for r in rows if r["category"] in keep]
    extra = [r for r in approved if r["category"] in keep]
    return {"rows": rows, "extra": extra, "labels": sorted(keep),
            "leases": len({r["lease_id"] for r in rows})}


def _phase_train(ctx: dict, folder: Path, file_name: str) -> None:
    import joblib
    from language_stream.train_tfidf import make_hybrid_model
    data = ctx["rows"] + ctx["extra"]
    model = make_hybrid_model()
    model.fit([r["text"] for r in data], [r["category"] for r in data])
    tmp = folder / f".{file_name}.tmp"
    joblib.dump(model, tmp)
    os.replace(tmp, folder / file_name)


def _phase_score(ctx: dict, with_corrections: bool, progress=None) -> float:
    from language_stream.retrain import score
    return score(ctx["rows"], ctx["extra"] if with_corrections else [], ctx["labels"], progress)


async def _execute(run_id: str, folder: Path, lab: str) -> None:
    from app.database import AsyncSessionLocal      # imported here so tests can swap the session

    async def update(**fields):
        async with AsyncSessionLocal() as db:
            run = await db.get(RetrainRun, run_id)
            for k, v in fields.items():
                setattr(run, k, v)
            await db.commit()

    try:
        async with AsyncSessionLocal() as db:
            run = await db.get(RetrainRun, run_id)
            to_version, file_name = run.to_version, f"clause_classifier_{run.to_version}.joblib"
            approved = [{"lease_id": "FB", "idx": i, "text": c.clause_text, "category": c.user_topic}
                        for i, c in enumerate(await approved_corrections(db))]

        ctx = await run_in_threadpool(_phase_prepare, lab, approved)
        _progress[run_id] = {"tested": 0, "total": ctx["leases"]}
        await update(step="adding", corrections_added=len(ctx["extra"]), leases_total=ctx["leases"])

        await update(step="training")
        await run_in_threadpool(_phase_train, ctx, folder, file_name)

        await update(step="testing")
        def progress(done, total):
            _progress[run_id] = {"tested": done, "total": total}
        new_score = await run_in_threadpool(_phase_score, ctx, True, progress)
        await update(new_score=new_score)

        await update(step="comparing")
        old_score = await run_in_threadpool(_phase_score, ctx, False)

        async with AsyncSessionLocal() as db:
            run = await db.get(RetrainRun, run_id)
            run.old_score, run.new_score, run.model_file = old_score, new_score, file_name
            run.status, run.step, run.finished_at = "finished", "comparing", _now()
            run.leases_tested = run.leases_total = ctx["leases"]
            await _mark_version(db, to_version, macro_f1=new_score, corrections_added=len(ctx["extra"]),
                                result="draft" if new_score >= old_score else "kept")
            await _mark_live_score(db, run.from_version, old_score)
            for c in await approved_corrections(db):
                if c.used_in_version is None:
                    c.used_in_version = to_version
            await db.commit()
    except Exception as exc:
        log.exception("Retrain %s failed (%s)", run_id, type(exc).__name__)
        # The error text is shown to admins: the type only, never clause text.
        await update(status="failed", finished_at=_now(), error=f"The retrain failed ({type(exc).__name__}). Check the server log.")
        async with AsyncSessionLocal() as db:
            run = await db.get(RetrainRun, run_id)
            await _mark_version(db, run.to_version, result="failed")
            await db.commit()
    finally:
        _progress.pop(run_id, None)


async def _mark_live_score(db: AsyncSession, version: str, score: float) -> None:
    """The current model's score is worked out on the same data as every run; keep it if we had none."""
    row = await db.get(ModelVersion, version)
    if row and row.macro_f1 is None:
        row.macro_f1 = score


async def deploy_run(db: AsyncSession, run: RetrainRun) -> RetrainRun:
    """Make a finished run's model the current one. Raises ValueError (not finished) or SetupError."""
    if run.deployed:
        return run
    if run.status != "finished" or not run.model_file:
        raise ValueError("This retrain has no new model to make current.")
    folder = model_dir()
    if not (folder / run.model_file).is_file():
        raise ValueError("The model file for this retrain is missing.")
    write_pointer(folder, run.model_file, run.to_version)
    for v in (await db.execute(select(ModelVersion).where(ModelVersion.result == "live"))).scalars():
        v.result = "replaced"
    await _mark_version(db, run.to_version, result="live", live_since=_now())
    run.deployed = True
    await db.commit()
    from language_stream import classifier
    classifier.reset()                    # this instance switches now; others pick it up within 30 seconds
    return run
