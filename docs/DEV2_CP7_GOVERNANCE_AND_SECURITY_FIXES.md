> **SUPERSEDED FOR ALPHA INTEGRATION (15/12/2026):** Use `docs/api_contract.md` API Specification v2.1 and Backend commit `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` (Phase 11.3). This file is retained as historical context only; do not use its older checkpoint or API assumptions.

# Dev2 CP7 — Governance, typed safety and integration readiness

**Target Backend:** `feature/data-engine` commit `4be8444` (Dev1 stable integration baseline per 14/12/2026 directive).  
**Source evidence:** Dev1's `Pasted markdown(9).md` directive and reconstructed `NICHE_governance_write_samples_4be8444.json`.  
**Important:** the captures are reconstructed FastAPI TestClient samples. They establish endpoint shapes for implementation, not proof of a live Uvicorn connection.

## Implemented in this package

- Added Live-only Data Client adapters for persisted investigations, proposal creation, submit, L1/L2 approvals, reject, return-for-revision, revise, owner confirmation, manual execution recording, consent grant and consent withdrawal.
- All governance writes are single-shot. Mock Preview refuses writes. Backend response is scope-checked; UI refreshes proposals/consents/audit from Backend after successful writes.
- Manual execution only records a separately completed external action reference and timestamp. NICHE does not initiate a refund, transfer or journal posting.
- Browser bridge now validates governance action names, proposal IDs, positive `expected_version`, consent scope and expiry. It never trusts browser role/identity for authorization.
- Proposal version now uses `proposal_version` for Evidence Pack export and UI display. Missing version fails closed; no default version is fabricated.
- Proposal statuses are mapped from canonical Backend states for display while preserving `backendStatus`. Approver IDs are taken only from the Backend `approvals` array for the current proposal version. Capabilities gate L1/L2, owner confirmation, execution recording and export.
- If more than one proposal exists for an order, the UI refuses to guess a proposal ID and locks proposal-specific actions.
- Live investigation persistence calls Backend `POST .../investigations` with an empty body; local free-text AI output is not persisted or sent to browser.
- LLM free-text is discarded even if JSON/schema/token checks pass. Deterministic Rule Engine explanations remain the only displayed text. `ENABLE_LIVE_LLM=false` remains required.
- Fixed deterministic Investigator status for ready results (`COMPLETED`, not `INCOMPLETE`). Legitimate `IN_TRANSIT + NO_ACTION_WAIT` remains a wait state, with no proposal.
- Added typed PII projection regression for financial strings, bool-as-amount, non-finite ratios and malformed dates.

## Verification performed in this environment

- Python regression tests: **136 passed**.
- Python compileall: **PASS**.
- JavaScript syntax: **4/4 inline scripts PASS** via Node `--check`.
- Live API smoke script without token: correctly returned **BLOCKED** without reading/printing a token.
- Browser E2E: **NOT RUN**. Chromium launch/navigation was blocked by the execution environment policy; this is not a product failure or a PASS.
- Streamlit runtime: **NOT RUN**; Streamlit is listed in `requirements.txt` but is not installed in this execution environment.
- Actual Uvicorn HTTP integration and Joint UAT: **NOT RUN**; no Dev1 live server/session tokens were available.

## Remaining acceptance dependencies

1. Run against Dev1's actual clean `4be8444` checkout and confirm endpoint/response schemas over Uvicorn.
2. Confirm whether Dev1 has promoted any post-`4be8444` governance-consistency commit; do not switch baseline without explicit confirmation.
3. Run two-merchant HTTP smoke, browser smoke and the Joint UAT checklist with Dev1 and PO.
4. Confirm PO decisions on consent terms/scopes, forecast placement, copy and screen visibility.
5. Dev1 must confirm any missing API capabilities or final contract differences. Do not infer L2 checker availability from `can_approve_l2=false`.

This is an integration candidate with stronger Dev2-side implementation. It is not a declaration of Live HTTP, Browser E2E or Joint UAT acceptance.
