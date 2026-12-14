# NICHE — Backend Alpha Setup & Verification

**Date:** 14 December 2026 | **Code baseline:** `2c69a74` | **Documentation baseline:** `74badd8` | **Owner:** Dev 1

This is the backend supplement for the final joint README (owned by Dev 2 with Dev 1/BA support). It does not replace the frontend README. Alpha is not final UAT acceptance.

## 1. Requirements and source

Python 3.13 (Dev 1 uses Windows/PowerShell), Git, the original BTC dataset ZIP, local disk space, and two separate terminals. Repository: https://github.com/psusuhi768-hash/Ngucoch4b. Branch: `feature/data-engine`. API Specification: `docs/api_contract.md` (v2.1). Backend uses FastAPI, Uvicorn, pandas and SQLite. `requirements.txt` is not yet pinned; final integrated dependencies must be locked and tested on a clean environment before submission. No real bank services or production credentials are needed.

For an isolated clean installation, run from the existing repository root (do not reuse the working database or virtual environment):

```powershell
git status
git fetch origin
git worktree add --detach ../NICHE_clean_alpha 74badd8
```

Use the exact agreed commit instead if validating a newer integration baseline. This worktree must not already exist. Do not reset or overwrite the Dev 2 branch. The current `scripts/smoke_backend_alpha.py` is a documentation-phase addition after `74badd8`: copy it into the clean worktree or use the later commit containing it.

The competition dataset is intentionally ignored by Git. From the existing project root, copy the original, unchanged dataset to the new worktree:

```powershell
New-Item -ItemType Directory -Force ../NICHE_clean_alpha/data | Out-Null
Copy-Item -Recurse ./data/ai-merchant-revenue-assurance ../NICHE_clean_alpha/data/
Set-Location ../NICHE_clean_alpha
Test-Path data/ai-merchant-revenue-assurance/data/revenue_assurance.sqlite
Test-Path data/ai-merchant-revenue-assurance/practice_set/practice_t2_payouts.csv
```

Both checks must be `True`. Alternatively extract the original dataset ZIP into `data/`, retaining the `ai-merchant-revenue-assurance` folder. Do not commit raw dataset files. Dataset access is read-only and separate from the mutable application database.

## 2. Install dependencies

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

The Python version should be 3.13.x for the current tested setup. A new environment requires package installation access or a verified local wheel cache. Do not run `pip freeze > requirements.txt` on a general-purpose environment. Resolve and pin compatible dependency versions jointly with Dev 2 after integration. Existing Starlette/httpx deprecation warning is tracked; it does not indicate a failed assertion.

## 3. Initialize disposable demo state

From the project root:

```powershell
.\.venv\Scripts\python.exe -m api.demo_sessions
.\.venv\Scripts\python.exe -m api.governance
.\.venv\Scripts\python.exe -m api.consent
```

Expected: local session file generated (or existing file retained), governance tables ready, consent and RM setup ready. The application database is `database/app_state.sqlite`; session file is `.env.niche_sessions.json`. Initialization is additive for this baseline. Do not delete existing demo state or rotate tokens without agreement. A fresh worktree avoids contaminating existing approvals/consents. Sessions expire after seven days; if expired, stop the server and rotate the disposable file only with team agreement. Demo identity records are synthetic, not production identity verification.

| User | Scope | Role |
|---|---|---|
| USR-001 | MCH-018 | Accountant |
| USR-002 | MCH-018 | Owner |
| USR-003 | MCH-018 | Independent Owner |
| USR-004 | MCH-011 | Accountant |
| USR-005 | MCH-011 | Owner |
| USR-006 | MCH-011 | Independent Owner |
| USR-RM-001 | Consent-gated diagnostics | RM |

Never commit or share tokens, `.env`, application DB/backup, raw buyer data, or API keys. Check staged filenames before committing. The backend baseline `.gitignore` ignores `.env.*` but not the exact `.env` filename; add `.env` explicitly before anyone creates a local `.env` in a combined worktree. Keep tokens out of browser JavaScript, console screenshots and recordings.

## 4. Start Backend

Terminal A (leave running):

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.read_api:app --host 127.0.0.1 --port 8000 --no-access-log
```

Terminal B (same root):

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Expected `status=ok`, `contract_version=2.0`. The HTTP prefix is `/api/v1`; v2.1 is the specification revision. Runtime Swagger/OpenAPI routes are intentionally disabled; use the offline OpenAPI and captures in Phase 12.1 handover. Initial per-merchant calculations may be slower than cached requests. Use a bounded timeout and do not silently switch to mocks.

## 5. Backend acceptance checks

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_forecast.py -q
.\.venv\Scripts\python.exe scripts/smoke_backend_alpha.py
```

Expected 53 passed (50 practice rows + 3 effective-date cases); smoke ends `BACKEND ALPHA SMOKE PASS`. Run smoke only with fresh, unconsented demo state: its RM assertion expects HTTP 403 before consent. It is read-only and uses only local demo sessions. It never prints bearer tokens or response bodies. The four order IDs are acceptance fixtures, not hard-coded detection rules.

| Order / merchant | Engine action | Action amount VND | Signed exposure VND | Levels | Evidence |
|---|---|---:|---:|---:|---:|
| ORD-00047 / MCH-018 | CLAIM | 418460 | 418460 | 1 | 4 |
| ORD-00373 / MCH-011 | REFUND | 931000 | -922807 | 2 | 11 |
| ORD-02186 / MCH-018 | NO_ACTION_WAIT | null | 0 | 0 | 4 |
| ORD-01255 / MCH-011 | JOURNAL_CORRECTION | 2940 | 0 | 2 | 10 |

For the full backend suite, stop the server if desired and run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -q
```

Expected baseline: 369 passed, as recorded on Dev 1's Windows machine. Use `tests/`, not root collection (legacy `test/` contains unrelated experiments). Full regression should be rerun on the integrated release candidate; no need to rerun it for each documentation-only commit.

## 6. Dev 2 connection and joint setup

Start Streamlit from the Dev 2 worktree with its own environment/dependencies. Current reviewed Dev 2 adapter uses `DATA_MODE=api`, `API_BASE_URL=http://127.0.0.1:8000` (no `/api/v1` suffix because the adapter adds it), `ENABLE_LIVE_LLM=false`, `API_TIMEOUT_SECONDS=180` for first reads if needed. Enter locally generated demo token via the Python-managed session UI, following Dev 2's latest README. Start via `python -m streamlit run app.py` in that environment. Both processes must run on the same computer for localhost access. Keep original PO design and use server capabilities; no automatic Mock fallback. Don't infer completion of the UI from these backend checks.

Before integrating branches: verify both branches are pushed and clean; record both commit hashes; create `integration/alpha` from the agreed backend tip; review overlapping README, requirements, `.gitignore`, docs and tests; merge Dev 2 only with both owners' agreement. Resolve conflicting files by actual ownership, not blanket `ours`/`theirs`. Never force push to main. Record the final integrated hash and run both suites, live HTTP, browser and governance UAT. PM/PO/BA sign off before main merge.

## 7. Assumptions, limitations and remaining acceptance

Reconciliation snapshot fixed at 2026-12-02T23:59:59+07:00; audit and consent use server time. Unknown values remain null, not zero. Conditional KEEP is not a verified optimal channel; no invented VPBank fees/SLA or TCO. Cash variance is internal operational alert, separate from financial exposure; no external claim. Maker-Checker and consent are server enforced; L2 availability reflects eligible independent demo identities, not online status. Propose-only; manual execution records a verified external action, never executes a financial transfer. Persisted investigations use deterministic server fallback, not validated live model prose. Full PII/tokenization and live LLM security, Golden Dataset joint verification, frontend binding, browser E2E, clean Windows dependency install and joint UAT remain acceptance tasks.

## 8. Verification record — 14 December 2026

A fresh extraction of source archive `2c69a74` with the original dataset and new application DB/session file was used in a Linux Python 3.13.5 environment with existing packages. Setup commands succeeded. Forecast tests: 53/53. Local Uvicorn HTTP checks: two merchant summaries, all four demo orders, 29 scoped evidence records, unauthenticated 401, cross-merchant 403 and RM no-consent 403 passed. The separate smoke script was checked against that local backend. Full 369 regression previously reported on Windows, not rerun here. Dependency installation from scratch, Streamlit runtime and joint UAT not verified here. Do not describe this as a clean Windows install or a final product acceptance.
