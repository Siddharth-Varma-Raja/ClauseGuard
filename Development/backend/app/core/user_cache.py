"""
Short-lived, per-process cache of the signed-in user's row.

Every authenticated request looks the user up by Firebase UID. In the load
test that was 1 in 8 of all database time, for a row that almost never
changes. The cache keeps the row's column values (not the ORM object, which
belongs to one request's session) for TTL_SECONDS.

Freshness:
- A change to a user saved by this process removes its entry at once
  (the after_update listener below).
- Another process (each Cloud Run instance runs 2 workers) may serve the old
  values for up to TTL_SECONDS. That only affects is_active, role and the
  profile fields; account endpoints (/me) bypass the cache (see deps.py), so a
  user always sees their own changes.
"""
import threading
import time

from sqlalchemy import event, inspect

from app.models.user import User

TTL_SECONDS = 30
MAX_ENTRIES = 10_000

_lock = threading.Lock()
_entries: dict[str, tuple[float, dict]] = {}
_columns = [c.key for c in inspect(User).mapper.column_attrs]


def get(firebase_uid: str) -> dict | None:
    """The cached column values, or None if missing or older than TTL_SECONDS."""
    with _lock:
        hit = _entries.get(firebase_uid)
        if hit is None:
            return None
        stored_at, values = hit
        if time.monotonic() - stored_at > TTL_SECONDS:
            del _entries[firebase_uid]
            return None
        return dict(values)


def put(user: User) -> None:
    values = {key: getattr(user, key) for key in _columns}
    with _lock:
        if len(_entries) >= MAX_ENTRIES:
            _entries.clear()
        _entries[user.firebase_uid] = (time.monotonic(), values)


def evict(firebase_uid: str) -> None:
    with _lock:
        _entries.pop(firebase_uid, None)


def clear() -> None:
    with _lock:
        _entries.clear()


@event.listens_for(User, "after_update")
def _evict_on_update(mapper, connection, target: User) -> None:
    evict(target.firebase_uid)
