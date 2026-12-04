"""model_pointer.read_current: which model file the app should load, read from the current_model table."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models.retrain import CurrentModel, ModelVersion
from app.services.analysis.model_pointer import read_current


@pytest.fixture
def engine(tmp_path):
    e = create_engine(f"sqlite:///{tmp_path / 'p.db'}")
    Base.metadata.create_all(e)
    return e


def _set_current(engine, path, version="v3"):
    with Session(engine) as db:
        db.add(ModelVersion(version=version, path=path, sha256="ab" * 32, metrics={}, created_at=datetime.now(timezone.utc)))
        db.add(CurrentModel(id=1, version=version))
        db.commit()


def test_no_row_or_no_root_means_no_pointer(engine, tmp_path):
    assert read_current(engine, str(tmp_path)) is None
    _set_current(engine, "v3/model.joblib")
    assert read_current(engine, "") is None


def test_pointer_has_the_absolute_path_and_checksum(engine, tmp_path):
    _set_current(engine, "v3/clause_classifier_v3.joblib")
    p = read_current(engine, str(tmp_path))
    assert p["version"] == "v3" and p["sha256"] == "ab" * 32
    assert p["path"] == str((tmp_path / "v3" / "clause_classifier_v3.joblib").resolve())


@pytest.mark.parametrize("bad", ["../outside.joblib", "v3/../../outside.joblib", "/etc/passwd"])
def test_a_path_outside_the_model_root_is_refused(engine, tmp_path, bad):
    _set_current(engine, bad)
    assert read_current(engine, str(tmp_path / "models")) is None
