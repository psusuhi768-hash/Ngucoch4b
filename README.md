# NICHE — Dev2 Alpha Integration Package

**Integration target:** Dev1 `feature/data-engine` latest commit `38e4b53`; functional baseline `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` (Phase 11.3).  
**API contract:** Specification v2.1 in `docs/api_contract.md`.  
**Alpha target:** 16/12/2026.

This package preserves the existing PO HTML interface and integrates Dev2's Data Client, investigation persistence, Governance writes, Consent/RM, Audit and exports against the supplied v2.1 API contract. It does not contain or replace Dev1 Backend source.

## What's included

- Existing Streamlit + PO frontend, no redesign.
- Live Data Client using direct JSON object/array response shapes; no Live-to-Mock fallback.
- Governance create/submit/L1/L2/reject/return/revise/owner-confirm/manual-execution calls, with `proposal_version` responses and `expected_version` write requests.
- US-06 binding to Backend `display_status`, `l2_checker_available`, `eligible_l2_checker_count`, and actor-specific `can_approve_l2`.
- Consent grant/withdraw, RM diagnostics, Audit refresh, Evidence Pack and Orders CSV exports.
- Backend deterministic investigation persistence; `validation_status=FALLBACK` and `model_version=NONE` are labelled as deterministic fallback, not model output.
- HTTP smoke, Browser smoke, regression tests and Joint UAT runbook.
- Exact Dev1 handover materials in `handover/` for local reference.

## Apply to the existing Dev2 Git branch (Windows PowerShell)

Extract this package, then from its `scripts` folder run the guarded copy script. It only copies into a clean checkout already on `feature/ai-app`; it refuses other branches or dirty worktrees. It does not commit or push.

```powershell
.\scripts\APPLY_TO_FEATURE_AI_APP.ps1 -RepoPath "C:\path\to\Ngucoch4b"
```

Then inspect `git diff`, run tests, and commit/push from that authenticated checkout.

## Install / test (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q agent services tests app.py frontend_bridge.py scripts
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Start Backend separately

Use a separate Backend worktree at Dev1 latest commit `38e4b53` (which retains functional baseline `2c69a74`), following `docs/api_contract.md` §9. The API v2.1 contract and captures in this package were generated from functional baseline `2c69a74`. Do not merge Backend source into this Dev2 package. Base URL is `http://127.0.0.1:8000`, prefix `/api/v1`.

Enter a locally generated demo Bearer token in the Streamlit sidebar. Tokens are never included in this package. Live errors never fall back to mock fixtures.

## Live HTTP smoke

```powershell
$env:NICHE_API_TOKEN = '<local token>'
$env:NICHE_API_BASE_URL = 'http://127.0.0.1:8000'
python scripts/smoke_live_api.py --merchant MCH-018 --cross-merchant MCH-011
Remove-Item Env:NICHE_API_TOKEN
```

Repeat with the MCH-011 Accountant token and reverse the merchant arguments. This smoke is read-only; it does not mutate Governance, Consent or financial state.

## Browser smoke

With Backend and Streamlit running:

```powershell
$env:NICHE_API_TOKEN = '<local token>'
python scripts/browser_e2e.py --url http://127.0.0.1:8501
Remove-Item Env:NICHE_API_TOKEN
```

Requires Playwright and Chromium (`python -m pip install playwright`; `python -m playwright install chromium`). This checks authenticated rendering and JavaScript errors. It is not Joint UAT.

## Acceptance boundary

- Dev1 reports 369/369 Backend regression tests on Windows and clean Windows installation PASS; Dev2 did not independently rerun Backend regression.
- Dev1's handover contains 71 TestClient captures covering 33 registered operations; captures are not Live HTTP proof.
- Dev2 unit tests and static checks are recorded in `docs/DEV2_PHASE12_1_INTEGRATION_NOTES.md`.
- Dev1 reports `scripts/smoke_live_api.py` passed against Uvicorn on Backend `38e4b53`, including two merchants, four mandatory orders, 29 evidence records, 401/403/404 checks. This report is Dev1-provided; preserve its test log as evidence. Browser E2E against the running pair and Joint UAT with Dev1/PO/BA remain unsigned.
- Live LLM remains disabled. NICHE does not execute refunds, claims, journal postings or transfers. Manual execution only records a separately completed external action.
