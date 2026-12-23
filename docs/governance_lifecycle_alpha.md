# Phase 9.2 — proposal lifecycle (Alpha)

Baseline: Dev 1 commit e26b13b (287 tests on Windows).

Run `python -m api.governance` after backing up the local application DB and stopping Uvicorn. This adds the nullable `author_user_id` column to proposal version security; existing records and approvals are retained. Repeat setup is safe for this column. Do not commit the local DB, backup or session tokens.

All paths below are under `/api/v1/merchants/{merchant_id}/proposals/{proposal_id}`. JSON request: `{ "expected_version": 1, "reason": "Additional review required" }`.

- POST `/reject`: authorized approver for the current pending level; REJECTED, same version.
- POST `/return-for-revision`: authorized approver for current pending level; PROPOSED, increment version once, preserve earlier approvals in history, no active approvals for new version.
- POST `/revise`: draft only; re-evaluate server-side action and amount, update reason and increment version once. Record editor's user ID and identity. Block editor and original creator from approving manual revision (conservative Alpha restriction). If the reason did not change, reject the revision.

Supported reason strings for this Alpha slice, pending the PII service and free-text validation: `Evidence needs verification`, `Incorrect proposed action`, `Additional review required`, `Rechecked source evidence`. UI can display translated options and send canonical English values. Blank or other text returns 422. No raw user reasons are persisted. This is a temporary API restriction, not a fully implemented free-text reason contract.

All successful transitions and audit records use the same DB transaction. Old approvals remain available in database history; response approvals refer to current version only. Cross-merchant requests are forbidden. Version conflict returns 409. No new financial execution routes, manual closure, evidence export or consent functionality. US-06 role mapping remains subject to PO approval.

Tests: `python -m pytest tests/test_governance_lifecycle.py -q` (2 passed locally). Combined API regression attempted; time limit reached before final summary. Expected total test count 289, not yet confirmed on Windows.
