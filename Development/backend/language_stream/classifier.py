"""Pick the clause classifier: the trained model if one is configured, otherwise the keyword baseline.

Set CLAUSE_MODEL_PATH to a .joblib file saved by language_stream.retrain, or to a folder of model files
that contains current.json ({"file": "clause_classifier_v3.joblib", "version": "v3", "since": "..."}).
With a folder, an admin can make a new version current without a redeploy: the pointer is checked every
30 seconds and the new model is loaded when it changes. If the variable is not set, or the file is
missing or cannot be loaded, the keyword baseline is used so the site keeps working.
Only point it at a file we made ourselves: joblib files are Python pickles and must be trusted.
Log messages never include clause text.
"""
import json
import logging
import os
import time

from language_stream.baseline import predict as keyword_predict

log = logging.getLogger(__name__)

KEYWORD_NAME = "keyword-baseline-v0"
TOPICS = {"deposit", "notice_period", "rent_review", "termination", "repairs", "access", "fees", "waiver", "other"}

POINTER = "current.json"
CHECK_EVERY = 30  # seconds between looks at the pointer file

_state = {"loaded": False, "model": None, "name": KEYWORD_NAME, "source": None, "checked": 0.0}


def reset():
    """Forget the loaded model so the next call reads CLAUSE_MODEL_PATH again (used by tests)."""
    _state.update(loaded=False, model=None, name=KEYWORD_NAME, source=None, checked=0.0)


def _resolve() -> str:
    """The model file to use now: CLAUSE_MODEL_PATH itself, or the file current.json names inside that folder."""
    path = os.getenv("CLAUSE_MODEL_PATH", "").strip()
    if path and os.path.isdir(path):
        try:
            with open(os.path.join(path, POINTER), encoding="utf-8") as f:
                name = json.load(f)["file"]
            if os.path.basename(name) != name:
                return ""          # the pointer may only name a file inside the folder
            return os.path.join(path, name)
        except Exception as exc:
            log.warning("Model pointer not read (%s); using keyword baseline", type(exc).__name__)
            return ""
    return path


def _load():
    path = _resolve()
    _state.update(loaded=True, model=None, name=KEYWORD_NAME, source=path, checked=time.monotonic())
    if not path:
        return
    try:
        import joblib
        model = joblib.load(path)
        if model.predict(["test clause"])[0] not in TOPICS:
            raise ValueError("model gives unknown topics")
    except Exception as exc:
        log.warning("Trained classifier not loaded (%s); using keyword baseline", type(exc).__name__)
        return
    stem = os.path.splitext(os.path.basename(path))[0]
    _state.update(model=model, name=f"hybrid-{stem}")
    log.info("Trained classifier loaded: %s", _state["name"])


def _refresh():
    """Load on first use. With a folder, look at the pointer now and then and switch if it changed."""
    if not _state["loaded"]:
        _load()
    elif time.monotonic() - _state["checked"] >= CHECK_EVERY:
        _state["checked"] = time.monotonic()
        if _resolve() != _state["source"]:
            _load()


def classifier_name() -> str:
    _refresh()
    return _state["name"]


def classify(text: str) -> tuple[str, str]:
    """Return (topic, classifier name)."""
    _refresh()
    model = _state["model"]
    if model is not None:
        try:
            topic = str(model.predict([text])[0])
            if topic in TOPICS:
                return topic, _state["name"]
        except Exception as exc:
            log.warning("Trained classifier failed on a clause (%s); using keyword baseline", type(exc).__name__)
    return keyword_predict(text), KEYWORD_NAME
