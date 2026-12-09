"""Where the app reads "which model is current" from: the current_model table (read-only, plain SQL).

The loader in language_stream.classifier calls read_current() every few minutes, in a background thread. It needs a normal
(synchronous) database connection, which it makes once from DATABASE_URL_SYNC. Model files are looked
up under MODEL_ROOT (a read-only mount of the models bucket); a path that leaves that folder is refused.
"""
import os
from pathlib import Path

from sqlalchemy import create_engine, text

_engine = None


def _default_engine():
    global _engine
    if _engine is None:
        from app.config import settings
        url = settings.database_url_sync
        # A slow database must not hold anything up: 3 seconds to connect and to answer (MySQL drivers).
        args = {"connect_timeout": 3, "read_timeout": 3} if url.startswith("mysql") else {}
        _engine = create_engine(url, pool_pre_ping=True, pool_recycle=1800, connect_args=args)
    return _engine


def read_current(engine=None, root: str | None = None) -> dict | None:
    """{"version", "path" (absolute), "sha256"} for the current model, or None if none is set."""
    root = root or os.getenv("MODEL_ROOT", "").strip()
    if not root:
        return None
    with (engine or _default_engine()).connect() as conn:
        row = conn.execute(text(
            "SELECT m.version, m.path, m.sha256 FROM current_model c "
            "JOIN model_versions m ON m.version = c.version WHERE c.id = 1"
        )).first()
    if row is None:
        return None
    base = Path(root).resolve()
    path = (base / row.path).resolve()
    if base != path and base not in path.parents:
        return None                                  # a path that leaves MODEL_ROOT is never loaded
    return {"version": row.version, "path": str(path), "sha256": row.sha256}
