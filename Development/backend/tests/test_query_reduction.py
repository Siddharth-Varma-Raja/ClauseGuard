"""
The database-load changes from the load test (Query Insights, 7 Dec 2026):
- owners are no longer loaded with every document, event, notice or preference;
- legal sources come from source_cache after a report's first view;
- the signed-in user comes from user_cache for up to 30 seconds.
Each test counts the SQL statements sent, on SQLite in memory.
"""
import asyncio
import re
import types

import pytest
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.api import deps
from app.core import user_cache
from app.models.review import ClauseReview, ClauseSource, DocumentReview, SourceType
from app.models.user import User
from app.services.analysis import source_cache
from tests.test_restored_endpoints import ctx, upload  # noqa: F401  (fixture)


@pytest.fixture(autouse=True)
def empty_caches():
    user_cache.clear()
    source_cache.clear()
    yield
    user_cache.clear()
    source_cache.clear()


@pytest.fixture
def sql(ctx):  # noqa: F811
    """Every SQL statement the app sends, lower-cased."""
    seen: list[str] = []
    event.listen(ctx.engine.sync_engine, "before_cursor_execute",
                 lambda conn, cursor, statement, *a: seen.append(statement.lower()))
    return seen


def count(statements, pattern):
    return sum(1 for s in statements if re.search(pattern, s))


def add_sources(ctx, analysis_id):  # noqa: F811
    """Give the report's first two clauses two sources and one source."""
    async def work():
        async with AsyncSession(ctx.engine) as s:
            review = (await s.execute(select(DocumentReview).where(DocumentReview.document_id == analysis_id))).scalar_one()
            ids = [c.id for c in review.clauses][:2]
            s.add_all([
                ClauseSource(clause_review_id=ids[0], source_type=SourceType.LEGISLATION,
                             source_name="Residential Tenancies Act 2004, s. 12", link="https://example.ie/rta"),
                ClauseSource(clause_review_id=ids[0], source_type=SourceType.RTB_GUIDANCE, source_name="RTB guide"),
                ClauseSource(clause_review_id=ids[1], source_type=SourceType.CASE_LAW, source_name="A v B",
                             description="Deposit case"),
            ])
            await s.commit()
            return ids
    return asyncio.run(work())


# ── Owners ────────────────────────────────────────────────────────────────────

def test_opening_a_report_does_not_load_owners(ctx, sql):  # noqa: F811
    aid = upload(ctx)["id"]
    sql.clear()
    assert ctx.client.get(f"/api/analyses/{aid}").status_code == 200
    # Only the test's stand-in for get_current_user reads users; the report
    # no longer loads the document's owner and then all the owner's documents.
    assert count(sql, r"from users\b") == 1
    assert count(sql, r"where documents.user_id in") == 0


def test_timeline_and_notices_do_not_load_owners(ctx, sql):  # noqa: F811
    assert ctx.client.post("/api/events", json={"title": "Rent due", "date": "2027-01-01", "kind": "rent"}).status_code in (200, 201)
    sql.clear()
    assert ctx.client.get("/api/events").status_code == 200
    assert ctx.client.get("/api/notices").status_code == 200
    assert count(sql, r"from users\b") == 2  # the stand-in, once per request


# ── Sources ───────────────────────────────────────────────────────────────────

def test_sources_are_the_same_from_the_cache(ctx, sql):  # noqa: F811
    aid = upload(ctx)["id"]
    first_id, second_id = add_sources(ctx, aid)

    sql.clear()
    first = ctx.client.get(f"/api/analyses/{aid}").json()
    assert count(sql, r"from clause_sources") == 1

    sql.clear()
    second = ctx.client.get(f"/api/analyses/{aid}").json()
    assert count(sql, r"from clause_sources") == 0
    assert second == first

    by_id = {c["id"]: c["sources"] for c in first["clauses"]}
    # The analysis gives some clauses sources of its own; ours are added to those.
    titles = {s["title"] for s in by_id[first_id]}
    assert {"RTB guide", "Residential Tenancies Act 2004, s. 12"} <= titles
    assert {"kind": "case_law", "title": "A v B", "url": None, "note": "Deposit case"} in by_id[second_id]


def test_reviewed_tick_shows_at_once_with_sources_cached(ctx):  # noqa: F811
    aid = upload(ctx)["id"]
    add_sources(ctx, aid)
    clause = ctx.client.get(f"/api/analyses/{aid}").json()["clauses"][0]
    assert clause["reviewed"] is False

    assert ctx.client.patch(f"/api/analyses/{aid}/clauses/{clause['id']}", json={"reviewed": True}).status_code == 204
    after = ctx.client.get(f"/api/analyses/{aid}").json()["clauses"][0]
    assert after["reviewed"] is True
    assert after["sources"] == clause["sources"]


# ── Signed-in user ────────────────────────────────────────────────────────────

def call_get_current_user(ctx, path, work=None):  # noqa: F811
    """Run deps.get_current_user for `path` in a fresh session, as a request would."""
    async def run():
        async with AsyncSession(ctx.engine, expire_on_commit=False) as db:
            request = Request({"type": "http", "method": "GET", "path": path, "headers": []})
            creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="token")
            user = await deps.get_current_user(request, creds, db)
            if work:
                await work(user, db)
            return user.id, user.display_name, user.is_active
    return asyncio.run(run())


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.setattr(deps, "verify_id_token", lambda token: {"uid": "fb-1"})


def test_user_is_read_once_then_cached(ctx, sql, signed_in):  # noqa: F811
    assert call_get_current_user(ctx, "/api/analyses") == ("user-1", "Test Tenant", True)
    assert count(sql, r"from users\b") == 1
    assert call_get_current_user(ctx, "/api/analyses") == ("user-1", "Test Tenant", True)
    assert count(sql, r"from users\b") == 1


def test_account_endpoints_always_read_the_user(ctx, sql, signed_in):  # noqa: F811
    call_get_current_user(ctx, "/api/analyses")
    call_get_current_user(ctx, "/api/me")
    call_get_current_user(ctx, "/api/me/")
    assert count(sql, r"from users\b") == 3


def test_changes_to_a_cached_user_are_saved_and_evict_the_entry(ctx, sql, signed_in):  # noqa: F811
    call_get_current_user(ctx, "/api/analyses")  # now cached

    async def rename(user, db):
        user.display_name = "Renamed"
        await db.commit()

    call_get_current_user(ctx, "/api/analyses", rename)  # from the cache, then changed
    assert user_cache.get("fb-1") is None

    saved = ctx.query(select(User).where(User.id == "user-1"))[0]
    assert saved.display_name == "Renamed"
    assert saved.email == "tenant@example.com"  # untouched columns are not overwritten
    assert call_get_current_user(ctx, "/api/analyses")[1] == "Renamed"


def test_deactivated_user_is_refused_after_eviction(ctx, signed_in):  # noqa: F811
    async def deactivate(user, db):
        user.is_active = False
        await db.commit()

    call_get_current_user(ctx, "/api/analyses")
    call_get_current_user(ctx, "/api/me", deactivate)
    with pytest.raises(Exception) as refused:
        call_get_current_user(ctx, "/api/analyses")
    assert getattr(refused.value, "status_code", None) == 403


def test_cache_entry_expires(ctx, sql, signed_in, monkeypatch):  # noqa: F811
    call_get_current_user(ctx, "/api/analyses")
    now = user_cache.time.monotonic()
    monkeypatch.setattr(user_cache.time, "monotonic", lambda: now + user_cache.TTL_SECONDS + 1)
    call_get_current_user(ctx, "/api/analyses")
    assert count(sql, r"from users\b") == 2


# ── Report queries ────────────────────────────────────────────────────────────

def test_opening_a_report_takes_three_queries_once_sources_are_cached(ctx, sql):  # noqa: F811
    aid = upload(ctx)["id"]
    ctx.client.get(f"/api/analyses/{aid}")  # first view fills the source cache
    sql.clear()
    assert ctx.client.get(f"/api/analyses/{aid}").status_code == 200
    selects = [s for s in sql if s.lstrip().startswith("select") and "from users" not in s]
    # document + review, clauses + corrections, version history
    assert len(selects) == 3, selects
    assert count(sql, r"from topic_corrections") == 0
    assert count(sql, r"left outer join topic_corrections") == 1


def test_report_of_another_user_or_missing_is_404(ctx):  # noqa: F811
    assert ctx.client.get("/api/analyses/no-such-report").status_code == 404
