> **SUPERSEDED FOR ALPHA INTEGRATION (15/12/2026):** Use `docs/api_contract.md` API Specification v2.1 and Backend commit `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` (Phase 11.3). This file is retained as historical context only; do not use its older checkpoint or API assumptions.

# NICHE Dev2 — CP5/CP6 Alpha Integration Candidate

## Backend baseline
- Dev1's latest official integration baseline supplied in the 14/12/2026 handover: branch `feature/data-engine`, commit `f1d34fd`.
- Dev1 reports 323/323 backend regression tests PASS, including Phase 9.5 governance, Phase 10.1 Evidence Pack/CSV export, and Phase 10.2 Channel Ranking/VPBank Recommendation.
- The backend repository and the new `docs/exports_alpha.md` / `docs/channel_recommendations_alpha.md` were not available in this execution container. GitHub DNS/network access failed, so the commit could not be checked out here. Implementation below follows the API paths and response contract explicitly supplied in the handover; it must be confirmed against the actual checkout before UAT.

## Implemented in this candidate

### Remaining security fixes from CP4B review
- Typed PII allowlist now restricts channel/provider/payment classification fields to explicit values, removes account names, restricts account codes, and catches numeric conversion overflow.
- Investigator financial drafts now require an explicit supported status/root-cause/action tuple. Contradictory `IN_TRANSIT + CLAIM`, `MATCHED + financial action`, `NEEDS_REVIEW + financial action`, and `OPERATIONAL_ALERT + financial action` fail closed. Authoritative engine fields are not rewritten.
- Channel helper validates actual rail type/value, duplicate candidates, ISO cohort dates, period ordering, and existing metric bounds. This helper remains non-authoritative.
- RM authentication is represented as a separate read-only context with no fake merchant grants. A dedicated Data Client method calls only the RM diagnostics endpoint and approved scopes.

### Phase 10.2 Data Client integration
- Added `get_channel_recommendations(merchant_id)` for the direct merchant-scoped endpoint. Null metrics remain null; no local ranking is performed.
- Added `export_evidence_pack(...)`, gated by proposal-level `can_export_evidence is True`, positive `expected_version`, and `json`/`csv` format.
- Added `export_orders_csv(...)` using POST and an empty JSON body.
- Added binary/attachment response handling, filename parsing/sanitization, and CSV UTF-8 BOM validation.
- Mock mode does not provide fallback data for these new Live-only resources.

### PO frontend binding
- Live Dashboard KPI fields are populated from the backend Summary response.
- Live Queue rows use the Exceptions response rather than presenting all orders as exceptions; selected Order Detail merges the authoritative detail response.
- Action Amount, Open Exposure, Difference and Expected Net remain separate.
- Channel Analysis consumes backend Channel Recommendation results; null score/rank/fee/speed/exception metrics stay unavailable. No client-side scoring or inferred top choice.
- Empty ageing/channel exposure/non-sales breakdowns are explicitly marked unavailable instead of showing stale prototype values.
- Evidence Pack button is rendered only when the matching proposal capability says `can_export_evidence=true`; export requests go to Python and Backend, never generate a browser-side fake pack.
- Orders CSV download is initiated by Backend and downloaded via Streamlit.
- RM session without merchant grants receives a diagnostics-only notice; RM diagnostic requests use the dedicated endpoint and scopes.
- Original PO visual layout and styles are retained; the running page binds data in existing components rather than redesigning the interface.

## Verification performed in this container
- Python tests: **115 passed**.
- Python compileall: **PASS** for app, bridge, agent, services, tests and scripts.
- JavaScript syntax: **PASS** for all 4 inline scripts in `frontend/index.html`.
- HTTP smoke script: executed without a token and correctly returned **BLOCKED**; no Live HTTP claim is made.
- Streamlit runtime: unavailable in this environment (`ModuleNotFoundError: streamlit`).
- Browser E2E: not run; Playwright Python package exists but Chromium executable is not installed.
- GitHub checkout of `f1d34fd`: blocked by unavailable DNS/network. Therefore the actual Uvicorn HTTP integration, file downloads, and browser binding still require execution on the user's machine against the real backend.

## Important limitations
- The actual Dev1 docs `docs/exports_alpha.md` and `docs/channel_recommendations_alpha.md` were not present in uploaded files and could not be fetched. The integration uses the user-provided endpoint/field contract only.
- Governance mutations (create/submit/approve/reject/revise/owner confirm/manual execution), full Consent/Audit frontend binding, and RM browser workflow are not complete. Existing prototype governance controls remain blocked rather than simulated.
- Forecast has no confirmed backend API/data contract in the supplied update; no forecast values are fabricated.
- Live LLM remains disabled (`ENABLE_LIVE_LLM=false`).
- This is an integration candidate, not a final UAT-approved submission ZIP.

## Local verification on Windows PowerShell

Use the Dev1-confirmed backend worktree commit `f1d34fd`, not `be28fd2`. Stop Uvicorn before updating the worktree. Do not merge or overwrite the Dev2 repository. If the backend worktree already exists, inspect `git status` before changing it.

In the Dev2 repository:

```powershell
git status
git fetch origin
git log -1 origin/feature/data-engine --oneline
```

Confirm the log contains `Implement deterministic channel ranking and VPBank recommendations` and the commit is `f1d34fd`. Then update the existing detached backend worktree only after checking its clean state.

Start the backend in one terminal. Start Dev2 in another:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Set `DATA_MODE=api`, `API_BASE_URL=http://127.0.0.1:8000`, and enter the local token in the Streamlit sidebar. Do not commit or share `.env.niche_sessions.json` or bearer tokens.

Run the read smoke script from a separate Dev2 terminal with the local token in the process environment:

```powershell
$env:NICHE_API_TOKEN = '<local token>'
$env:NICHE_API_BASE_URL = 'http://127.0.0.1:8000'
python scripts/smoke_live_api.py --merchant MCH-018 --cross-merchant MCH-011
Remove-Item Env:NICHE_API_TOKEN
```

Repeat using the MCH-011 Accountant session and reverse the merchant arguments. The script performs GET checks only; export endpoints must be verified from the UI after the backend is running.
