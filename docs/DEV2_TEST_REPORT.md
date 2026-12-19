> **HISTORICAL REPORT:** Earlier checkpoint results below are retained for traceability. Current Phase 12.1 results are recorded at the end of this file and in `docs/DEV2_PHASE12_1_INTEGRATION_NOTES.md`.

# Dev2 automated test report

**Checkpoint:** Pre-integration Checkpoint 3 (13 Dec 2026)

## Executed locally in package directory

Command:

```bash
python -m pytest -q
python -m compileall -q app.py frontend_bridge.py agent services tests
```

Result:

- Pytest: **69 passed**.
- Python compileall: **PASS**.
- Inline JavaScript syntax check with `node --check`: **PASS** (2 inline script blocks combined for syntax validation).
- ZIP integrity: **PASS** (`unzip -t`).
- PO source HTML snapshot: byte-for-byte match against the supplied original HTML file.

## Test coverage

- Bridge: malformed event shape/type, version, event allowlist, merchant/context matching, draft state validation.
- Data Client: mock scoping, Live bearer header, timeout, 401/403/404/409/422 handling, cross-merchant response rejection, error-code preservation.
- PII: structured fields, nested data, text patterns, safe LLM payload filtering.
- Investigator: evidence source/scope, exact evidence citations, output schema, engine root cause/status/confidence/action parity, deterministic fallback.
- LLM: actual system prompt parity and response parsing.
- Channel scoring: required data gates, unknown metrics, weights, ties and conditional VPBank alternative mapping.
- Scenario smoke: four captured demo orders and two merchant views through Mock Data Client → evidence → Investigator fallback.

## Not covered / not claimed

- Streamlit Custom Component browser runtime/click-through.
- Live API against a running Dev1 backend and authorized test sessions.
- Live LLM provider call.
- Final PO UAT and final screen acceptance.
- Backend governance writes, Consent/RM/Audit, manual execution or export.

The 69 tests are Dev2 package tests only. They are not Dev1's 287/289/295 regression tests.


## PO final feedback alignment — 2026-12-14

- Local Python suite after PO alignment: **123 passed** (`PYTHONPATH=. pytest -q`).
- Python compilation: **PASS** (`python -m compileall -q app.py frontend_bridge.py agent services`).
- Frontend JavaScript syntax: **PASS**, all 4 script blocks in `frontend/index.html` checked with Node.js `--check`.
- Added tests cover the no-action wait state, allowed Engine-grounded prose values, rejection of unsupported amounts/dates/IDs, and evidence IDs for the four PO demo cases.
- Live API, browser end-to-end, and joint PO/Dev1 UAT: **NOT RUN** in this environment.


## PO follow-up refinements
After the PO follow-up comments dated 14 Dec 2026, the Dev2 regression suite was rerun:
- `pytest -q`: **127 passed**.
- Added coverage for Vietnamese thousands separators in prose validation, rejection of unsupported amounts, normalized Medium confidence key, and hiding Verified Fallback for NO_ACTION_WAIT.
- This is a local mock/unit test result. It does not claim Live API, browser E2E, or Joint UAT completion.


## Phase 12.1 — Dev1 API Specification v2.1 / Backend 2c69a74 (2026-12-15)

- Python suite: **150 passed** (`python -m pytest -q`).
- Python compile: **PASS** (`python -m compileall -q agent services tests app.py frontend_bridge.py scripts`).
- Frontend JavaScript: **4/4 inline script blocks PASS** (`node --check`).
- Handover: source commit `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` verified; 71 TestClient captures loaded.
- Live Uvicorn HTTP: **NOT RUN**; no running Dev1 server or local token in this environment.
- Streamlit Browser E2E: **NOT RUN**; Streamlit runtime is unavailable in this environment.
- Joint UAT: **NOT RUN**; requires Dev1, PO and BA.
- Live LLM: **DISABLED**, as required by the handover.

These 144 tests are Dev2 unit/regression tests. They do not replace Dev1's reported 369/369 Backend regression suite, Live HTTP, Browser E2E or Joint UAT.
