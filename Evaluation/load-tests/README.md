# API load test results

The ClauseGuard API handled 500 concurrent users with no failed requests and a 95th-percentile response time of 470 ms. The first limit is Cloud SQL CPU, at about 80% with 500 users.

All tests ran on 2026-12-06 with Locust 2.48, against the deployed test stack (`api.clauseguard.ie`, Google Cloud project `clauseguard-512316`). The test plan, scripts and traffic mix are in [`Development/backend/loadtests/`](../../Development/backend/loadtests/README.md).

## Test stack

| Part | Setting |
| --- | --- |
| Cloud Run `clauseguard-api` (europe-west1) | 2 vCPU, 2 GiB, 10 requests per instance, 1 to 5 instances |
| Cloud SQL `clauseguard-db` | MySQL, 1 vCPU, 3.75 GB (db-custom-1-3840) |
| Edge | Load balancer with Cloud Armor; the load generator's IP was exempt from the 300 requests/min rate limit during the tests |
| Backend revision | `clauseguard-api-00009-64h`; re-tests ran on `clauseguard-api-00010-65v` (first lease chat fix) and `clauseguard-api-00011-xct` (second lease chat fix, 2 server processes per instance) |

## Results

Targets: under 1% failed requests; 95th-percentile response time under 500 ms for each read endpoint and under 800 ms for each write endpoint. Gemini calls, upload and the GDPR export are not checked against the time limits.

| Test | Peak users | Requests | Requests/s | p50 (ms) | p95 (ms) | p99 (ms) | Failed (%) | Result | First bottleneck |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Smoke | 2 | 54 | 0.9 | 97 | 190 | 339 | 0 | Pass | None |
| Load (22 min) | 500 | 195,157 | 154.9 | 180 | 470 | 740 | 0 | Fail | Cloud SQL CPU about 80%; one read endpoint at p95 550 ms |
| Stress (100 to 500) | 500 | 100,795 | 105.0 | 110 | 530 | 1,100 | 0.05 | Fail | Cloud SQL CPU 30% to 82%; three reads over 500 ms |
| Spike (50 to 500 in 10 s) | 500 | 35,225 | 82.7 | 130 | 710 | 4,300 | 0 | Fail | Scale-out from 1 to 5 instances took about 1 minute |
| Soak (66 min) | 250 | 344,497 | 87.0 | 100 | 250 | 420 | 0 | Pass | None; memory flat at 13% |
| Paid endpoints, before fix | 10 | 572 | 3.2 | 140 | 1,600 | 16,000 | 0 | Fail | Lease chat answers took 22 s and fell back |
| Paid endpoints, after fix 1 | 10 | 586 | 3.3 | 120 | 1,400 | 10,000 | 0 | Fail | Gemini answer time for broad lease questions |
| Paid endpoints, after fix 2 | 10 | 604 | 3.4 | 110 | 1,300 | 3,500 | 0 | Fail | None found; one slow request missed the target (see below) |
| Upload during stress | 2 uploaders, with 500 users | 630 | 0.6 | 1,100 | 3,800 | 4,700 | 0 | Pass | None; upload median 2.9 s |
| Concurrent upload (10 to 50) | 50 uploaders | 3,595 | 3.7 | 4,600 | 15,000 | 18,000 | 0.08 | Fail | Upload uses about 1 CPU core per instance |
| Concurrent upload, after fix | 50 uploaders | 5,737 | 6.0 | 3,000 | 9,200 | 15,000 | 0 | Fail | Cloud Run instance limit (5); listing and deleting reports wait behind uploads |

## Missed targets

- **Single-report reads at 500 users.** `GET /api/analyses/[id]` had a p95 of 550 ms (load) and 620 ms (stress). Cloud SQL CPU reached 81 to 82% while Cloud Run CPU stayed at 50 to 60%, so the 1-vCPU database is the first limit. Estimated saturation: 550 to 600 users. Not fixed.
- **Spike.** `GET /api/analyses` had a p95 of 3,000 ms while instances rose from 1 to 5. Server-side p95 stayed about 200 ms, so most of the delay was scale-out and new connections. No requests failed.
- **Lease chat. Fixed.** Two causes, fixed in turn:

  | Lease chat, 10 users | Median | p95 | Fallback answers |
  | --- | --- | --- | --- |
  | Before | 22 s | 24.6 s | 13 of 13 |
  | Fix 1: async Gemini client (PR #411) | 9.5 s | 24.5 s | 1 of 13 |
  | Fix 2: less thinking, answers under 200 words (PR #413) | 2.9 s | 4.4 s | 0 of 13 |

  Fix 1: Gemini calls queued for the worker threads that uploads also use. Fix 2: Gemini spent over 1,000 tokens thinking before answering a broad question (12 to 22 s with no other load); thinking is now low (first model) or off (backup), and answers stay under 200 words.
- **Concurrent uploads. Fixed.** Each instance ran one process, which used about 1 of its 2 cores, so CPU stayed near 50%, below the autoscale threshold. Instances now run 2 processes (PR #413):

  | Concurrent uploaders | 10 | 20 | 30 | 40 | 50 |
  | --- | --- | --- | --- | --- | --- |
  | Median upload, before (s) | 5.7 | 11.1 | 10.5 | 10.6 | 11.8 |
  | Median upload, after (s) | 3.9 | 4.0 | 4.9 | 4.7 | 4.6 |

  Uploads completed rose from 1,777 to 2,848 in the same 17 minutes, with no failures (before: 2 uploads got 503). Cloud SQL CPU peaked at 49% and memory at 26%. The run still misses the read and write targets for listing (p95 4.9 s) and deleting reports (p95 7.6 s), which share instances with 50 uploads at once; with all 5 instances busy, the next limit is the instance cap.
- **Not findings.** The 49 stress-test failures were 404s caused by the test itself (upload users shared accounts and deleted analyses others were reading). In the paid-endpoint runs, single slow requests set the p95 of small samples: `GET /api/notices` 4,300 ms (2 of 33, after fix 1), and after fix 2 `POST /api/notices` 2,900 ms (1 of 20; server median 0.03 s) and one clause question at 8.8 s (1 of 12; server median 1.2 s).

## Files

| Folder | Contents |
| --- | --- |
| `reports/` | Locust HTML report, per-endpoint statistics (`_stats.csv`) and failures (`_failures.csv`) for each run |
| `metrics/` | Per-minute Cloud Monitoring values for each run's time window, plus 2 minutes either side: Cloud Run instances, CPU, memory, server-side p95 latency, 5xx and 429 counts; Cloud SQL CPU and connections |

Times in the metrics files are UTC.
