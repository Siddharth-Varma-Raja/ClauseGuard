"""
Create, refresh or remove the test accounts a Locust run needs.

Run from the backend folder, with the backend's virtualenv:

    .venv/bin/python -m loadtests.setup_users create --users 500
    .venv/bin/python -m loadtests.setup_users tokens        # new tokens (they last 1 hour)
    .venv/bin/python -m loadtests.setup_users cleanup

Two targets:

  Local backend      uses backend/.env as it is (local MySQL, the local-dev
                     Firebase project from firebase-service-account.json).

  Deployed test      add --firebase-project clauseguard-512316 and point
  stack              DATABASE_URL / FIREBASE_WEB_API_KEY at it for this command
                     (Cloud SQL through the Cloud SQL Auth Proxy). See README.

`create` makes, for each test account:
  * a Firebase user  loadtest-0001 ... (email loadtest-0001@example.com)
  * a ClauseGuard user row
  * one analysed lease (Document + DocumentReview + clauses), so the read
    endpoints have real data. It has no stored file, so deleting it never
    touches Cloud Storage.
and then writes login tokens to loadtests/tokens.json.

Safety: refuses a protected (real production) Firebase project and a database
that is not on this machine, and asks you to type the Firebase project name
before changing anything (skip with --yes).
"""

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import firebase_admin
import google.auth
import httpx
from google.auth.transport.requests import AuthorizedSession
from firebase_admin import credentials
from sqlalchemy import delete, select

from app.config import settings
from app.core.firebase import init_firebase
from app.database import AsyncSessionLocal, engine
from app.models.document import Document, DocumentStatus
from app.models.review import ClauseReview, ClauseSource, DocumentReview, ReviewStatus, RiskLevel
from app.models.user import User
from seed_review_data import DUMMY_CLAUSES

# Real production Firebase projects: never load tested. clauseguard-512316 is
# a test project; add the real production project here once it exists.
PROTECTED_FIREBASE_PROJECTS: set[str] = set()
UID_PREFIX = "loadtest-"
TOKENS_FILE = Path(__file__).with_name("tokens.json")
SIGN_IN_URL = "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"


def uid_for(i: int) -> str:
    return f"{UID_PREFIX}{i:04d}"


def check_safe_target(firebase_project: str | None, allow_remote_db: bool, yes: bool) -> str:
    if firebase_project:
        # Application Default Credentials (gcloud auth application-default login).
        firebase_admin.initialize_app(credentials.ApplicationDefault(), {"projectId": firebase_project})
    else:
        init_firebase()
    project = firebase_admin.get_app().project_id
    if project in PROTECTED_FIREBASE_PROJECTS:
        sys.exit(f"Refusing to run: Firebase project {project} is real production.")

    host = urlparse(settings.database_url.replace("+aiomysql", "")).hostname
    if host not in ("localhost", "127.0.0.1") and not allow_remote_db:
        sys.exit(f"Refusing to run: database host {host} is not local. Use the Cloud SQL Auth Proxy, "
                 "or pass --allow-remote-db.")

    print(f"Firebase project: {project}   database host: {host}")
    if not yes and input("Type the Firebase project name to continue: ").strip() != project:
        sys.exit("Stopped: nothing was changed.")
    return project


# ── Firebase accounts ─────────────────────────────────────────────────────────
# Managed through the Firebase Auth REST API with an explicitly chosen login:
#   local backend      the service account in firebase-service-account.json
#   deployed stack     the operator's own gcloud login (application-default
#                      login), naming the project to bill as the API requires.
# Not "Application Default Credentials" in general: backend/.env sets
# GOOGLE_APPLICATION_CREDENTIALS to a service account that may read Firebase
# users but not create them.

_session: AuthorizedSession | None = None
_accounts_url = ""


def init_auth_api(project: str, use_gcloud_login: bool) -> None:
    global _session, _accounts_url
    if use_gcloud_login:
        config_dir = Path(os.environ.get("CLOUDSDK_CONFIG", Path.home() / ".config" / "gcloud"))
        login_file = config_dir / "application_default_credentials.json"
        if not login_file.exists():
            sys.exit("No gcloud login found: run `gcloud auth application-default login` first.")
        # A personal login keeps the scopes it was granted (cloud-platform);
        # asking for others is refused.
        creds, _ = google.auth.load_credentials_from_file(str(login_file), quota_project_id=project)
    else:
        creds = firebase_admin.get_app().credential.get_credential()
    _session = AuthorizedSession(creds)
    _accounts_url = f"https://identitytoolkit.googleapis.com/v1/projects/{project}/accounts"


def _auth_call(path: str, body: dict) -> dict:
    """One Firebase Auth admin call. Firebase limits how fast accounts can be
    created or changed; on QUOTA_EXCEEDED wait and try again."""
    for attempt in range(8):
        r = _session.post(_accounts_url + path, json=body, timeout=30)
        if r.ok:
            return r.json()
        if r.status_code in (429, 503) or "QUOTA_EXCEEDED" in r.text:
            time.sleep(min(2 ** attempt, 60))
            continue
        break
    raise RuntimeError(f"Firebase Auth {path or 'create'} failed: {r.status_code} {r.text[:300]}")


def list_test_uids() -> list[str]:
    uids, page = [], None
    while True:
        params = {"maxResults": 1000, **({"nextPageToken": page} if page else {})}
        r = _session.get(_accounts_url + ":batchGet", params=params, timeout=30)
        r.raise_for_status()
        data = r.json()
        uids += [u["localId"] for u in data.get("users", []) if u["localId"].startswith(UID_PREFIX)]
        page = data.get("nextPageToken")
        if not page or not data.get("users"):
            return uids


def create_firebase_users(count: int, password: str) -> set[str]:
    """Create the accounts that do not exist yet; return their uids."""
    existing = set(list_test_uids())
    new = [uid_for(i) for i in range(1, count + 1) if uid_for(i) not in existing]

    def one(uid: str) -> None:
        _auth_call("", {"localId": uid, "email": f"{uid}@example.com", "emailVerified": True,
                        "password": password})

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(one, new))
    print(f"Firebase users ready: {count} ({len(new)} new)")
    return set(new)


def set_passwords(uids: list[str], password: str) -> None:
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(lambda uid: _auth_call(":update", {"localId": uid, "password": password}), uids))


def delete_firebase_users() -> None:
    uids = list_test_uids()
    for start in range(0, len(uids), 1000):
        _auth_call(":batchDelete", {"localIds": uids[start:start + 1000], "force": True})
    print(f"Firebase users deleted: {len(uids)}")


# ── Database rows ─────────────────────────────────────────────────────────────

def seeded_lease(user_id: str, i: int) -> tuple[Document, DocumentReview]:
    now = datetime.now(timezone.utc)
    doc = Document(
        user_id=user_id,
        original_filename=f"loadtest-lease-{i:04d}.pdf",
        content_type="application/pdf",
        file_size_bytes=120_000,
        sha256_hash=hashlib.sha256(f"loadtest-{i}".encode()).hexdigest(),
        status=DocumentStatus.COMPLETED,
        char_count=8_000,
    )
    counts = {level: 0 for level in RiskLevel}
    for c in DUMMY_CLAUSES:
        counts[c["risk_level"]] += 1

    review = DocumentReview(
        total_clauses=len(DUMMY_CLAUSES),
        likely_unenforceable_count=counts[RiskLevel.LIKELY_UNENFORCEABLE],
        needs_review_count=counts[RiskLevel.NEEDS_REVIEW],
        compliant_count=counts[RiskLevel.COMPLIANT],
        informational_count=counts[RiskLevel.INFORMATIONAL],
        property_address=f"{i} Load Test Street, Dublin",
        monthly_rent_cents=180_000,
        deposit_cents=360_000,
        tenancy_start="2026-09-01",
        term_months=12,
        review_status=ReviewStatus.COMPLETED,
        reviewed_at=now,
    )
    return doc, review


async def create_db_rows(count: int) -> None:
    created = 0
    async with AsyncSessionLocal() as db:
        existing = set(
            (await db.execute(select(User.firebase_uid).where(User.firebase_uid.like(f"{UID_PREFIX}%")))).scalars()
        )
        for i in range(1, count + 1):
            uid = uid_for(i)
            if uid in existing:
                continue
            user = User(
                firebase_uid=uid,
                email=f"{uid}@example.com",
                display_name=f"Load Test {i}",
                gdpr_consent_at=datetime.now(timezone.utc),
            )
            db.add(user)
            await db.flush()

            doc, review = seeded_lease(user.id, i)
            db.add(doc)
            await db.flush()
            review.document_id = doc.id
            db.add(review)
            await db.flush()

            for c in DUMMY_CLAUSES:
                clause = ClauseReview(
                    review_id=review.id,
                    clause_number=c["clause_number"],
                    clause_title=c["clause_title"],
                    clause_text=c["clause_text"],
                    risk_level=c["risk_level"],
                    color_code=c["color_code"],
                    plain_english=c["plain_english"],
                    flagging_reason=c["flagging_reason"],
                    suggested_steps=json.dumps(c["suggested_steps"]) if c["suggested_steps"] else None,
                )
                db.add(clause)
                await db.flush()
                for s in c.get("sources", []):
                    db.add(ClauseSource(
                        clause_review_id=clause.id,
                        source_type=s["source_type"],
                        source_name=s["source_name"],
                        act_name=s.get("act_name"),
                        description=s.get("description"),
                        link=s.get("link"),
                    ))

            created += 1
            if created % 50 == 0:
                await db.commit()
                print(f"  database: {created} accounts created")
        await db.commit()
    print(f"Database accounts ready: {count} ({created} new)")


async def delete_db_rows() -> None:
    # Documents, reviews, clauses, events, notices and preferences are removed
    # by the ON DELETE CASCADE foreign keys.
    async with AsyncSessionLocal() as db:
        result = await db.execute(delete(User).where(User.firebase_uid.like(f"{UID_PREFIX}%")))
        await db.commit()
    print(f"Database accounts deleted: {result.rowcount}")


async def with_db(work) -> None:
    """Run database work, then close the pool's connections while the event loop
    is still open (otherwise Python closes them later and prints
    "RuntimeError: Event loop is closed")."""
    try:
        await work
    finally:
        await engine.dispose()


# ── Login tokens ──────────────────────────────────────────────────────────────

REFRESH_URL = "https://securetoken.googleapis.com/v1/token"


def _web_api_key() -> str:
    api_key = settings.firebase_web_api_key
    if not api_key:
        sys.exit("FIREBASE_WEB_API_KEY is not set; it must be the web API key of the target Firebase project.")
    return api_key


async def _sign_in(uids: list[str], password: str) -> list[dict]:
    """Sign accounts in with their password, as the app's login does."""
    api_key, limit = _web_api_key(), asyncio.Semaphore(20)

    async def one(client: httpx.AsyncClient, uid: str) -> dict:
        async with limit:
            r = await client.post(SIGN_IN_URL, params={"key": api_key},
                                  json={"email": f"{uid}@example.com", "password": password, "returnSecureToken": True})
        if r.status_code != 200:
            sys.exit(f"Sign-in failed for {uid}: {r.text[:300]}")
        data = r.json()
        return {"uid": uid, "id_token": data["idToken"], "refresh_token": data["refreshToken"],
                "expires_at": int(time.time()) + int(data.get("expiresIn", 3600))}

    async with httpx.AsyncClient(timeout=30) as client:
        return list(await asyncio.gather(*(one(client, uid) for uid in uids)))


async def _renew(accounts: list[dict]) -> tuple[list[dict], list[str]]:
    """Renew tokens from their refresh tokens: no account is changed, so no
    Firebase account-update quota is used. Returns (renewed, uids that failed)."""
    api_key, limit = _web_api_key(), asyncio.Semaphore(20)

    async def one(client: httpx.AsyncClient, a: dict) -> dict | None:
        async with limit:
            r = await client.post(REFRESH_URL, params={"key": api_key},
                                  data={"grant_type": "refresh_token", "refresh_token": a["refresh_token"]})
        if r.status_code != 200:
            return None
        data = r.json()
        return {"uid": a["uid"], "id_token": data["id_token"], "refresh_token": data["refresh_token"],
                "expires_at": int(time.time()) + int(data["expires_in"])}

    async with httpx.AsyncClient(timeout=30) as client:
        results = await asyncio.gather(*(one(client, a) for a in accounts))
    renewed = [r for r in results if r]
    failed = [a["uid"] for a, r in zip(accounts, results) if not r]
    return renewed, failed


def write_tokens(project: str, uids: list[str], new_uids: set[str], password: str) -> None:
    """Fresh tokens for `uids`. New accounts sign in with `password`; existing
    ones renew the session in tokens.json, and only where that is missing or
    revoked get `password` set (slowly: Firebase limits account updates)."""
    saved = {}
    if TOKENS_FILE.exists():
        data = json.loads(TOKENS_FILE.read_text())
        if data.get("firebase_project") == project:
            saved = {a["uid"]: a for a in data["accounts"]}

    renewed, failed = asyncio.run(_renew([saved[u] for u in uids if u in saved and u not in new_uids]))
    need_password = sorted(set(failed) | {u for u in uids if u not in saved and u not in new_uids})
    if need_password:
        print(f"Setting a new password for {len(need_password)} accounts without a usable session…")
        set_passwords(need_password, password)
    signed_in = asyncio.run(_sign_in(sorted(new_uids | set(need_password)), password))

    accounts = sorted(renewed + signed_in, key=lambda a: a["uid"])
    TOKENS_FILE.write_text(json.dumps({"firebase_project": project, "accounts": accounts}, indent=1))
    TOKENS_FILE.chmod(0o600)
    print(f"Tokens for {len(accounts)} accounts written to {TOKENS_FILE} "
          f"({len(renewed)} renewed, {len(signed_in)} signed in; valid for 1 hour, Locust refreshes them)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["create", "tokens", "cleanup"])
    parser.add_argument("--users", type=int, default=500, help="number of test accounts (default 500)")
    parser.add_argument("--firebase-project", help="Firebase project of a deployed backend, e.g. clauseguard-512316 "
                                                   "(uses gcloud Application Default Credentials)")
    parser.add_argument("--allow-remote-db", action="store_true", help="allow a database that is not on this machine")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = parser.parse_args()

    project = check_safe_target(args.firebase_project, args.allow_remote_db, args.yes)
    init_auth_api(project, use_gcloud_login=bool(args.firebase_project))
    # A fresh password each run, never stored; set only on accounts that need one.
    password = secrets.token_urlsafe(24)

    if args.action == "create":
        new_uids = create_firebase_users(args.users, password)
        asyncio.run(with_db(create_db_rows(args.users)))
        write_tokens(project, [uid_for(i) for i in range(1, args.users + 1)], new_uids, password)
    elif args.action == "tokens":
        uids = sorted(list_test_uids())
        if not uids:
            sys.exit("No test accounts exist yet: run `create` first.")
        write_tokens(project, uids, set(), password)
    else:
        asyncio.run(with_db(delete_db_rows()))
        delete_firebase_users()
        TOKENS_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
