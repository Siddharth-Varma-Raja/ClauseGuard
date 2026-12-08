"""
ClauseGuard API load test.

Each simulated user is a tenant signed in to one of the test accounts made by
setup_users.py, browsing their lease, timeline, notices and settings.

Choose the test with LT_PROFILE (default: load). Users scale with
LT_MAX_USERS (default 500):

    smoke   2 users for 1 minute: checks the script and logins work
    load    ramp to 500, hold 15 minutes: normal peak traffic
    stress  step up 100 at a time to 500, 3 minutes per step: where does it bend?
    spike   50 users, then 500 within 10 seconds: a sudden rush
    soak    half the users (250) for 1 hour: leaks, pool exhaustion, token refresh
    manual  no profile: use -u / -r on the command line or the web UI

Endpoints that call Gemini or run the upload pipeline cost money, so they
are off unless switched on:

    LT_ENABLE_LLM=1      clause questions, lease chat, landlord email
    LT_UPLOAD_FILE=path  upload that PDF, then delete the analysis it created

Other settings: LT_TOKENS_FILE, LT_WAIT_MIN / LT_WAIT_MAX (seconds between
actions, default 1-5), LT_P95_READ_MS / LT_P95_WRITE_MS / LT_MAX_FAIL_RATIO
(pass/fail targets), LT_WORKER_STRIDE (see README, distributed runs).
"""

import itertools
import json
import logging
import math
import os
import random
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import requests
from locust import HttpUser, LoadTestShape, between, events, tag, task
from locust.runners import WorkerRunner

HERE = Path(__file__).resolve().parent

PROFILE = os.environ.get("LT_PROFILE", "load")
MAX_USERS = int(os.environ.get("LT_MAX_USERS", "500"))
ENABLE_LLM = os.environ.get("LT_ENABLE_LLM") == "1"
UPLOAD_FILE = os.environ.get("LT_UPLOAD_FILE")
P95_READ_MS = float(os.environ.get("LT_P95_READ_MS", "500"))
P95_WRITE_MS = float(os.environ.get("LT_P95_WRITE_MS", "800"))
MAX_FAIL_RATIO = float(os.environ.get("LT_MAX_FAIL_RATIO", "0.01"))

# Slow by design (Gemini, Document AI): left out of the latency targets.
SLOW_ENDPOINTS = {
    "POST /api/analyses [upload]",
    "POST /api/analyses/[id]/clauses/[id]/questions",
    "POST /api/analyses/[id]/questions",
    "POST /api/notices/generate-landlord-email",
    "GET /api/me/gdpr-export",
}

log = logging.getLogger("clauseguard")


# ── Test accounts and their login tokens ──────────────────────────────────────

def firebase_web_api_key() -> str:
    key = os.environ.get("FIREBASE_WEB_API_KEY", "")
    env_file = HERE.parent / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("FIREBASE_WEB_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    return key


class Account:
    """One test account. Refreshes its Firebase ID token before it expires."""

    REFRESH_URL = "https://securetoken.googleapis.com/v1/token"

    def __init__(self, data: dict):
        self.uid = data["uid"]
        self.id_token = data["id_token"]
        self.refresh_token = data["refresh_token"]
        self.expires_at = data["expires_at"]

    def bearer(self) -> dict:
        if time.time() > self.expires_at - 300:
            self.refresh()
        return {"Authorization": f"Bearer {self.id_token}"}

    def refresh(self) -> None:
        r = requests.post(
            self.REFRESH_URL,
            params={"key": firebase_web_api_key()},
            data={"grant_type": "refresh_token", "refresh_token": self.refresh_token},
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        self.id_token = data["id_token"]
        self.refresh_token = data["refresh_token"]
        self.expires_at = int(time.time()) + int(data["expires_in"])


def load_accounts() -> list[Account]:
    path = Path(os.environ.get("LT_TOKENS_FILE", HERE / "tokens.json"))
    if not path.exists():
        return []
    return [Account(a) for a in json.loads(path.read_text())["accounts"]]


def check_token_refresh(accounts: list[Account]) -> None:
    """Stop before the test if tokens cannot be refreshed.

    Tokens last an hour, so every run longer than that (and any run started
    late) refreshes them with FIREBASE_WEB_API_KEY. If that is the key of a
    different Firebase project than the tokens' (e.g. backend/.env's local
    key in a terminal without the export), every user would fail silently."""
    if not accounts:
        return
    path = Path(os.environ.get("LT_TOKENS_FILE", HERE / "tokens.json"))
    project = json.loads(path.read_text()).get("firebase_project", "?")
    try:
        accounts[0].refresh()
    except requests.HTTPError as e:
        sys.exit(
            f"Cannot refresh the test accounts' login tokens ({e.response.status_code}). "
            f"The tokens belong to Firebase project {project}: export FIREBASE_WEB_API_KEY "
            "with that project's web API key in this terminal, then run again."
        )


ACCOUNTS = load_accounts()
check_token_refresh(ACCOUNTS)
_claimed = itertools.count()
_warned_shared = False


def claim_account(environment) -> Account:
    """Give each simulated user its own account, as far as there are enough."""
    global _warned_shared
    if not ACCOUNTS:
        raise RuntimeError("No test accounts: run `python -m loadtests.setup_users create` first.")
    worker = getattr(environment.runner, "worker_index", 0) or 0
    stride = int(os.environ.get("LT_WORKER_STRIDE", "0"))
    n = next(_claimed)
    if n >= len(ACCOUNTS) and not _warned_shared:
        log.warning("More users than test accounts (%d): some accounts are shared.", len(ACCOUNTS))
        _warned_shared = True
    return ACCOUNTS[(worker * stride + n) % len(ACCOUNTS)]


# ── The simulated tenant ──────────────────────────────────────────────────────

QUESTIONS = [
    "Can my landlord keep my whole deposit for this?",
    "Is this clause legal in Ireland?",
    "What should I ask the landlord to change here?",
]


class Tenant(HttpUser):
    """
    Weights follow how the app is used: mostly reading the lease report,
    some ticking clauses and timeline items, a few notice checks.
    """

    wait_time = between(float(os.environ.get("LT_WAIT_MIN", "1")), float(os.environ.get("LT_WAIT_MAX", "5")))

    def on_start(self):
        self.account = claim_account(self.environment)
        self.analysis_ids: list[str] = []
        self.clause_ids: dict[str, list[str]] = {}
        self.list_analyses()

    # Helpers

    def call(self, method: str, path: str, name: str | None = None, **kw):
        kw.setdefault("headers", {}).update(self.account.bearer())
        return self.client.request(method, path, name=name or f"{method} {path}", **kw)

    def an_analysis(self) -> str | None:
        return random.choice(self.analysis_ids) if self.analysis_ids else None

    def a_clause(self) -> tuple[str, str] | None:
        known = [(a, c) for a, cs in self.clause_ids.items() for c in cs]
        return random.choice(known) if known else None

    # Lease reports (reads)

    @task(20)
    def list_analyses(self):
        r = self.call("GET", "/api/analyses")
        if r.ok:
            self.analysis_ids = [a["id"] for a in r.json()]

    @task(20)
    def view_analysis(self):
        aid = self.an_analysis()
        if not aid:
            return
        r = self.call("GET", f"/api/analyses/{aid}", name="GET /api/analyses/[id]")
        if r.ok:
            self.clause_ids[aid] = [c["id"] for c in r.json().get("clauses", [])]

    @task(6)
    def mark_clause_reviewed(self):
        pick = self.a_clause()
        if not pick:
            return
        aid, cid = pick
        self.call("PATCH", f"/api/analyses/{aid}/clauses/{cid}", name="PATCH /api/analyses/[id]/clauses/[id]",
                  json={"reviewed": random.choice([True, False])})

    # Timeline

    @task(8)
    def view_timeline(self):
        self.call("GET", "/api/events")

    @task(4)
    def add_complete_and_remove_event(self):
        when = (date.today() + timedelta(days=random.randint(1, 365))).isoformat()
        r = self.call("POST", "/api/events",
                      json={"title": "Rent review reminder", "date": when, "kind": random.choice(["event", "deadline", "rent"])})
        if not r.ok:
            return
        eid = r.json()["id"]
        self.call("PATCH", f"/api/events/{eid}", name="PATCH /api/events/[id]", json={"done": True})
        self.call("DELETE", f"/api/events/{eid}", name="DELETE /api/events/[id]")

    # Notices (checked by the rules engine, no LLM)

    @task(6)
    def view_notices(self):
        self.call("GET", "/api/notices")

    @task(3)
    def check_a_notice(self):
        notice = random.choice([
            {"type": "entry", "answers": {"hoursNotice": random.choice([12, 24, 48]), "isEmergency": False}},
            {"type": "rent", "answers": {"inRpz": True, "currentRent": 1800, "newRent": random.choice([1830, 1900])}},
            {"type": "termination", "answers": {"durationMonths": 18, "noticeDays": random.choice([60, 90]), "reason": "sale"}},
        ])
        r = self.call("POST", "/api/notices", json=notice)
        if r.ok:
            self.call("GET", f"/api/notices/{r.json()['id']}", name="GET /api/notices/[id]")

    # Account

    @task(5)
    def view_profile(self):
        self.call("GET", "/api/me")

    @task(5)
    def view_preferences(self):
        self.call("GET", "/api/me/preferences")

    @task(2)
    def change_preferences(self):
        self.call("PATCH", "/api/me/preferences", json={
            "explanationDetail": random.choice(["simple", "detailed"]),
            "remindersEnabled": random.choice([True, False]),
        })

    @task(1)
    def export_my_data(self):
        self.call("GET", "/api/me/gdpr-export")

    # Gemini endpoints: cost money, off unless LT_ENABLE_LLM=1

    if ENABLE_LLM:
        @task(2)
        def ask_about_clause(self):
            pick = self.a_clause()
            if not pick:
                return
            aid, cid = pick
            self.call("POST", f"/api/analyses/{aid}/clauses/{cid}/questions",
                      name="POST /api/analyses/[id]/clauses/[id]/questions",
                      json={"question": random.choice(QUESTIONS), "history": []})

        @task(2)
        def chat_about_lease(self):
            aid = self.an_analysis()
            if aid:
                self.call("POST", f"/api/analyses/{aid}/questions", name="POST /api/analyses/[id]/questions",
                          json={"question": random.choice(QUESTIONS), "history": []})

        @task(1)
        def draft_landlord_email(self):
            # Limited to 5 a minute per IP address: from one machine, most of
            # these return 429 at scale. That is the limiter working.
            self.call("POST", "/api/notices/generate-landlord-email",
                      json={"detectedDeviations": ["Landlord may enter without notice"]})

    # Upload pipeline: off unless LT_UPLOAD_FILE is set

    if UPLOAD_FILE:
        # Tagged so a separate, small Locust run can do only uploads
        # (`--tags upload`) while the main test supplies the background load.
        @tag("upload")
        @task(1)
        def upload_then_delete(self):
            with open(UPLOAD_FILE, "rb") as f:
                r = self.call("POST", "/api/analyses", name="POST /api/analyses [upload]",
                              files={"file": (Path(UPLOAD_FILE).name, f, "application/pdf")}, timeout=180)
            if r.status_code == 201:
                self.call("DELETE", f"/api/analyses/{r.json()['id']}", name="DELETE /api/analyses/[id]")


# ── Test profiles ─────────────────────────────────────────────────────────────

def stages(profile: str, peak: int) -> list[tuple[int, int, float]]:
    """(end time in seconds, users, users started per second) for each stage."""
    def users(fraction: float) -> int:
        return max(1, math.ceil(peak * fraction))

    if profile == "smoke":
        return [(60, 2, 1)]
    if profile == "load":
        return [(300, peak, peak / 240), (1200, peak, peak / 240), (1320, 0, peak / 60)]
    if profile == "stress":
        steps, t = [], 0
        for k in range(1, 6):
            t += 180
            steps.append((t, users(k / 5), peak / 50))
        return steps + [(t + 120, 0, peak / 60)]
    if profile == "spike":
        return [(120, users(0.1), 5), (300, peak, peak / 10), (420, users(0.1), peak / 10), (480, 0, peak / 60)]
    if profile == "soak":
        half = users(0.5)
        return [(300, half, half / 240), (3900, half, half / 240), (3960, 0, half / 60)]
    raise ValueError(f"Unknown LT_PROFILE {profile!r}: use smoke, load, stress, spike, soak or manual")


if PROFILE != "manual":
    class ProfileShape(LoadTestShape):
        plan = stages(PROFILE, MAX_USERS)

        def tick(self):
            now = self.get_run_time()
            for end, users, rate in self.plan:
                if now < end:
                    return users, rate
            return None


# ── Pass / fail ───────────────────────────────────────────────────────────────

@events.quitting.add_listener
def check_targets(environment, **_kwargs):
    """Fail the run (exit code 1) when it misses its targets, so CI can gate on it."""
    if isinstance(environment.runner, WorkerRunner):
        return  # the master holds the combined numbers

    problems = []
    total = environment.stats.total
    if total.num_requests == 0:
        problems.append("no requests were made")
    elif total.fail_ratio > MAX_FAIL_RATIO:
        problems.append(f"failure ratio {total.fail_ratio:.2%} is over {MAX_FAIL_RATIO:.2%}")

    for entry in environment.stats.entries.values():
        if entry.name in SLOW_ENDPOINTS or entry.num_requests < 20:
            continue
        limit = P95_READ_MS if entry.method == "GET" else P95_WRITE_MS
        p95 = entry.get_response_time_percentile(0.95)
        if p95 > limit:
            problems.append(f"{entry.name}: p95 {p95:.0f} ms is over {limit:.0f} ms")

    if problems:
        log.error("Targets missed:\n  " + "\n  ".join(problems))
        environment.process_exit_code = 1
    else:
        log.info("All targets met.")
