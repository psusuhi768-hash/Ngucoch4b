# Dev 2 — work before PO alignment and Dev 1 integration

This checklist separates Dev2-owned work that can be completed independently from work requiring PO, BA or Dev1 decisions. Status is based on this package, not on verbal estimates.

## Can progress without PO meeting
- [x] Preserve PO HTML layout and Streamlit Custom Component architecture.
- [x] Validate bridge event shape, bridge/context version, active merchant context and duplicate IDs.
- [x] Establish Live session context in Python via `/api/v1/me` and `/api/v1/merchants`.
- [x] Add Phase 9.1 read Data Client methods and distinct API error classes.
- [x] Add captured Mock fixtures for MCH-011/MCH-018 and four supplied demo orders.
- [x] Harden evidence filtering, PII-safe LLM payload, output schema and deterministic fallback.
- [x] Connect the `investigate_order` bridge intent to the Python Investigator and return validated/fallback result in the backend panel.
- [x] Render backend values in a separate safe DOM panel using `textContent`; prototype data remains visibly labelled and is not presented as live.
- [x] Add deterministic channel score helper implementing RULE-23..26 gates/weights; missing TCO/automation/rail data fails closed and is not invented.
- [x] Add scenario-level Mock smoke tests for 4 captured orders and 2 merchant scopes.
- [x] Document current model parameters, exact prompt, PII boundary, validator and scenario constraints.
- [ ] Verify Streamlit component in a real browser and record click-through evidence (requires browser/runtime on developer machine).
- [ ] Replace every prototype visual field with mapped API-backed values in the final PO-approved UI (technical mapping can proceed after field-by-field acceptance; PO sign-off needed for final UX).
- [ ] Run Live Read API against a reachable backend and valid session (requires Dev1 stable checkpoint and local credentials).

## Decisions to obtain from PO
- [ ] Confirm intended user roles and which screens each role sees.
- [ ] Confirm Analyze → Forecast → Evaluate → Recommend navigation and acceptance criteria.
- [ ] Confirm Maker-Checker user journey and no-action/wait presentation.
- [ ] Confirm Consent purpose, wording, grant/withdraw UX and RM view.
- [ ] Confirm Channel Recommendation + VPBank Alternative comparison fields and caveats.
- [ ] Approve AI explanation tone, evidence citation presentation and fallback wording.
- [ ] Confirm which prototype actions remain visible as disabled vs Demo Preview for Alpha.

## Decisions/evidence to obtain from BA
- [ ] Confirm Golden Dataset expected outputs for all four demo scenarios.
- [ ] Confirm financial definitions, tolerances, priority ordering and no-action case.
- [ ] Supply/approve comparable monthly TCO inputs, automation rubric evidence and dated VPBank product/fee/SLA sources.

## Inputs to obtain from Dev 1
- [ ] Stable commit hash including required Phase 9.2/9.3/9.4 changes before enabling those APIs.
- [ ] Backend start instructions and reachable base URL for Dev2.
- [ ] Safe local test sessions for MCH-018 and MCH-011; never share tokens in source control.
- [ ] Confirmed response schemas for Phase 9.3/9.4 and role/permission mapping.
- [ ] Confirm whether channel ranking is backend-owned or app-owned.

## Hard boundary
Do not invent role permissions, channel rankings, VPBank fees, financial values or API write behavior to make a screen look complete. Mark unsupported items Pending Implementation or Demo Preview.
