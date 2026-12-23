# Dev2 — Governance / Consent / Canonical Status Fixes (2026-12-17)

## Scope

Applied to the accepted Dev2 2026-12-16 reconciled source. Backend Rule Engine, API contract, financial calculations, Live LLM, and Mock/Live fallback behavior were not changed.

## P0 — Governance controls

- Removed the unconditional post-`streamlit:render` disabling of Governance and Consent controls.
- Controls remain disabled in Mock Preview only; authenticated Live API controls remain interactive.
- Live click handling remains an intent bridge to Python. The capture handler stops prototype-local handlers from changing proposal state or appending local Audit entries.
- `process_event` refreshes Backend proposals and Audit only after the Backend write call returns successfully. Failed writes do not trigger a success refresh or a browser-side state transition.
- Existing capability checks (`can_approve_l1`, `can_approve_l2`, `can_confirm_owner`, `can_record_execution`, `can_export_evidence`) and canonical proposal-state checks remain in place.
- L2 self-approval defense now applies in Live and Mock modes using the authenticated actor ID and the L1 approver ID; Backend capability remains authoritative.

## P0 — Consent authorization

- Added `services/authorization.py` helpers that derive the merchant role only from the authenticated `/api/v1/me` merchant grant.
- Initial dashboard and `refresh_view` call `list_consents` only for an authenticated OWNER grant.
- Accountant and other non-Owner merchant sessions receive an empty consent collection without calling the protected Consent endpoint; the rest of the dashboard still loads.
- OWNER endpoint errors, including actual 401/403 responses, propagate through the existing error path and are not swallowed.
- Consent grant and withdrawal events are also guarded server-side against non-Owner authenticated grants. Backend remains the final authorization authority.

## P1 — Canonical status mapping

- `backendStatus` is now only the canonical proposal state (`proposal.status`).
- `orderStatus` is only the reconciliation/order state (`order.status`).
- `displayStatus` is the Backend display state (`proposal.display_status`) with canonical fallback.
- Removed the second `backendStatus` assignment that previously overwrote proposal state with order state.
- `MATCHED` checks use `orderStatus`; `PENDING_L2` and `PENDING_SECOND_APPROVER` checks use canonical/display proposal states respectively.

## Tests

- Preserved the existing accepted 165-test suite.
- Added 9 tests covering Accountant no-call, Owner Consent read, propagated Owner 403, actual API capture mapping for `PENDING_L2` / `PENDING_SECOND_APPROVER`, MATCHED/order-state separation, Live-vs-Mock control enablement, and Backend event-driven Governance/Consent handling.

## Local verification

- `python -m pytest -q`: 174 passed.
- `python -m compileall -q agent services tests app.py frontend_bridge.py scripts`: passed.
- Inline JavaScript syntax check with `node --check`: passed (2 inline script blocks).

## Not claimed

Live HTTP, browser E2E against the integration backend, Governance Write, Maker-Checker, Consent/RM authorization against a running backend, and Joint UAT were not run in this environment. They remain required for the 18 Dec cross-test/UAT.
