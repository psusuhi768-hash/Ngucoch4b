# Governance alpha — incremental proposal slice

Baseline: 2c53252 + Phase 7.2 + Read API. Existing read routes unchanged. Provisional role mapping per contract v2.0 and Guardrails: system-generated proposal L1 Accountant/Owner, L2 independent Owner. PO/BA decision US-06 remains open. Synthetic demo identity mapping is provisioned locally, not real identity verification or production authentication.

Stop Uvicorn (Ctrl+C in server terminal), commit Read API, then copy this patch. Back up local database/app_state.sqlite before setup if it exists; keep backup local. Run from project root:

```
.\.venv\Scripts\python.exe -m api.governance
.\.venv\Scripts\python.exe -m pytest tests/test_governance_alpha.py tests/test_read_api.py -q
.\.venv\Scripts\python.exe -m uvicorn api.read_api:app --host 127.0.0.1 --port 8000 --no-access-log
```

Setup is additive and idempotent; existing 6 tables are not dropped or modified. It creates four sidecar tables including demo identity mapping, immutable version metadata, approval identity history and audit context. Do not manually edit identity assignments outside controlled demo test provisioning. Existing proposals without metadata fail closed; no automatic migration of old proposals. Use fresh demo state only if necessary and after backing up. Session tokens from read API still work; never commit or share session JSON/database.

Delivered endpoints under /api/v1/merchants/{merchant_id}: GET /proposals, GET /proposals/{proposal_id}, POST /proposals {order_id, intent: RULE_ACTION}, POST /proposals/{proposal_id}/submit {expected_version:1}, POST /proposals/{proposal_id}/approvals {expected_version:1, approval_level:1 or 2}. Server derives financial fields and evidence, rejects extra body keys and scope tampering. System-generated proposals only; no manual-authored/edited proposals supported yet. All writes and audit/context records atomic. No approved proposal can execute or export in this slice. GET audit endpoint, revision/return/reject, manual close, default owner confirmation, manual execution, full PII, consent/RM and recommendation still pending. No raw user free-text accepted at this stage. Unknown actions blocked pending clarification. Read queue remains snapshot-based. Audit identity history is not exposed through API yet. Roles tentative; update after PO confirmation. No real identity verification claim.

Tests: 9 governance cases + 20 existing read tests (one negative route test updated to target prohibited execute-refund instead of newly supported proposal route); 29 passed on reconstructed source and original dataset. Full regression not run; expected 287 on user machine. Some lifecycle tests share a module fixture and use earlier created proposals; run the complete test file. No formal UAT passed claim.
