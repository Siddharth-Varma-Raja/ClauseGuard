# Load testing the ClauseGuard API

Locust simulates up to 500 signed-in tenants using the API at the same time:
reading their lease report, ticking clauses, managing timeline events,
checking notices and changing settings.

| File | What it is |
|---|---|
| `setup_users.py` | Creates the 500 test accounts (Firebase + database), each with one analysed lease, and writes their login tokens to `tokens.json` |
| `locustfile.py` | The simulated tenant, the test profiles and the pass/fail targets |
| `locust.conf` | Defaults (`host = http://localhost:8000`) |

There are two targets:

- **Local backend**, for developing the tests and first numbers (sections 1–4).
- **The deployed test stack** (Cloud project `clauseguard-512316`:
  Cloud Run, Cloud SQL, load balancer, Cloud Armor), for the results we
  report (section 5). It is a test project; real production will be a new
  Google Cloud project, and is never load tested.

`setup_users.py` refuses a non-local database (use the Cloud SQL Auth Proxy)
and any project listed in `PROTECTED_FIREBASE_PROJECTS`, and asks you to
type the Firebase project name before it changes anything. Once the real
production project exists, add its name to that list.

## 1. One-time setup

From `Development/backend`:

```bash
# Locust gets its own virtualenv so it can't clash with the backend's packages.
# Use Python 3.10 or newer (macOS's built-in python3 is too old).
python3.13 -m venv loadtests/.venv
loadtests/.venv/bin/pip install -r loadtests/requirements.txt
```

`backend/.env` must have `FIREBASE_WEB_API_KEY`, and the service account must
belong to the **test** Firebase project (`clauseguard-d6e96`).

## 2. Create the test accounts

```bash
.venv/bin/python -m loadtests.setup_users create --users 500
```

This creates Firebase users `loadtest-0001` … `loadtest-0500`
(`@example.com`), their database rows and one analysed lease each, then writes
`loadtests/tokens.json`. It is safe to run again: existing accounts are reused.

Tokens last 1 hour. Locust refreshes them during a run, but if more than an
hour has passed since `create`, get fresh ones before starting:

```bash
.venv/bin/python -m loadtests.setup_users tokens
```

## 3. Start the backend the way it runs in production

Run the production Docker image with the same limits as one Cloud Run
instance (2 CPU, 2 GiB, one uvicorn process), so local numbers are not
flattering:

```bash
docker build -t clauseguard-api .
docker run --rm -p 8000:8080 --cpus=2 --memory=2g \
  --env-file .env -e RUN_MIGRATIONS=false \
  -e DATABASE_URL=mysql+aiomysql://root:root@host.docker.internal:3306/clauseguard \
  -v "$PWD/firebase-service-account.json:/app/firebase-service-account.json:ro" \
  clauseguard-api
```

(Change the database user and password to match your `.env`.) Production
runs up to 5 such instances; one local container shows what one instance
handles.

## 4. Run a test

From `Development/backend/loadtests`:

```bash
LT_PROFILE=smoke  .venv/bin/locust --headless --html reports/smoke.html  --csv reports/smoke
LT_PROFILE=load   .venv/bin/locust --headless --html reports/load.html   --csv reports/load
LT_PROFILE=stress .venv/bin/locust --headless --html reports/stress.html --csv reports/stress
LT_PROFILE=spike  .venv/bin/locust --headless --html reports/spike.html  --csv reports/spike
LT_PROFILE=soak   .venv/bin/locust --headless --html reports/soak.html   --csv reports/soak
```

Leave out `--headless` to watch live charts at http://localhost:8089.

| Profile | Users | Duration | Answers |
|---|---|---|---|
| `smoke` | 2 | 1 min | Do the script and logins work? Run this first. |
| `load` | ramp to 500 over 5 min, hold 15 min | 22 min | Does it meet the targets at peak traffic? |
| `stress` | 100 → 200 → 300 → 400 → 500, 3 min per step | 17 min | At what point does latency or the error rate break, and what breaks first? |
| `spike` | 50, then 500 within 10 s, back to 50 | 8 min | Does it survive a sudden rush (and Cloud Run scaling from cold)? |
| `soak` | 250 | 66 min | Memory leaks, database connections running out, token refresh |
| `manual` | your `-u` / `-r` | your `-t` | Anything else |

`LT_MAX_USERS` scales every profile (default 500).

Each user waits 1–5 seconds between actions (`LT_WAIT_MIN`, `LT_WAIT_MAX`),
so 500 users make about 160 requests a second.

### What the simulated tenant does

| Weight | Action | Endpoints |
|---|---|---|
| 20 | Open the leases list | `GET /api/analyses` |
| 20 | Open a lease report | `GET /api/analyses/{id}` |
| 8 | Open the timeline | `GET /api/events` |
| 6 | Tick a clause as reviewed | `PATCH /api/analyses/{id}/clauses/{id}` |
| 6 | Open notices | `GET /api/notices` |
| 5 / 5 | Profile, preferences | `GET /api/me`, `GET /api/me/preferences` |
| 4 | Add, complete and remove a timeline event | `POST`, `PATCH`, `DELETE /api/events…` |
| 3 | Check a notice (rules engine) and open the result | `POST /api/notices`, `GET /api/notices/{id}` |
| 2 | Change preferences | `PATCH /api/me/preferences` |
| 1 | Download my data (GDPR) | `GET /api/me/gdpr-export` |

### Endpoints that cost money (off by default)

```bash
LT_ENABLE_LLM=1 ...               # clause questions, lease chat, landlord email (Gemini)
LT_UPLOAD_FILE=fixtures/sample-lease.pdf ...  # upload that PDF (Cloud DLP redaction, Cloud Storage; Document AI
                                             # only for scanned pages; analysis is local), then delete it
```

`fixtures/sample-lease.pdf` is a synthetic 32-page Irish tenancy agreement (no real
people). Every page has a text layer, so it skips OCR and tests the text path.

Every one of these calls is billed. Run them only in a small, separate test,
e.g. `LT_PROFILE=manual LT_ENABLE_LLM=1 locust --headless -u 10 -r 2 -t 3m`.
The landlord email endpoint allows 5 requests a minute per IP address, so from
one machine most of those requests get 429. That is the rate limiter working.

## 5. Test the deployed test stack (`clauseguard-512316`)

These are the results we report: the real image on Cloud Run (2 CPU, 2 GiB,
at most 10 requests at a time per instance, 0–5 instances), Cloud SQL, the
load balancer and Cloud Armor, reached at `https://api.clauseguard.ie`.
Everything it calls (Cloud Run, Cloud SQL, Gemini) is billed to that project.

**a. Sign in to Google Cloud** as an owner of the project:

```bash
gcloud auth login
gcloud auth application-default login
gcloud auth application-default set-quota-project clauseguard-512316
```

**b. Reach Cloud SQL** through the Cloud SQL Auth Proxy, in its own terminal
(port 3307, so it does not clash with a local MySQL):

```bash
cloud-sql-proxy clauseguard-512316:europe-west1:clauseguard-db --port 3307
```

**c. Create the accounts** in that project's Firebase and database. Take the
database user and password from the `cg-database-url` secret, and the web API
key from the Firebase console (Project settings → General):

```bash
export DATABASE_URL='mysql+aiomysql://USER:PASSWORD@127.0.0.1:3307/clauseguard'
export FIREBASE_WEB_API_KEY='<web API key of clauseguard-512316>'
.venv/bin/python -m loadtests.setup_users create --users 500 --firebase-project clauseguard-512316
```

The Email/Password sign-in method must be enabled in that Firebase project.

**d. Let the test machine past Cloud Armor.** Its rule allows 300 requests a
minute per IP address; 500 users from one machine send about 10,000. Add a
temporary rule that lets only this machine's address through, and nothing else:

```bash
MY_IP=$(curl -s https://ifconfig.me)
gcloud compute security-policies rules create 900 --project=clauseguard-512316 \
  --security-policy=cg-armor --src-ip-ranges="$MY_IP/32" --action=allow \
  --description="Load test machine (temporary)"
```

**e. Decide the warm-up setting.** The service runs with 0 minimum instances,
so the first requests wait for a cold start. Run the spike test as deployed;
for the load and stress tests, note in the results which setting was used.

**f. Run the tests** from `loadtests/`, with the same `FIREBASE_WEB_API_KEY`
still exported (Locust refreshes the tokens with it):

```bash
LT_PROFILE=smoke .venv/bin/locust --headless --host https://api.clauseguard.ie \
  --html reports/cloud-smoke.html --csv reports/cloud-smoke
```

and the same for `load`, `stress`, `spike` and `soak`. Watch Cloud Run's
instance count and request latency, Cloud SQL's connections and CPU, and the
backend's logs in the Cloud console while they run (section 7).

**g. Afterwards** remove the Cloud Armor rule, then any lease files the test
accounts stored (deleting the accounts alone does not remove them from Cloud
Storage), then the accounts themselves (section 9, with the same exports and
`--firebase-project clauseguard-512316`):

```bash
gcloud compute security-policies rules delete 900 --project=clauseguard-512316 --security-policy=cg-armor --quiet

# From Development/backend: fresh tokens, then each account's delete-all, under Cloud Armor's 300/minute.
.venv/bin/python -m loadtests.setup_users tokens --firebase-project clauseguard-512316 --yes
loadtests/.venv/bin/python - <<'EOF'
import json, time, requests
for a in json.load(open('loadtests/tokens.json'))['accounts']:
    requests.delete('https://api.clauseguard.ie/api/analyses',
                    headers={'Authorization': 'Bearer ' + a['id_token']}, timeout=60)
    time.sleep(0.25)
EOF
```

The full step-by-step runbook, with checks after each step, is in the team's
"ClauseGuard API Load Testing Plan" document.

## 6. Pass or fail

At the end of a run, Locust exits with code **1** if any target was missed,
so a CI job can fail on it:

| Target | Default | Setting |
|---|---|---|
| Failed requests | under 1% | `LT_MAX_FAIL_RATIO=0.01` |
| p95 of each read (`GET`) | under 500 ms | `LT_P95_READ_MS` |
| p95 of each write | under 800 ms | `LT_P95_WRITE_MS` |

Endpoints with fewer than 20 requests, and the slow-by-design ones (Gemini,
upload, GDPR export), are not checked against the latency targets.

## 7. What to watch during a run

Locust only shows what the client sees. To find out *why* it slows down, watch:

- **Database connections**: each backend process has 5 connections plus 10
  overflow (SQLAlchemy defaults, `app/database.py`). Errors such as
  `QueuePool limit … reached` or timeouts mean the pool, not the code, is the
  bottleneck. On Cloud SQL, compare with its `max_connections`.
- **Firebase token checks**: the first request with each token calls Firebase
  to verify it, then the result is cached per process. Expect slower requests
  in the first minute.
- **CPU and memory** of the backend (`docker stats` locally; Cloud Run and
  Cloud SQL metrics on the deployed stack, including how many instances
  started).
- **Cloud Run's limit**: 5 instances × 10 requests = 50 requests in flight at
  most. Requests beyond that queue, then fail with 429 or 503. If the stress
  test hits this before anything else, the fix is a deploy setting, not code.
- **Backend logs** for errors.

## 8. Using several CPU cores for Locust

One Locust process can drive 500 users with these wait times. If its CPU sits
near 100%, use more processes and give each its own block of accounts:

```bash
LT_PROFILE=load LT_WORKER_STRIDE=125 .venv/bin/locust --headless --processes 4
```

Set `LT_WORKER_STRIDE` to the number of accounts divided by the number of
processes. Without it, processes share accounts, which still works but is less
realistic.

## 9. Clean up

```bash
.venv/bin/python -m loadtests.setup_users cleanup
```

This deletes the test accounts from the database (their leases, events and
notices go with them) and from Firebase, and removes `tokens.json`.

For the deployed test stack, run it with the same `DATABASE_URL` and
`FIREBASE_WEB_API_KEY` exported and `--firebase-project clauseguard-512316`,
and delete the Cloud Armor rule (section 5g).
