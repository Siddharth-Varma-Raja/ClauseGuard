"""Pick the clause classifier: the current trained model, else the fallback model, else the keyword baseline.

Order of preference:
1. The model named by the "current model" pointer. The app gives this module a function (set_pointer_source)
   that returns {"version", "path", "sha256"} or None. The file's sha256 is checked before it is loaded.
2. The fallback file in CLAUSE_MODEL_PATH (the model shipped with the deployment).
3. The keyword baseline, so the site keeps working whatever happens.

The pointer is looked at every few minutes (MODEL_CHECK_SECONDS, default 300), so a newly made-current model
goes live without a redeploy. After the first load the look happens in a background thread, never inside a
request: requests keep using the loaded model until the new one is ready, then switch in one step. If the
pointer cannot be read (database down), the model already loaded stays.
Only load files we made ourselves: joblib files are Python pickles. Log messages never include clause text.
"""
import hashlib
import logging
import os
import threading
import time

from language_stream.baseline import predict as keyword_predict

log = logging.getLogger(__name__)

KEYWORD_NAME = "keyword-baseline-v0"
TOPICS = {"deposit", "notice_period", "rent_review", "termination", "repairs", "access", "fees", "waiver", "other"}
CHECK_EVERY = int(os.getenv("MODEL_CHECK_SECONDS", "300"))

# "active" is (model, name, key). It is replaced as one value, so a request never sees a model with another model's name.
_state = {"loaded": False, "checked": 0.0, "active": (None, KEYWORD_NAME, None)}
_source = None          # function returning the current-model pointer, set by the app
_lock = threading.Lock()
_thread = None


def set_pointer_source(fn) -> None:
    global _source
    _source = fn
    reset()


def reset() -> None:
    """Forget the loaded model so the next call loads again (used by tests)."""
    wait_for_check()
    _state.update(loaded=False, checked=0.0, active=(None, KEYWORD_NAME, None))


def check_now() -> None:
    """Look at the pointer on the next call, without waiting for the interval."""
    _state["checked"] = 0.0


def wait_for_check() -> None:
    """Wait for a background look to finish (used by tests)."""
    t = _thread
    if t is not None and t.is_alive():
        t.join(10)


def _read_pointer():
    """(pointer or None, ok). ok is False when the pointer could not be read at all."""
    if _source is None:
        return None, True
    try:
        return _source(), True
    except Exception as exc:
        log.warning("Model pointer not read (%s)", type(exc).__name__)
        return None, False


def _load_file(path: str, sha256: str | None = None):
    import joblib
    if sha256:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != sha256:
            raise ValueError("model file does not match its checksum")
    model = joblib.load(path)
    if model.predict(["test clause"])[0] not in TOPICS:
        raise ValueError("model gives unknown topics")
    return model


def _build(pointer) -> tuple:
    """Load the best available model for this pointer. Returns (model, name, key) without touching the state."""
    candidates = []
    if pointer:
        candidates.append((pointer["path"], pointer.get("sha256"), (pointer["version"], pointer.get("sha256"))))
    fallback = os.getenv("CLAUSE_MODEL_PATH", "").strip()
    if fallback and os.path.isfile(fallback):
        candidates.append((fallback, None, ("fallback", fallback)))
    for path, sha, key in candidates:
        try:
            model = _load_file(path, sha)
        except Exception as exc:
            log.warning("Trained classifier not loaded (%s); trying the next option", type(exc).__name__)
            continue
        name = f"hybrid-{os.path.splitext(os.path.basename(path))[0]}"
        log.info("Trained classifier loaded: %s", name)
        return model, name, key
    if candidates:
        log.warning("Trained classifier not loaded; using keyword baseline")
    return None, KEYWORD_NAME, None


def _wanted_key(pointer):
    """The key the loaded model should have for this pointer."""
    if pointer:
        return (pointer["version"], pointer.get("sha256"))
    fallback = os.getenv("CLAUSE_MODEL_PATH", "").strip()
    return ("fallback", fallback) if fallback and os.path.isfile(fallback) else None


def _load() -> None:
    """First use: read the pointer and load (the database read has a short timeout; the fallback model covers a failure)."""
    pointer, _ = _read_pointer()
    _state.update(loaded=True, checked=time.monotonic(), active=_build(pointer))


def _check_pointer() -> None:
    """Background look: if the pointer changed, load the new model completely, then switch to it."""
    try:
        pointer, ok = _read_pointer()
        if not ok:
            return                                   # keep what is loaded
        if _wanted_key(pointer) != _state["active"][2]:
            _state["active"] = _build(pointer)
    except Exception as exc:
        log.warning("Model check failed (%s)", type(exc).__name__)


def _refresh() -> None:
    global _thread
    if not _state["loaded"]:
        with _lock:
            if not _state["loaded"]:
                _load()
    elif time.monotonic() - _state["checked"] >= CHECK_EVERY:
        with _lock:
            if _thread is None or not _thread.is_alive():
                _state["checked"] = time.monotonic()
                _thread = threading.Thread(target=_check_pointer, name="model-pointer-check", daemon=True)
                _thread.start()


def classifier_name() -> str:
    _refresh()
    return _state["active"][1]


def classify(text: str) -> tuple[str, str]:
    """Return (topic, classifier name)."""
    _refresh()
    model, name, _ = _state["active"]
    if model is not None:
        try:
            topic = str(model.predict([text])[0])
            if topic in TOPICS:
                return topic, name
        except Exception as exc:
            log.warning("Trained classifier failed on a clause (%s); using keyword baseline", type(exc).__name__)
    return keyword_predict(text), KEYWORD_NAME
