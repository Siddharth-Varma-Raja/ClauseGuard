import joblib
import pytest

from language_stream import classifier
from language_stream.train_tfidf import make_hybrid_model

DEPOSIT = "The tenant shall pay a deposit of one month's rent."


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.delenv("CLAUSE_MODEL_PATH", raising=False)
    classifier.set_pointer_source(None)
    yield
    classifier.set_pointer_source(None)


def _tiny_model(path, label):
    """A tiny model that answers `label` for deposit-like text; stands in for the real trained model."""
    texts = [DEPOSIT, "The tenant shall pay a deposit.", "A deposit of one month's rent is held."] * 3
    texts += ["Keep the garden tidy.", "No pets are allowed.", "The garden must be kept clean."] * 3
    model = make_hybrid_model()
    model.fit(texts, [label] * 9 + ["other"] * 9)
    joblib.dump(model, path)


def test_without_a_model_the_keyword_baseline_is_used():
    assert classifier.classify(DEPOSIT) == ("deposit", "keyword-baseline-v0")
    assert classifier.classifier_name() == "keyword-baseline-v0"


def test_a_configured_model_is_used(tmp_path, monkeypatch):
    path = tmp_path / "clause_classifier_v9.joblib"
    _tiny_model(path, "repairs")
    monkeypatch.setenv("CLAUSE_MODEL_PATH", str(path))
    assert classifier.classify(DEPOSIT) == ("repairs", "hybrid-clause_classifier_v9")
    assert classifier.classifier_name() == "hybrid-clause_classifier_v9"


def test_missing_model_file_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUSE_MODEL_PATH", str(tmp_path / "nothing.joblib"))
    assert classifier.classify(DEPOSIT) == ("deposit", "keyword-baseline-v0")


def test_broken_model_file_falls_back(tmp_path, monkeypatch):
    path = tmp_path / "broken.joblib"
    path.write_bytes(b"this is not a model")
    monkeypatch.setenv("CLAUSE_MODEL_PATH", str(path))
    assert classifier.classify(DEPOSIT) == ("deposit", "keyword-baseline-v0")


def test_model_with_unknown_topic_falls_back(tmp_path, monkeypatch):
    path = tmp_path / "odd.joblib"
    _tiny_model(path, "not_a_topic")
    monkeypatch.setenv("CLAUSE_MODEL_PATH", str(path))
    assert classifier.classify(DEPOSIT) == ("deposit", "keyword-baseline-v0")


# ── the "current model" pointer ──────────────────────────────────────────────

def _pointer(path, version="v3"):
    import hashlib
    return {"version": version, "path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def test_the_pointer_model_is_used_and_checked_against_its_sha256(tmp_path):
    path = tmp_path / "clause_classifier_v3.joblib"
    _tiny_model(path, "repairs")
    classifier.set_pointer_source(lambda: _pointer(path))
    assert classifier.classify(DEPOSIT) == ("repairs", "hybrid-clause_classifier_v3")


def test_a_pointer_model_that_fails_its_checksum_is_not_loaded(tmp_path, monkeypatch):
    path = tmp_path / "clause_classifier_v3.joblib"
    fallback = tmp_path / "clause_classifier_v2.joblib"
    _tiny_model(path, "repairs")
    _tiny_model(fallback, "fees")
    bad = _pointer(path)
    bad["sha256"] = "0" * 64
    classifier.set_pointer_source(lambda: bad)
    assert classifier.classify(DEPOSIT) == ("deposit", "keyword-baseline-v0")                 # no fallback: keyword baseline
    classifier.reset()
    monkeypatch.setenv("CLAUSE_MODEL_PATH", str(fallback))
    assert classifier.classify(DEPOSIT) == ("fees", "hybrid-clause_classifier_v2")            # fallback model


def test_a_new_pointer_is_picked_up_and_removing_it_returns_to_the_fallback(tmp_path, monkeypatch):
    v3, v4, fb = (tmp_path / f"clause_classifier_{n}.joblib" for n in ("v3", "v4", "v2"))
    _tiny_model(v3, "repairs")
    _tiny_model(v4, "access")
    _tiny_model(fb, "fees")
    monkeypatch.setenv("CLAUSE_MODEL_PATH", str(fb))
    monkeypatch.setattr(classifier, "CHECK_EVERY", 0)
    current = {"p": _pointer(v3, "v3")}
    classifier.set_pointer_source(lambda: current["p"])
    assert classifier.classify(DEPOSIT)[1] == "hybrid-clause_classifier_v3"
    current["p"] = _pointer(v4, "v4")
    assert classifier.classify(DEPOSIT)[1] == "hybrid-clause_classifier_v3"                    # the check runs in the background
    classifier.wait_for_check()
    assert classifier.classify(DEPOSIT)[1] == "hybrid-clause_classifier_v4"
    current["p"] = None                                                                        # rollback to nothing
    classifier.classify(DEPOSIT)
    classifier.wait_for_check()
    assert classifier.classify(DEPOSIT)[1] == "hybrid-clause_classifier_v2"


def test_if_the_pointer_cannot_be_read_the_loaded_model_stays(tmp_path, monkeypatch):
    path = tmp_path / "clause_classifier_v3.joblib"
    _tiny_model(path, "repairs")
    monkeypatch.setattr(classifier, "CHECK_EVERY", 0)
    state = {"down": False}
    def source():
        if state["down"]:
            raise ConnectionError("database down")
        return _pointer(path)
    classifier.set_pointer_source(source)
    assert classifier.classify(DEPOSIT)[1] == "hybrid-clause_classifier_v3"
    state["down"] = True
    classifier.classify(DEPOSIT)
    classifier.wait_for_check()
    assert classifier.classify(DEPOSIT) == ("repairs", "hybrid-clause_classifier_v3")


def test_a_slow_pointer_check_never_holds_up_a_request(tmp_path, monkeypatch):
    import threading
    path = tmp_path / "clause_classifier_v3.joblib"
    _tiny_model(path, "repairs")
    monkeypatch.setattr(classifier, "CHECK_EVERY", 0)
    gate = threading.Event()
    calls = {"n": 0}
    def source():
        calls["n"] += 1
        if calls["n"] > 1:
            gate.wait(5)                              # the later checks are slow
        return _pointer(path)
    classifier.set_pointer_source(source)
    assert classifier.classify(DEPOSIT)[1] == "hybrid-clause_classifier_v3"                    # first load
    started = __import__("time").monotonic()
    assert classifier.classify(DEPOSIT)[1] == "hybrid-clause_classifier_v3"                    # starts a slow check
    assert classifier.classify(DEPOSIT)[1] == "hybrid-clause_classifier_v3"
    assert __import__("time").monotonic() - started < 1                                        # requests did not wait for it
    gate.set()
    classifier.wait_for_check()
