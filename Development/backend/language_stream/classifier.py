"""Pick the clause classifier: the current trained model, else the fallback model, else the keyword baseline.

Order of preference:
1. The model named by the "current model" pointer. The app gives this module a function (set_pointer_source)
   that returns {"version", "path", "sha256"} or None. The file's sha256 is checked before it is loaded.
2. The fallback file in CLAUSE_MODEL_PATH (the model shipped with the deployment).
3. The keyword baseline, so the site keeps working whatever happens.

The pointer is looked at every few minutes (MODEL_CHECK_SECONDS, default 300), so a newly made-current model
goes live without a redeploy. If the pointer cannot be read (database down), the model already loaded stays.
Only load files we made ourselves: joblib files are Python pickles. Log messages never include clause text.
"""
import hashlib
import logging
import os
import time

from language_stream.baseline import predict as keyword_predict

log = logging.getLogger(__name__)

KEYWORD_NAME = "keyword-baseline-v0"
TOPICS = {"deposit", "notice_period", "rent_review", "termination", "repairs", "access", "fees", "waiver", "other"}
CHECK_EVERY = int(os.getenv("MODEL_CHECK_SECONDS", "300"))

_state = {"loaded": False, "model": None, "name": KEYWORD_NAME, "key": None, "checked": 0.0}
_source = None          # function returning the current-model pointer, set by the app


def set_pointer_source(fn) -> None:
    global _source
    _source = fn
    reset()


def reset() -> None:
    """Forget the loaded model so the next call loads again (used by tests and after a pointer change)."""
    _state.update(loaded=False, model=None, name=KEYWORD_NAME, key=None, checked=0.0)


def check_now() -> None:
    """Look at the pointer on the next call, without waiting for the interval."""
    _state["checked"] = 0.0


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


def _load() -> None:
    pointer, _ = _read_pointer()
    _state.update(loaded=True, model=None, name=KEYWORD_NAME, key=None, checked=time.monotonic())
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
        stem = os.path.splitext(os.path.basename(path))[0]
        _state.update(model=model, name=f"hybrid-{stem}", key=key)
        log.info("Trained classifier loaded: %s", _state["name"])
        return
    if pointer is None and not fallback:
        return
    log.warning("Trained classifier not loaded; using keyword baseline")


def _refresh() -> None:
    """Load on first use; after that look at the pointer now and then and switch if it changed."""
    if not _state["loaded"]:
        _load()
    elif time.monotonic() - _state["checked"] >= CHECK_EVERY:
        _state["checked"] = time.monotonic()
        pointer, ok = _read_pointer()
        if not ok:
            return                                   # keep what is loaded
        new_key = (pointer["version"], pointer.get("sha256")) if pointer else None
        if new_key is None:
            new_key = _state["key"] if _state["key"] and _state["key"][0] == "fallback" else new_key
        if new_key != _state["key"]:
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
