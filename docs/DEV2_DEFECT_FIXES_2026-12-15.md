# Dev2 Joint Integration Defect Fixes — 15/12/2026

Base: Dev2 `feature/ai-app` checkpoint `c45edf6` / package `NICHE_Dev2_Final_Alpha_Ready_2026-12-15.zip`.

## Implemented in this Dev2 source snapshot

### P0 — identity and data correctness
- Live browser actor identity now comes from authenticated Backend `/api/v1/me` context passed server-side as `actor_user_id` and `actor_display_name`; prototype actor names remain limited to Mock Preview.
- Live governance authorization remains capability-driven from Backend proposal fields (`can_approve_l1`, `can_approve_l2`, `can_confirm_owner`, `can_record_execution`, `can_export_evidence`). Backend remains authoritative and must reject unauthorized writes; UI role labels are not an authorization boundary.
- Queue ordering now uses Backend `queue_group` G1 → G4 first, then overdue days and amount; it no longer subtracts semantic priority strings. Priority and confidence remain separate fields.
- Order Match Rate display now uses `matched_orders / match_rate_denominator`; total orders are shown separately as population context.
- Live UI uses authenticated API-bound values and no longer displays the generic prototype disclaimer in its verified-data panel.

### P1 — Alpha demo blockers
- Backend watchlist rows are merged into the live queue, including non-exception `NO_ACTION_WAIT` orders such as ORD-02186.
- Search input restores focus and caret after filtering re-render.
- Channel Exposure maps from `/channels` records; Exposure Ageing maps from `summary.ageing_buckets`; Non-Sales Credits displays only the Backend aggregate when supplied, explicitly labelled as aggregate rather than transaction-level detail.
- Evidence amount displays only when an amount field exists in `source_values` or `facts`; otherwise it remains N/A. No amounts are inferred from unrelated values.
- Missing proposal version displays N/A, never `vnull`.
- Evidence record count and distinct source table count are displayed separately.

### Integration listener
- Parent `streamlit:render` messages are accepted without requiring the optional `isStreamlitMessage` flag, retaining the INT-003 compatibility behavior described in Dev1's report.

## Regression results in this environment
- `python -m pytest -q`: **159 passed**.
- `python -m compileall -q agent services tests app.py frontend_bridge.py scripts`: PASS.
- Extracted inline JavaScript: 2 scripts; `node --check`: PASS.

## Not claimed as accepted
- INT-001 and INT-002 exact integration-branch hotfix diffs have not been independently inspected because `integration/alpha` is local-only and not present on GitHub. The current session-state reset code is retained; no blind overwrite of `app.py` was performed. Streamlit header/Integration Controls layout must be reconciled with Dev1's INT-002 patch.
- Live HTTP integration, Browser E2E against the merged backend, four-order/29-reference joint UAT, Governance Write, Maker-Checker L1/L2, US-06, Consent, RM, Audit and Export are not run or marked PASS here.
- No Backend/Rule Engine logic or financial amounts were changed. Live LLM remains disabled; no mock fallback was added.

## Required integration handoff
Dev1 should provide the exact diff or patch for INT-001/002/003 from local `integration/alpha`, plus the integration worktree's base/head SHA. Apply/review those hunks before final joint integration; preserve the current Dev2 changes and PO visual design.
