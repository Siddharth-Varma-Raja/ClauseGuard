<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="Design/clauseguard-logo-readme-dark.png">
    <img src="Design/clauseguard-logo-readme.png" alt="ClauseGuard: Irish Tenancy Validation" width="460">
  </picture>
</p>

<p align="center">
  <b>Understand your lease before you sign: rule-based, plain-English checks of Irish residential leases.</b><br>
  <i>Technological University Dublin, School of Computer Science. MSc in Computing, Team Project (Group 3).</i>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Status-Final_submission-1B7A6E" alt="Status: final submission">
  <img src="https://img.shields.io/badge/Project-Educational-0E3B37" alt="Educational project">
  <img src="https://img.shields.io/badge/API-Google_Cloud-4285F4" alt="API on Google Cloud">
  <img src="https://img.shields.io/badge/Front_end-Vercel-000000" alt="Front end on Vercel">
  <a href="LICENSE.md"><img src="https://img.shields.io/badge/Licence-All_rights_reserved-8A948F" alt="Licence: all rights reserved"></a>
</p>

<p align="center">
  Live site: <a href="https://www.clauseguard.ie"><b>www.clauseguard.ie</b></a> · API: <code>https://api.clauseguard.ie</code>
</p>

ClauseGuard is a privacy-preserving web application for tenants in Ireland. A tenant uploads a lease (PDF or photo). The system reads it, checks that it is a lease, removes personal data, splits it into clauses, gives each clause a topic, and checks it against written rules based on Irish tenancy law and Residential Tenancies Board (RTB) guidance. For every flagged clause it explains in plain English what the clause means, why it was flagged, what the tenant can do next, and which legal source the check is based on. It also checks landlord notices (termination, rent increase, entry), keeps a timeline of tenancy dates, lets the tenant ask questions about their own lease, and learns from tenant corrections that an admin has approved.

> **Disclaimer.** ClauseGuard is an educational project and does not give legal advice. It checks leases against published RTB guidance and Irish tenancy law as we understand them, and it may be wrong or out of date. For advice about your own situation, contact the RTB, Threshold or a solicitor. ClauseGuard is not endorsed by the RTB.

---

## Table of contents

1. [Why ClauseGuard](#why-clauseguard)
2. [Features](#features)
3. [How it works](#how-it-works)
4. [Architecture](#architecture)
5. [Tech stack](#tech-stack)
6. [Repository structure](#repository-structure)
7. [Getting started](#getting-started)
8. [API overview](#api-overview)
9. [Rule engine](#rule-engine)
10. [Clause classifier and self-learning](#clause-classifier-and-self-learning)
11. [Legal source register](#legal-source-register)
12. [Data and privacy](#data-and-privacy)
13. [Testing](#testing)
14. [Evaluation](#evaluation)
15. [Deployment](#deployment)
16. [Known limitations](#known-limitations)
17. [Documentation](#documentation)
18. [Team and roles](#team-and-roles)
19. [Project management and contributing](#project-management-and-contributing)
20. [Licence](#licence)

---

## Why ClauseGuard

Renting is the main form of housing for a large and growing share of people in Ireland, but a lease is written in legal language and is usually signed under time pressure. Clauses that conflict with tenancy law or RTB guidance, such as a deposit of three months' rent, a rent review every six months or an entry clause with no notice, often pass unnoticed. The law also changed twice in 2026, so the rule that applies depends on dates.

Our target users are tenants who are least able to check a lease: students (including international students), recent arrivals to Ireland, people with little time, and older tenants and tenants with disabilities. Advice services such as Threshold are a secondary user group. The test of the product is whether an ordinary person with no legal background understands the output.

---

## Features

| Area | What it does |
|---|---|
| Accounts | Firebase Authentication: register, sign in (email and password, or Google), reset password. After registering, the user is sent to the sign-in page with their email filled in. The back end verifies the ID token on every request. |
| Upload | PDF and image upload; size (25 MB) and file type are checked from the file bytes. A lease checker rejects documents that are not residential leases. Progress is streamed to the browser step by step, with a time estimate. |
| Text extraction | The PDF text layer is read first (pypdf). Only pages with little or no text (scans, photos) are sent to Google Document AI OCR, in parallel. A typical text PDF takes under 2 s instead of up to 120 s. |
| Personal-data redaction | Google Cloud DLP removes names, addresses, PPS numbers, IBANs, phone numbers and emails before anything is stored. Redaction fails closed. |
| Clause analysis | The lease is split into clauses, each clause gets a topic from the classifier, and the rule engine returns a verdict, reason, next steps and citation. |
| Review workspace | Verdict banner, red/amber/green/grey counts, page-by-page lease view with highlighted clauses, explanation panel, mark-as-reviewed, plain or detailed explanations, report page and PDF download. |
| Action list | A prioritised list of what the tenant should do next, built from the flagged clauses. |
| Lease versions | Upload a new version of the same lease and compare it with the earlier one. |
| Lease chat | Ask a question about a clause or the whole lease. Answers use Gemini on Vertex AI, from redacted text or saved results only. Limited to 3 questions per user per day. |
| Landlord email | Draft a polite email to the landlord about the flagged clauses. |
| Corrections | "Topic or risk wrong?" on every clause. A tenant can suggest a different topic, a different risk level, or both. Approved topic corrections train the next model version. |
| Notice checker | Termination, rent-increase and entry notices, with checks, key dates and next steps. |
| Timeline | Rent dates and deadlines, with calendar export. |
| Settings and data rights | Simple or detailed explanations, GDPR data export, delete all data, delete account. |
| Guided tours and mobile | Page tours and a first-visit tour; every page has a mobile layout. |
| Admin console | For admin users: review corrections, start a retraining run and watch its progress, compare model versions, and make a version current. |
| Public pages | Landing, about, contact, privacy, terms. A sample lease lets visitors try the review without uploading anything. |

---

## How it works

```
Upload (PDF / image)
   -> check size and type (from the file bytes)
   -> extract text: PDF text layer first; Document AI OCR only for scanned pages and photos
      (scanned pages are sent to Document AI inline; only PDFs pypdf cannot open go through
       a staging bucket, deleted straight away and backed by a 1-day auto-delete rule)
   -> lease check: is this a residential lease? (template diff engine)
   -> redact personal data with Cloud DLP
   -> store redacted text in Cloud Storage; SHA-256 hash and results in MySQL
   -> split into clauses -> classify topic (current trained model; keyword baseline as fallback)
   -> rule engine: verdict + reason + citation, or "needs review" when unsure
   -> review workspace: verdict, colour-coded clauses, plain-English explanation, sources, action list
```

Design principles:

- **Deterministic first, AI second.** Anything with a number or date threshold (deposit, notice period, rent review, rent cap) is a written rule with a source, so the answer is repeatable and explainable. Machine learning only decides what a clause is about; language models help with wording and questions. Verdicts always come from the rules.
- **Honest uncertainty.** "Needs review" is a normal outcome. Clauses that have not been assessed are grey, never green.
- **Law versus guidance.** A clause that breaks the law is shown differently from one that goes against RTB advice, in words as well as colour.
- **Point-in-time law.** Rules carry the tenancy dates they apply to; an unknown date gives "needs review".
- **Privacy by design.** Redact before storing, never store the original file, send only the relevant redacted text to the language model, and fail closed if redaction cannot run.
- **Plain English for non-lawyers.** Reason and next step first; legal sources available but not in the way.

---

## Architecture

The front end runs on **Vercel**. The API and all data run on **Google Cloud** in `europe-west1` (project `clauseguard-512316`), after the back end was migrated from Render and AWS S3 in November 2026.

```
Browser ──> Vercel (Next.js, www.clauseguard.ie)
   │
   ├──> Firebase Authentication (project clauseguard-d6e96) ──> ID token
   │
   └──> api.clauseguard.ie
           │
   Global External Application Load Balancer (HTTPS, managed certificate)
           + Cloud Armor (300 requests/min per IP; OWASP rules in preview)
           │  serverless NEG
   Cloud Run "clauseguard-api" (FastAPI, europe-west1, 0-5 instances, 2 workers each)
      │            │               │              │            │             │
  Cloud SQL    Cloud Storage   Document AI    Cloud DLP    Vertex AI    Secret Manager
  (MySQL 8)    (redacted text, (OCR, eu)      (redaction)  (Gemini)     (DB passwords)
               model files)

   Cloud Run Jobs (same image): clauseguard-migrate (Alembic), clauseguard-retrain (classifier)
```

Cloud Run accepts traffic only from the load balancer. Firebase Authentication lives in a separate Firebase project (`clauseguard-d6e96`) from the Google Cloud resources (`clauseguard-512316`).

---

## Tech stack

| Layer | Technology |
|---|---|
| Front end | Next.js 16, React 19, TypeScript 5, Tailwind CSS 4, lucide-react, `@react-pdf/renderer`, `pdf-lib` |
| Front-end hosting | Vercel (deploys `main` automatically) |
| Identity | Firebase Authentication (web SDK and Admin SDK) |
| API | Python 3.11, FastAPI, Pydantic 2, Uvicorn |
| Database | MySQL 8 on Cloud SQL, SQLAlchemy 2 (async, aiomysql), Alembic migrations (12) |
| Documents | pypdf (text layer), Google Document AI (OCR), Pillow, python-docx, python-magic |
| Privacy | Google Cloud DLP |
| Analysis | Own rule engine (PyYAML), clause splitter, topic classifier (scikit-learn, joblib) with keyword fallback |
| Language model | Gemini on Vertex AI (`google-genai`) for lease chat, clause questions and landlord emails |
| Storage | Google Cloud Storage (redacted text, model files, private training data) |
| Operations | Docker, Cloud Run (service and jobs), Cloud Build, Artifact Registry, Secret Manager, External Application Load Balancer, Cloud Armor, Cloud Monitoring, slowapi (rate limits), structlog |
| Load testing | Locust |

---

## Repository structure

```
ClauseGuard/
├── Development/
│   ├── frontend/                # Next.js app (deployed on Vercel; apphosting.yaml is an unused alternative)
│   └── backend/                 # FastAPI app
│       ├── app/                 # API routers, services, models, schemas, jobs (migrate, retrain), middleware
│       ├── alembic/             # database migrations
│       ├── document_checker/    # lease validator and template diff engine
│       ├── rules_engine/        # YAML rules, engine, extraction, tests
│       ├── language_stream/     # clause splitter, classifier, feedback, retraining, labelling tool
│       ├── loadtests/           # Locust scripts and fixtures
│       ├── tests/               # pytest suite
│       ├── audit_ledger/, platform_gateway/, timeline/   # placeholders (.gitkeep only)
│       ├── API_DOCUMENTATION.md
│       └── Dockerfile
├── docs/                        # API and integration, database schema, deployment guides, load balancer plan
├── infra/gcp/                   # setup_load_balancer.sh (all deploy steps), deploy.env.example
├── Documentation/               # legal source register, presentations, project plan, requirements
├── Design/                      # UX/UI designs and README logo (same CG mark as frontend/public/logo.svg)
├── Evaluation/load-tests/       # load test method, results, Locust reports and Cloud Monitoring metrics
├── Research/                    # research papers
├── Project_Management/          # meeting logs, retrospectives
└── Submissions/                 # interim, user evaluation and final submissions
```

---

## Getting started

### Prerequisites

- Git, Python 3.11, Node.js (current LTS), MySQL 8
- libmagic (for file type detection)
- A Firebase project with Authentication enabled, and a service account key for local development
- For the full upload pipeline: a Google Cloud project with Document AI (an OCR processor), Cloud DLP, a Cloud Storage bucket and Vertex AI enabled

### Back end

```bash
git clone https://github.com/Siddharth-Varma-Raja/ClauseGuard.git
cd ClauseGuard/Development/backend

python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                 # then fill in the values (never commit .env)
alembic upgrade head

uvicorn app.main:app --reload --port 8081
```

Swagger is served at `http://localhost:8081/docs` and a health check at `/health`.

Main environment variables (see `.env.example` for the full list):

| Variable | Purpose |
|---|---|
| `DATABASE_URL`, `DATABASE_URL_SYNC` | Async MySQL URL (`mysql+aiomysql://...`) and the sync URL used by Alembic and the jobs (`mysql+pymysql://...`) |
| `ALLOWED_ORIGINS` | Comma-separated front-end origins allowed by CORS |
| `FIREBASE_CREDENTIALS_JSON` | Path to a service account file for local use. Leave empty on a cloud host to use the host's service account. |
| `FIREBASE_PROJECT_ID`, `FIREBASE_WEB_API_KEY` | Firebase project and web API key |
| `GCP_PROJECT_ID`, `GCP_LOCATION` | Google Cloud project; Document AI location (`eu` or `us`, not a region name) |
| `DOC_AI_PROCESSOR_ID` | Document AI OCR processor |
| `GCS_BUCKET_NAME` | Bucket for redacted lease text (default `clauseguard-leases-prod`) |
| `VERTEX_LOCATION` | Vertex AI location for Gemini (default `global`). Gemini uses the service account; there is no API key. |
| `CLAUSE_MODEL_PATH`, `MODEL_ROOT` | Fallback classifier file, and the folder that holds retrained versions |
| `RETRAIN_JOB_NAME` | Full name of the retraining Cloud Run Job, so the admin console can start it |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to a Google credentials file for local use |
| `RATE_LIMIT_API`, `RATE_LIMIT_AUTH` | Rate limits (defaults `60/minute` and `10/minute`) |
| `TRUSTED_PROXY_COUNT` | Proxies in front of the app that append to `X-Forwarded-For` (0 locally, 1 behind the load balancer) |
| `RUN_MIGRATIONS` | Run `alembic upgrade head` when the container starts (default on; `false` in production, where the migrate job does it) |
| `ENABLE_DEV_TOKEN` | Local development only. Mounts `/api/dev/*`, which returns login tokens with no authentication. **Never set in production.** |

The `.env.example` file still lists the old AWS variables. They are left over from before the migration and the app does not use them.

### Front end

```bash
cd ClauseGuard/Development/frontend
npm install
npm run dev          # http://localhost:3000
```

Create `Development/frontend/.env.local` with `NEXT_PUBLIC_API_URL` (for example `http://localhost:8081/api`) and the Firebase web settings (`NEXT_PUBLIC_FIREBASE_API_KEY`, `..._AUTH_DOMAIN`, `..._PROJECT_ID`, `..._STORAGE_BUCKET`, `..._MESSAGING_SENDER_ID`, `..._APP_ID`). `NEXT_PUBLIC_` values are public and are baked in at build time, so never put secrets in them. Restart `npm run dev` after changing them.

Other scripts: `npm run build` (type-checks all routes), `npm run start`, `npm run lint`.

> To try the analysis logic without Firebase, MySQL or Google Cloud, run the rule engine tests. The analysis step takes plain text, so it needs none of those services.

---

## API overview

Product endpoints sit under `/api` and need a Firebase ID token (`Authorization: Bearer <token>`), except the public health check. Every query is filtered by the signed-in user, so a user cannot read another user's data (a request for someone else's report returns 404). The complete reference is in `Development/backend/API_DOCUMENTATION.md` and `docs/API_DOCUMENTATION_AND_INTEGRATION.md`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Create the profile linked to the Firebase user |
| POST | `/api/auth/logout`, `/api/auth/forgot-password` | Revoke tokens; send a password-reset email |
| GET, POST | `/api/analyses` | List analyses; upload a lease and analyse it |
| GET | `/api/analyses/{id}` | Full clause-by-clause review |
| PATCH | `/api/analyses/{id}/clauses/{clause_id}` | Mark a clause as reviewed |
| POST | `/api/analyses/{analysis_id}/questions` | Ask a question about the lease (3 per day) |
| GET | `/api/topics` | List clause topics |
| POST | `/api/analyses/{analysis_id}/clauses/{clause_id}/topic-correction` | Suggest a different topic and/or risk level |
| DELETE | `/api/analyses` | Delete all analyses and purge stored files |
| GET, POST | `/api/notices`, `/api/notices/{id}` | List, run and read notice checks |
| GET, POST, PATCH, DELETE | `/api/events`, `/api/events/{id}` | Timeline events |
| GET, PATCH | `/api/me/preferences` | Explanation detail and reminders |
| GET, DELETE | `/api/me`, `/api/me/gdpr-export` | Profile; delete account and all data; GDPR export |

Admin endpoints (admin users only), under `/api/admin`:

| Method | Path | Purpose |
|---|---|---|
| GET, PATCH | `/corrections`, `/corrections/{id}` | List and approve or reject corrections |
| GET | `/model`, `/model/versions` | Current classifier and all versions with their scores |
| POST | `/retrain` | Queue a retraining run and start the Cloud Run Job |
| GET | `/retrain/latest` | Progress of the latest run |
| POST | `/retrain/{run_id}/deploy` | Make a trained version current (only if it passes the score gate) |

Controls: explicit CORS allow-list, file type read from the bytes, upload size limit, application rate limits, Cloud Armor rate limiting (300 requests per minute per IP) in front of the API, a daily limit on lease chat questions, an audit log for account events, UUID primary keys, and earlier AI replies sent by the browser are dropped to block prompt injection. The development token route is only mounted when `ENABLE_DEV_TOKEN=true`, and a test checks that it is off by default.

---

## Rule engine

The rule engine (`Development/backend/rules_engine/`) checks one clause, given its topic, the classifier's confidence and optional lease facts (monthly rent, tenancy start date, tenancy length). It returns a verdict, the rule that fired, whether the rule is law or guidance, a plain-English explanation with the extracted numbers filled in, next steps, a citation and the law version.

Rules are data, not code. They live in `rules/rules.yaml`, so people who do not program, including a solicitor, can read and review them. There are **23 rules**: deposits (DEP-001 to 003), termination (TERM-001 to 003), entry and inspections (ENTRY-001, INSP-001), rent (RENT-001, RENT-002), eviction, repairs, utilities, fees, advance rent, retaliation, sale of the property, lock-out, discrimination and others. For each clause the engine keeps the most severe result.

| Verdict | Basis | Colour | Meaning shown to the tenant |
|---|---|---|---|
| `breaks_law` | law | Red | The clause is not allowed. |
| `against_guidance` | guidance | Amber | The RTB advises against it, but it is not a legal rule. |
| `needs_review` | any | Grey | We are not sure. No guess is made. |
| `looks_fine` | any | Green | Within the limit we checked. |

The engine answers `needs_review` when the classifier's confidence is below 0.6, a number cannot be extracted, no verified rule covers the topic, or a date-bound rule has no tenancy start date.

**Worked example.** Clause 4 of the sample lease asks for "a security deposit equivalent to three (3) months' Rent, being the sum of … €5,550". Rule DEP-001 (`deposit_max_months`, limit 1) extracts the deposit and the monthly rent (€1,850), finds 3 months and flags the clause, with the next step "Ask the landlord to reduce the deposit to one month's rent before you sign" and the source *RTB: Security deposits*.

**All 23 rules are currently `draft`.** Each rule is `draft` or `verified`. Draft rules are ignored unless the engine runs with `include_drafts=True`, and results from them are labelled as draft. To add or change a rule: copy an entry and keep it as `draft`; cite the Act section and RTB page; have someone **other than the author** write test cases in `tests/cases.yaml` from the law; have a reviewer check the rule against the statute and fill in `verified_on` and `verified_by`; then run `pytest`. See `rules_engine/README.md` for the full contract.

---

## Clause classifier and self-learning

`language_stream/` turns lease text into clauses and gives each clause one of nine topics: `deposit`, `notice_period`, `rent_review`, `termination`, `repairs`, `access`, `fees`, `waiver`, `other`.

- **Clause splitter** (`split.py`) divides the lease into clauses, recognising numbering styles and dropping signature blocks.
- **Classifier** (`train_tfidf.py`): a hybrid of TF-IDF features (single words and two-word phrases) and keyword-count features (trigger words per topic, capped at 3), feeding class-balanced logistic regression. It outputs a probability for each topic; the highest is the topic and its confidence.
- **Current results:** trained on **1,023 labelled clauses from 13 leases**. Tested leave-one-lease-out (train on 12 leases, test on the 13th, repeat for each), it scores **0.51 macro-F1 against 0.47 for the keyword baseline**.
- **Classifier loader** (`classifier.py`) picks the model in this order: the current version named by the database pointer (its SHA-256 is checked before loading), then the fallback model shipped with the deployment, then the keyword baseline, so the site keeps working whatever happens. The pointer is checked every 5 minutes (`MODEL_CHECK_SECONDS`), so a newly made-current model goes live without a redeploy.
- **Action list** (`action_list.py`) turns flagged clauses into a prioritised to-do list.

### Human-in-the-loop self-learning

```
Tenant: "Topic or risk wrong?"  ->  saved as pending
Admin: approve or reject        ->  only approved corrections with a topic are used for training
Admin: Retrain                  ->  Cloud Run Job "clauseguard-retrain" (own service account)
   1. read labelled clauses (gs://clauseguard-training-data) + approved corrections
   2. refit a new model from scratch; topics with fewer than 5 examples are left out
   3. score new and current model the same way (leave-one-lease-out macro-F1)
   4. save once, create-only, to gs://clauseguard-models/retrained/<version>/
Score gate                      ->  at least 0.47, and no more than 0.01 below the current model
Admin: Make current             ->  pointer row in MySQL; servers load it within 5 minutes
```

The first live run was on 13 December 2026: one approved correction produced **v3 in 2 min 49 s**, scoring 0.506 against 0.507 for v2, inside the safety margin. A suggested risk level is kept for the admin to read when reviewing rules, but is not used for training, because risk comes from the rules.

### Experiments

Irish LegalBERT (Legal-BERT pre-trained on about 500 Irish Acts), BERT and Legal-BERT baselines. Domain pre-training lowered perplexity on Irish legal text from 2.38 to 1.91 but did not help with lease wording, and with the first 152 labelled clauses no transformer beat always answering "other". This is why we chose a small-data model and built the correction loop. Accuracy is misleading when "other" dominates, so macro-F1, per-class precision and recall, and the false-green rate are the metrics that matter.

Joblib model files are Python pickles. Only load files the team made itself.

---

## Legal source register

`Documentation/Notes/ClauseGuard_RTB_Legal_Source_Register_v2_2026-10-09.xlsx` is the team's knowledge base in human-readable form (v2, 9 October 2026): a legislation register (18 Acts and instruments), a provision register (27 clause-relevant provisions), an RTB compliance check (12 checks), a point-in-time map (11 rule areas), a change log and maintenance notes. Provisions are checked against the RTB's own published guidance, not only law-firm commentary. At the last count 23 of 27 provisions were RTB-verified and 4 were open or partial. A solicitor review has not been held.

The two 2026 dates the engine branches on:

- **1 March 2026:** the Residential Tenancies (Miscellaneous Provisions) Act 2026 replaced Rent Pressure Zones with a national rent cap (the lower of 2% or CPI, once a year, for all tenancies) and introduced the Tenancy of Minimum Duration for tenancies that start on or after this date.
- **14 September 2026:** new rules on serving notices, copying notices to the RTB within 7 days, and dispute deadlines. These depend on the date the notice was served.

---

## Data and privacy

Real lease documents, labelled clause data and trained model weights are **never committed to this repository**.

| Data | Where | Handling |
|---|---|---|
| Original uploaded file | Memory; Document AI staging bucket (rarely, briefly) | Never stored. Scanned pages are sent to Document AI inline in the request. Only a PDF that pypdf cannot open goes through the staging bucket for batch OCR; the app deletes it straight away, and a 1-day lifecycle rule removes anything left by a crash. |
| Raw (unredacted) text | Memory only | Exists only during the request. |
| SHA-256 hash, file name, size, type | MySQL | Tamper-evident fingerprint and metadata; deleted with the account. |
| Redacted lease text | Cloud Storage (`europe-west1`) | Per-user key; deleted by "delete all" and account deletion. |
| Clause review results | MySQL | Clause text (from redacted text), verdict, explanation, sources; cascade-deleted. |
| Corrections | MySQL | Redacted clause text with the suggested topic or risk; deleted with the lease or the account. |
| Labelled training clauses | Private bucket `clauseguard-training-data` | Only the retraining job's service account can read it. |
| Lease chat | Gemini on Vertex AI | Only the relevant redacted text or saved results, the question and the conversation so far are sent; never the lease file. |
| Account and audit log | Firebase and MySQL | Email, display name, consent time; audit events with IP address. |

Redaction fails closed: if it cannot run, the upload is stopped instead of stored unredacted. Logs record counts and error types, never clause text. Redaction quality must be checked before real users are invited at scale, and ethics approval and a short Data Protection Impact Assessment are needed before real leases are used for a labelled test set.

**Licences of third-party material.** Datasets and templates keep their own licences: LEDGAR (contract provisions), the text of the Irish Acts, and the DSBA specimen tenancy form, which is copyrighted. Do not copy their text into documentation or slides.

**Keep data and weights out of Git.** Check that `.gitignore` covers `*.jsonl`, `language_stream/data/`, `language_stream/models/`, `*.safetensors`, `*.pt` and `*.bin`.

---

## Testing

```bash
cd Development/backend
pytest
```

The suite has **26 test files and about 249 tests**, including 36 rule-engine cases written from the law rather than from the rules. They run on in-memory SQLite with Google services faked, so they need no credentials and finish in seconds. They cover the rule engine, clause splitting and amount extraction, lease dates, the extractor and upload stream, the analysis service and persistence, query reduction and owner isolation, the classifier loader and model pointer, the retraining job and admin routes, topic feedback, lease chat, email generation, the action list, and a check that the dev token route is off by default.

Current state on `main`: **245 pass and 4 fail**. The 4 failures are in `tests/test_lease_chat_endpoint.py` and are a known issue.

There is no continuous-integration pipeline (`.github/` does not exist), and the front end has no automated tests. It is checked with `npm run build` (type check) and `npm run lint`.

---

## Evaluation

### User evaluation (November 2026)

Four methods, all using the built-in sample lease so answers could be checked against a known key: a cognitive walkthrough by the team, an expert review against Nielsen's 10 heuristics, an in-person usability test (4 participants, 7 tasks, think-aloud) and an online survey of 25 people on the live site (13 had never signed an Irish lease).

| Result | Value |
|---|---|
| Task attempts completed without help | 21 of 28 (75%) |
| Participants who correctly decided not to sign the sample lease | 4 of 4 |
| Explanations were clear | 4.6 / 5 |
| Understood why a clause was flagged | 4.2 / 5 (first-time renters 3.6, experienced 4.8) |
| Trust in the analysis | 4.1 / 5 |
| Would use ClauseGuard before their next lease | 84% |

Changes made because of it: a plain-English reason on every flagged clause, reworked email and chat features, a mobile redesign of every page, guided tours, clearer sign-up errors, and the performance fixes below. Full details are in `Submissions/User Evaluation Submissions/`.

### Load tests (6 December 2026)

Locust 2.48 against the deployed stack (Cloud Run 2 vCPU / 2 GiB, 1 to 5 instances during the tests; Cloud SQL `db-custom-1-3840`). Targets: under 1% failed requests, p95 under 500 ms for reads and under 800 ms for writes. Full details are in `Evaluation/load-tests/README.md`.

| Test | Peak users | Requests | p95 (ms) | Failed (%) | Result | First bottleneck |
|---|---|---|---|---|---|---|
| Smoke | 2 | | 190 | 0 | Pass | None |
| Load (22 min) | 500 | 195,157 | 470 | 0 | Fail | Cloud SQL CPU about 80%; one read endpoint at p95 550 ms |
| Stress (100 to 500) | 500 | 100,795 | 530 | 0.05 | Fail | Cloud SQL CPU 30% to 82% |
| Spike (50 to 500 in 10 s) | 500 | | 710 | 0 | Fail | Scale-out from 1 to 5 instances took about 1 minute |
| Soak (66 min) | 250 | | 250 | 0 | Pass | None; memory flat at 13% |

The API served 500 concurrent users with no failed requests and a p95 of 470 ms. The first limit is Cloud SQL CPU on the 1-vCPU instance (estimated saturation at 550 to 600 users). Fixed after testing:

| Problem | Fix | Before | After |
|---|---|---|---|
| Lease chat answer, median | Async Gemini client, shorter answers | 22 s | 2.9 s |
| 50 uploads at once, median | Two Uvicorn processes per instance | 11.8 s | 4.6 s |
| API p95 under load | Query fixes found with Cloud SQL Query Insights | 430 ms | 220 ms |

The 49 stress-test failures were 404s caused by the test itself (upload users shared accounts and deleted analyses others were reading).

---

## Deployment

Full steps are in `docs/NEW_DEPLOYMENT_GUIDE.md` (Google Cloud), with the load balancer design in `docs/LOAD_BALANCER_AND_CACHE_PLAN.md`. The older `docs/DEPLOYMENT_GUIDE.md` (Render and AWS) is kept for reference only and is out of date.

- **Release flow:** feature branch -> pull request into `Stage` -> test -> backup branch `main-backup-DD-MM-YYYY` -> pull request `Stage` into `main` -> deploy.
- **Back end:** Docker image (Python 3.11-slim) on **Cloud Run** `clauseguard-api` in `europe-west1`: 2 vCPU, 2 GiB, up to 10 requests per instance, 0 to 5 instances, 2 Uvicorn workers. Deployed from a clean checkout of `main` with `infra/gcp/setup_load_balancer.sh`, using settings from `infra/gcp/deploy.env`: `STEP=build`, then `STEP=migrate` if there is a new migration, then `STEP=service`. Never change environment variables by hand with `--set-env-vars`.
- **Jobs:** `clauseguard-migrate` runs Alembic migrations, and `clauseguard-retrain` trains new classifier versions (`STEP=retrain` updates it). Both use the same image as the API. In production `RUN_MIGRATIONS=false`, so the service itself never migrates.
- **Edge:** Global External Application Load Balancer with a managed certificate, HTTP-to-HTTPS redirect and **Cloud Armor** (`STEP=lb`, `STEP=armor`). `TRUSTED_PROXY_COUNT=1` makes the app read the client IP correctly behind it.
- **Database:** Cloud SQL for MySQL, `clauseguard-db` (1 vCPU, 3.75 GB).
- **Storage:** `clauseguard-leases-prod` (redacted text), `clauseguard-models` (classifier versions, mounted read-only into the API), `clauseguard-training-data` (private labelled data), and Document AI staging buckets with a 1-day auto-delete.
- **Secrets:** Secret Manager. Each service account has only the roles it needs; the retraining job has its own.
- **Front end:** **Vercel**, which builds and deploys every merge to `main`. `apphosting.yaml` (Firebase App Hosting) is kept as an alternative but is not used for the live site.
- **Domains:** `www.clauseguard.ie` and `clauseguard.ie` (site, Vercel), `api.clauseguard.ie` (API, load balancer).
- **Demo days:** set Cloud Run's minimum instances to 1 to avoid cold starts, and back to 0 afterwards.

After deploying, check: the health endpoint, error logs, that all environment variables are present, CORS from the front-end origin, migrations applied, a test upload and a non-lease rejection, the notice checker, a lease chat question, deleting an analysis (its stored file should be gone), and the sign-in flow.

---

## Known limitations

- **All 23 rules are draft.** No rule has been verified by a second person against the statute, and no solicitor has reviewed them, so results are shown as draft. Some register items (for example the deposit protection scheme) are open and deliberately not encoded.
- **Grey clauses and the summary.** Clauses the engine could not assess are counted as neither red nor amber, so a lease with many grey clauses can show "Low Risk".
- **Rule coverage.** There are no rules yet for key, administration, early-termination or daily late fees, FEE-001's pattern is narrow, and licence agreements are not told apart from leases.
- **Classifier.** 0.51 macro-F1 on unseen leases is a modest gain over keywords; more labelled clauses with a second annotator are needed. One label can cover several topics when a clause is long.
- **Redaction** can over-redact (for example role words) or miss unusual patterns, and has not been measured on a labelled personal-data test set.
- **Lease chat** is limited to 3 questions per user per day, does not yet answer from retrieved legal text, and is not a substitute for advice.
- **Load.** The 1-vCPU Cloud SQL instance is the first limit at about 500 users, and scale-out under a sudden spike takes about a minute.
- **Upload flow.** An upload cannot be cancelled or run in the background.
- **Testing.** No CI, no automated front-end tests, 4 failing lease-chat endpoint tests, and front-end lint reports 54 errors and 25 warnings.
- **Housekeeping.** `.env.example` still lists the removed AWS variables; the `/verify-email` page is still in the code but nothing links to it; the `audit_ledger`, `platform_gateway` and `timeline` folders are empty placeholders.
- **Scope.** Residential leases in Ireland only. Wording must be checked against the law again whenever it changes.

---

## Documentation

| Document | Where |
|---|---|
| Interim report and presentation | `Submissions/Interim Submissions/` |
| User evaluation report and presentation | `Submissions/User Evaluation Submissions/` |
| Final report and presentation | `Submissions/` (final submission) |
| Load testing: method and results | `Evaluation/load-tests/README.md` |
| Legal source register | `Documentation/Notes/` |
| Requirements specification and project plan | `Documentation/Requirements_Specification/`, `Documentation/Project_Plan/` |
| API reference | `Development/backend/API_DOCUMENTATION.md`, `docs/API_DOCUMENTATION_AND_INTEGRATION.md` |
| Database schema | `docs/DATABASE_SCHEMA.md` |
| Rule engine contract | `Development/backend/rules_engine/README.md` |
| Meeting logs and retrospectives | `Project_Management/` |
| UX/UI designs, personas, prototypes | `Design/UX_UI_Designs/` |

---

## Team and roles

| Member | Role | Focus |
|---|---|---|
| Siddharth Varma Raja | Project manager, legal research lead, cloud and back end | Sprint board, repository and meeting logs, lease validator and template diff engine, redaction, Google Cloud migration and deployment, cost, integration |
| Prasad Nitin Pansare | System architect and back-end engineer | System architecture, FastAPI service, Firebase authentication, database models and migrations, upload and OCR pipeline, Google Cloud migration, load balancer, load testing and performance, retraining infrastructure, API documentation |
| Shubham Tatyasaheb Patil | NLP and machine-learning engineer | Clause splitting and classification, labelling tool, model experiments, self-learning model and retraining, chatbot, rule engine |
| Kameshwara Karthik Ayyalasomayajula | Front-end and UX developer | Personas, prototypes and wireframes, Next.js front end, mobile design |
| Jude Fernandes | Front end, UI/UX, QA and evaluation lead | Personas and user flows, front-end development, testing, user evaluation |

Mentor: **Brendan**.

---

## Project management and contributing

- **Process:** Scrum over twelve teaching weeks (21 September to 13 December 2026), with a weekly class presentation, a mentor meeting and a written retrospective each week. Every team and mentor meeting is logged in `Project_Management/Meetings/`, and retrospectives are in `Project_Management/Retrospectives/`.
- **Branching:** work on a feature branch and open a pull request into `Stage`. `Stage` is merged into `main` after testing, with a `main-backup-DD-MM-YYYY` branch taken first. Pull the latest `Stage` often.
- **Reviews:** a pull request needs a reviewer other than its author. Rule changes also need a separate legal-source check (see [Rule engine](#rule-engine)).
- **Conventions:** keep commits small with clear messages; never commit secrets, real leases, labelled data or model weights; keep this README current when the stack, structure or setup steps change.
- **Decisions:** consensus first; otherwise the role owner decides within their area; cross-cutting decisions by majority. On legal-content disputes, whoever completed the RTB cross-check for that item decides.

---

## Licence

**All rights reserved.** Copyright © 2026 ClauseGuard Group 3. The code is public so that it can be assessed and read, but it may not be copied, reused, deployed or distributed without written permission from the team. See [LICENSE.md](LICENSE.md) for the full terms. Third-party libraries and materials keep their own licences. ClauseGuard is an academic group project and is **not** endorsed by the Residential Tenancies Board.
