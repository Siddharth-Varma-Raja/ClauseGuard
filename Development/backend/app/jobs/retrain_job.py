"""The retraining job (run as a Cloud Run Job):   python -m app.jobs.retrain_job

Picks the oldest "queued" row in training_runs, trains the next version from the private labelled clauses plus
the approved tenant corrections, tests it the same way as the current model, saves it once into
MODEL_ROOT/<version>/ (create-only, never overwrites), and records the result. It never makes a model current:
an admin does that from the API.

Environment: DATABASE_URL_SYNC, LABELLED_CLAUSES_PATH, MODEL_ROOT (a folder, or gs://bucket/prefix to upload with Cloud Storage's
if_generation_match=0 instead of writing through a mount). Logs counts and error types only, never clause text.
"""
import logging
import os
import sys
from datetime import datetime, timezone

from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

from app.models.retrain import ModelVersion, TrainingRun
from app.models.topic_correction import CorrectionStatus, TopicCorrection
from language_stream import train_run

log = logging.getLogger("retrain_job")


def _now():
    return datetime.now(timezone.utc)


def claim_next(engine) -> str | None:
    """Take the oldest queued run (one winner even if two jobs start together). Returns its id, or None."""
    with Session(engine) as db:
        for run_id in db.execute(select(TrainingRun.id).where(TrainingRun.status == "queued")
                                 .order_by(TrainingRun.created_at)).scalars().all():
            taken = db.execute(update(TrainingRun).where(TrainingRun.id == run_id, TrainingRun.status == "queued")
                               .values(status="running", started_at=_now(), step="adding"))
            db.commit()
            if taken.rowcount == 1:
                return run_id
    return None


def _set(engine, run_id: str, **fields) -> None:
    with Session(engine) as db:
        db.execute(update(TrainingRun).where(TrainingRun.id == run_id).values(**fields))
        db.commit()


def execute(engine, run_id: str, labelled_path: str, model_root: str) -> None:
    try:
        with Session(engine) as db:
            run = db.get(TrainingRun, run_id)
            to_version = run.to_version
            approved = [{"lease_id": "FB", "idx": i, "text": c.clause_text, "category": c.user_topic}
                        for i, c in enumerate(db.execute(select(TopicCorrection).where(
                            TopicCorrection.status == CorrectionStatus.APPROVED.value,
                            TopicCorrection.user_topic.is_not(None))      # a suggested risk alone does not train the topic model
                            .order_by(TopicCorrection.created_at)).scalars())]
        ctx = train_run.prepare(labelled_path, approved)
        _set(engine, run_id, corrections_added=len(ctx["extra"]), leases_total=ctx["leases"], leases_tested=0)

        _set(engine, run_id, step="training")
        file_name = f"clause_classifier_{to_version}.joblib"
        sha = train_run.save_model(ctx, model_root, to_version, file_name)

        _set(engine, run_id, step="testing")
        new_score = train_run.score(ctx, True, lambda done, total: _set(engine, run_id, leases_tested=done))
        _set(engine, run_id, new_score=new_score)

        _set(engine, run_id, step="comparing")
        old_score = train_run.score(ctx, False)

        with Session(engine) as db:
            db.add(ModelVersion(
                version=to_version, path=f"{to_version}/{file_name}", sha256=sha,
                metrics={"macro_f1": new_score, "old_macro_f1": old_score, "leases": ctx["leases"],
                         "clauses": len(ctx["rows"]), "corrections": len(ctx["extra"])},
                corrections_added=len(ctx["extra"]), created_at=_now(),
            ))
            db.execute(update(TopicCorrection).where(
                TopicCorrection.status == CorrectionStatus.APPROVED.value, TopicCorrection.used_in_version.is_(None),
                TopicCorrection.user_topic.is_not(None),
            ).values(used_in_version=to_version))
            db.execute(update(TrainingRun).where(TrainingRun.id == run_id).values(
                status="succeeded", step="comparing", old_score=old_score, new_score=new_score,
                leases_tested=ctx["leases"], finished_at=_now()))
            db.commit()
        log.info("Retrain %s finished: %s, %d corrections", run_id, to_version, len(ctx["extra"]))
    except Exception as exc:
        log.exception("Retrain %s failed (%s)", run_id, type(exc).__name__)
        _set(engine, run_id, status="failed", finished_at=_now(),
             error=f"The retrain failed ({type(exc).__name__}). Check the job log.")


def run_next(engine, labelled_path: str, model_root: str) -> str | None:
    run_id = claim_next(engine)
    if run_id:
        execute(engine, run_id, labelled_path, model_root)
    return run_id


def main() -> int:
    logging.basicConfig(level=logging.INFO)
    from app.config import settings
    labelled, root = os.getenv("LABELLED_CLAUSES_PATH", "").strip(), os.getenv("MODEL_ROOT", "").strip()
    if not labelled or not os.path.isfile(labelled) or not root:
        log.error("LABELLED_CLAUSES_PATH (a file) and MODEL_ROOT (a folder or gs://bucket/prefix) must be set")
        return 2
    engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
    run_id = run_next(engine, labelled, root)
    log.info("No queued retrain" if run_id is None else f"Handled retrain {run_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
