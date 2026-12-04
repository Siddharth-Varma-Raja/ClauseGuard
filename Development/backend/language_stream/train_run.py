"""The steps of one retrain, as plain functions with no database (used by the retraining job).

    prepare(labelled_path, approved)   read the labelled clauses, add the approved corrections
    save_model(ctx, folder, file_name) train on everything and save once (never overwrites)
    score(ctx, with_corrections, ...)  leave-one-lease-out macro-F1, same test for old and new

Prints and logs nothing about clause text.
"""
import hashlib
import io
from collections import Counter
from pathlib import Path

import joblib

from language_stream.labels import read_jsonl
from language_stream.retrain import score as _score
from language_stream.train_tfidf import MIN_EXAMPLES, make_hybrid_model


def prepare(labelled_path: str, approved: list[dict]) -> dict:
    rows = read_jsonl(labelled_path)
    counts = Counter(r["category"] for r in rows)
    keep = {c for c, n in counts.items() if n >= MIN_EXAMPLES}      # classes with too few examples are ignored
    rows = [r for r in rows if r["category"] in keep]
    extra = [r for r in approved if r["category"] in keep]
    return {"rows": rows, "extra": extra, "labels": sorted(keep),
            "leases": len({r["lease_id"] for r in rows})}


def save_model(ctx: dict, folder: Path, file_name: str) -> str:
    """Train on the original clauses plus corrections and write <folder>/<file_name>. Returns its sha256.
    The folder must not exist yet and the file is created with 'xb', so an existing model is never overwritten."""
    data = ctx["rows"] + ctx["extra"]
    model = make_hybrid_model()
    model.fit([r["text"] for r in data], [r["category"] for r in data])
    buf = io.BytesIO()
    joblib.dump(model, buf)
    blob = buf.getvalue()
    folder.mkdir(parents=True, exist_ok=False)
    with open(folder / file_name, "xb") as f:
        f.write(blob)
    return hashlib.sha256(blob).hexdigest()


def score(ctx: dict, with_corrections: bool, progress=None) -> float:
    return _score(ctx["rows"], ctx["extra"] if with_corrections else [], ctx["labels"], progress)
