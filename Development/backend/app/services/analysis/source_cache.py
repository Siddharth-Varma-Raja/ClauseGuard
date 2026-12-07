"""
Per-process cache of each report's legal sources.

Sources (the Act, case or guidance a clause is checked against) are written
once, when a lease is analysed, and never changed. Loading them was the
largest single query in the load test (13% of database time), repeated every
time a report was opened. The cache holds plain values keyed by report
(DocumentReview) id, so it can never return another report's sources, and
needs no expiry because the rows never change. A deleted report's entry is
simply never asked for again and falls out when the cache is full.

Only sources are cached: clause rows hold is_reviewed and topic, which change,
and are still read from the database on every request.
"""
import threading
from collections import OrderedDict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.review import ClauseSource

MAX_REPORTS = 300

_lock = threading.Lock()
_reports: "OrderedDict[str, dict[str, list[dict]]]" = OrderedDict()


def _kind(source_type) -> str:
    return source_type.value if hasattr(source_type, "value") else str(source_type)


async def sources_for_report(db: AsyncSession, review_id: str, clause_ids: list[str]) -> dict[str, list[dict]]:
    """{clause id: [{kind, title, url, note}, ...]} for one report, from the cache or one query."""
    with _lock:
        hit = _reports.get(review_id)
        if hit is not None:
            _reports.move_to_end(review_id)
            return hit

    by_clause: dict[str, list[dict]] = {cid: [] for cid in clause_ids}
    if clause_ids:
        rows = await db.execute(
            select(ClauseSource)
            .where(ClauseSource.clause_review_id.in_(clause_ids))
            # The order MySQL returned them in before (its index order).
            .order_by(ClauseSource.clause_review_id, ClauseSource.id)
        )
        for s in rows.scalars():
            by_clause.setdefault(s.clause_review_id, []).append(
                {"kind": _kind(s.source_type), "title": s.source_name, "url": s.link, "note": s.description}
            )

    with _lock:
        _reports[review_id] = by_clause
        _reports.move_to_end(review_id)
        while len(_reports) > MAX_REPORTS:
            _reports.popitem(last=False)
    return by_clause


def clear() -> None:
    with _lock:
        _reports.clear()
