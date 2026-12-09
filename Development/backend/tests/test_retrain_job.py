"""The retraining job, run directly against a SQLite file. Tiny labelled data; no real lease text."""
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.jobs import retrain_job
from app.models.retrain import ModelVersion, TrainingRun
from app.models.topic_correction import TopicCorrection

DEPOSIT = ["The tenant shall pay a deposit of one month's rent.", "A security deposit is payable before the keys are handed over.",
           "The deposit will be held by the landlord.", "The landlord returns the deposit at the end."]
OTHER = ["Keep the garden tidy.", "No pets are allowed in the property.", "The tenant must not smoke indoors.", "Bins go out on Tuesdays."]


@pytest.fixture
def env(tmp_path):
    rows = []
    for lease in ("L1", "L2", "L3"):
        rows += [{"lease_id": lease, "idx": i, "text": f"{t} ({lease})", "category": "deposit"} for i, t in enumerate(DEPOSIT)]
        rows += [{"lease_id": lease, "idx": 10 + i, "text": f"{t} ({lease})", "category": "other"} for i, t in enumerate(OTHER)]
    labelled = tmp_path / "labelled.jsonl"
    labelled.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    engine = create_engine(f"sqlite:///{tmp_path / 'job.db'}")
    Base.metadata.create_all(engine)

    class E: pass
    e = E()
    e.engine, e.labelled, e.root = engine, str(labelled), tmp_path / "models"
    e.root.mkdir()
    return e


def queue(e, version="v3", minutes_ago=0, status="queued"):
    with Session(e.engine) as db:
        run = TrainingRun(from_version="v2", to_version=version, status=status, corrections_added=1,
                          created_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago))
        db.add(run)
        db.commit()
        return run.id


def add_correction(e, text, topic, status="approved"):
    with Session(e.engine) as db:
        db.add(TopicCorrection(user_id="u", clause_text=text, model_topic="other", user_topic=topic, status=status))
        db.commit()


def run_row(e, run_id):
    with Session(e.engine) as db:
        return db.get(TrainingRun, run_id)


def test_no_queued_run_means_nothing_to_do(env):
    assert retrain_job.run_next(env.engine, env.labelled, str(env.root)) is None


def test_the_job_trains_saves_once_and_records_everything(env):
    add_correction(env, "Money kept as security for the home.", "deposit")
    add_correction(env, "Not approved yet.", "deposit", status="pending")
    run_id = queue(env)
    assert retrain_job.run_next(env.engine, env.labelled, str(env.root)) == run_id

    run = run_row(env, run_id)
    assert run.status == "succeeded" and run.error is None and run.finished_at is not None
    assert run.new_score is not None and run.old_score is not None
    assert run.leases_tested == run.leases_total == 3 and run.corrections_added == 1
    model_file = env.root / "v3" / "clause_classifier_v3.joblib"
    assert model_file.is_file()
    with Session(env.engine) as db:
        mv = db.get(ModelVersion, "v3")
        assert mv.path == "v3/clause_classifier_v3.joblib"
        assert mv.sha256 == hashlib.sha256(model_file.read_bytes()).hexdigest()
        assert mv.metrics["macro_f1"] == run.new_score and mv.metrics["old_macro_f1"] == run.old_score
        assert mv.made_current_at is None                                                      # the job never makes a model current
        used = dict(db.execute(select(TopicCorrection.status, TopicCorrection.used_in_version)).all())
        assert used == {"approved": "v3", "pending": None}


def test_only_one_job_can_claim_a_run_and_the_oldest_goes_first(env):
    newer = queue(env, "v4", minutes_ago=1)
    older = queue(env, "v3", minutes_ago=10)
    assert retrain_job.claim_next(env.engine) == older
    assert retrain_job.claim_next(env.engine) == newer
    assert retrain_job.claim_next(env.engine) is None
    assert run_row(env, older).status == "running" and run_row(env, older).started_at is not None


def test_an_existing_model_folder_is_never_overwritten(env):
    (env.root / "v3").mkdir()
    (env.root / "v3" / "clause_classifier_v3.joblib").write_bytes(b"precious")
    add_correction(env, "x", "deposit")
    run_id = queue(env)
    retrain_job.run_next(env.engine, env.labelled, str(env.root))
    assert (env.root / "v3" / "clause_classifier_v3.joblib").read_bytes() == b"precious"
    run = run_row(env, run_id)
    assert run.status == "failed" and "FileExistsError" in run.error
    with Session(env.engine) as db:
        assert db.get(ModelVersion, "v3") is None


def test_a_failed_run_records_the_error_type_but_not_clause_text(env, monkeypatch):
    add_correction(env, "Secret clause text.", "deposit")
    def boom(*a, **k):
        raise ValueError("Secret clause text.")
    monkeypatch.setattr(retrain_job.train_run, "prepare", boom)
    run_id = queue(env)
    retrain_job.run_next(env.engine, env.labelled, str(env.root))
    run = run_row(env, run_id)
    assert run.status == "failed" and "ValueError" in run.error and "Secret" not in run.error


def test_with_a_gs_root_the_model_is_uploaded_with_if_generation_match_zero(env, monkeypatch):
    uploads = {}
    class FakeBlob:
        def __init__(self, name): self.name = name
        def upload_from_string(self, data, if_generation_match=None):
            assert if_generation_match == 0
            if self.name in uploads:
                raise RuntimeError("PreconditionFailed")
            uploads[self.name] = data
    class FakeBucket:
        def blob(self, name): return FakeBlob(name)
    asked = []
    monkeypatch.setattr(retrain_job.train_run, "_gcs_bucket", lambda name: asked.append(name) or FakeBucket())
    add_correction(env, "x", "deposit")
    run_id = queue(env)
    retrain_job.run_next(env.engine, env.labelled, "gs://my-models/models")
    assert asked == ["my-models"] and list(uploads) == ["models/v3/clause_classifier_v3.joblib"]
    with Session(env.engine) as db:
        mv = db.get(ModelVersion, "v3")
        assert mv.path == "v3/clause_classifier_v3.joblib" and mv.sha256 == hashlib.sha256(uploads["models/v3/clause_classifier_v3.joblib"]).hexdigest()
    assert run_row(env, run_id).status == "succeeded"
    # The same version again is refused, never overwritten.
    run2 = queue(env)
    with Session(env.engine) as db:
        db.execute(__import__("sqlalchemy").update(TrainingRun).where(TrainingRun.id == run2).values(to_version="v3"))
        db.commit()
    retrain_job.run_next(env.engine, env.labelled, "gs://my-models/models")
    assert run_row(env, run2).status == "failed" and len(uploads) == 1


def test_the_job_ignores_corrections_that_only_suggest_a_risk(env):
    with Session(env.engine) as db:
        db.add(TopicCorrection(user_id="u", clause_text="Risk only.", model_topic="other", user_topic=None,
                               suggested_risk="high", status="approved"))
        db.commit()
    add_correction(env, "Money held as security.", "deposit")
    run_id = queue(env)
    retrain_job.run_next(env.engine, env.labelled, str(env.root))
    assert run_row(env, run_id).status == "succeeded" and run_row(env, run_id).corrections_added == 1
    with Session(env.engine) as db:
        rows = {c.clause_text: c.used_in_version for c in db.execute(select(TopicCorrection)).scalars()}
    assert rows["Money held as security."] == "v3" and rows["Risk only."] is None
