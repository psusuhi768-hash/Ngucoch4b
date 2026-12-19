# Dev2 Phase 12.1 Integration Notes — 15/12/2026

## Baseline and source of truth

- Backend branch: `feature/data-engine`.
- Backend commit: `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` (Phase 11.3).
- API Specification: v2.1 (`docs/api_contract.md`), copied from Dev1 handover.
- Actual API captures: 71 TestClient requests, 33 registered operations, source commit verified in `handover/api_samples_2c69a74.json`.
- Dev1 reports 369/369 Backend regression tests. This is Dev1-reported, not independently rerun by Dev2.

## Changes made against v2.1

1. Replaced stale Dev2 v1.0 draft API contract with the complete v2.1 specification.
2. Enforced direct API response objects/arrays; rejected `data` envelope wrappers.
3. Added strict Governance request allowlists and v2.1 canonical reason validation.
4. Validated manual execution references as `EXT-` + 32 hexadecimal characters and required timezone-aware `executed_at`.
5. Validated consent purpose, supported unique scopes, non-empty terms version, and future timezone-aware expiry.
6. Bound US-06 fields directly from Backend: `display_status`, `l2_checker_available`, `eligible_l2_checker_count`, `can_approve_l2`. Canonical `status` remains the transition state; no client-side checker inference.
7. Removed Mark-as-No-Action from already-pending proposal actions; it is a separate `MARK_NO_ACTION` proposal intent.
8. Corrected Consent and Audit display mapping to actual v2.1 field names (`consented_by`, `timestamp`, `actor_id`, `event_type`, `entity_type`, `entity_id`, `linked_source_ids`).
9. Expanded consent UI scope to `VERIFIED_REVENUE` and `CHANNEL_DIAGNOSTICS`, matching its stated purpose.
10. Labelled persisted investigation `FALLBACK` + `model_version=NONE` as Backend deterministic explanation, not model output.
11. Updated HTTP smoke, Browser smoke and UAT runbook to Phase 11.3 baseline.

## Dev2 verification in this package

- `python -m pytest -q`: **150 passed**.
- `python -m compileall -q agent services tests app.py frontend_bridge.py scripts`: PASS.
- Node syntax checks on 4 inline frontend scripts: PASS.
- Handover source commit and capture count: verified (`2c69a74...`, 71 captures).
- ZIP integrity: to be verified after packaging.

## Not yet executed / cannot be claimed PASS

- Live HTTP smoke against Dev1 Uvicorn at `127.0.0.1:8000` — requires Dev1's local worktree, dataset, DB and local demo token files.
- Browser E2E against the running Streamlit + Backend pair — Streamlit is not installed in this execution environment; no local Dev1 server/token available.
- Joint UAT — requires Dev1, PO and BA participants and real two-session handoff.
- Live LLM security acceptance — remains disabled by the v2.1 contract.

## Exact next actions for team

1. Dev1 starts Backend from the exact Phase 11.3 commit and confirms `/health` plus `/api/v1/me`.
2. Dev2 runs `scripts/smoke_live_api.py` with USR-001 and USR-004 local tokens, reversing cross-merchant IDs.
3. Dev2 starts Streamlit in Live mode; run `scripts/browser_e2e.py` with one local Accountant token.
4. Dev1/Dev2/PO/BA execute `scripts/ALPHA_UAT_RUNBOOK.md`; record each result and exact failing endpoint/request/response.
5. Any API behavior mismatch is handed to Dev1 with endpoint, request, response, expected and actual behavior; do not patch Backend from Dev2.
