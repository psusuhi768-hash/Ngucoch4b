# Phase 11.3 — US-06 L2 Checker availability

Base: reconstructed from f1d34fd and patches 10.3, 11.1, 11.2 (359 tests verified by Dev1 locally for 11.2; not a new Git checkout). PO/BA US_Traceability dated 13/12 specifies independent Owner L2, no self-approval for manual/revised proposals, and Pending Second Approver if no eligible checker. Per-proposal assignment is not required by the reviewed text. This implementation counts eligible independent demo identities, not named assignments, active browser sessions or real identity verification.

Additive fields in all Proposal object responses (GET list/detail and write responses):

| Field | Type | Semantics |
| --- | --- | --- |
| l2_checker_available | boolean or null | true iff at least one eligible independent identity exists while PENDING_L2; otherwise false; null outside PENDING_L2 |
| eligible_l2_checker_count | integer or null | count of distinct eligible identities while PENDING_L2; null outside PENDING_L2 |
| display_status | string | PENDING_SECOND_APPROVER when status=PENDING_L2 and count=0; otherwise the canonical persisted status |

Example with no independent checker:

```json
{"status":"PENDING_L2","l2_checker_available":false,"eligible_l2_checker_count":0,"display_status":"PENDING_SECOND_APPROVER","can_approve_l2":false,"can_export_evidence":false,"can_record_execution":false}
```

The backend queries active Owner memberships and active users in the same merchant, requires an enrolled nonempty demo identity, and reuses the same eligibility predicate as POST approvals (current version, independent L1 user/identity, author restrictions and confidence/data guards). Multiple eligible accounts with one identity count once. Availability is recalculated with each response, not persisted. An expired/missing local session is not an account-eligibility criterion; actual authorization still requires a valid session on every request. No raw identity IDs or checker list exposed. Current actor capability is unchanged. No new permission or endpoint, no database migration, no token rotation. Pending L2 remains the database status; Export/Execution remain locked until their existing requirements are met. A change in eligibility never auto-approves a proposal.

UI must use `status` for canonical state transitions, `display_status` for labels and `can_approve_l2 is true` for the current actor. If fields are missing on the older baseline, display PENDING_L2 without inferring checker availability. Reload proposal after actor or membership changes; do not use a previously cached capability to authorize writes.

Tests: `python -m pytest tests/test_l2_availability_alpha.py tests/test_governance_consistency_alpha.py -q` (10 new + 15 previous synthetic router/SQLite cases). `python -m pytest tests/ -q` expected 369 with previous 359 cases. New tests use injected test actors and synthetic evidence, not live HTTP token or browser UAT. No real financial operation is executed. Joint US-06/UAT-07/19/32 and household core verification remain required.
