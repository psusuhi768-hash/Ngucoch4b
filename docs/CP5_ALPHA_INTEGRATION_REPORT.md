> **SUPERSEDED FOR ALPHA INTEGRATION (15/12/2026):** Use `docs/api_contract.md` API Specification v2.1 and Backend commit `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` (Phase 11.3). This file is retained as historical context only; do not use its older checkpoint or API assumptions.

# NICHE Dev2 — Alpha Integration Candidate Report

**Checkpoint:** CP5 HTTP Read + CP6 PO Data Binding (partial)  
**Backend target supplied by Dev1:** `feature/data-engine` / `f1d34fd`  
**Date:** 14/12/2026  
**Status:** Implementation candidate; not final UAT acceptance.

## 1. What changed from CP4B

- Data Client now has Live-only Channel Recommendation, Evidence Pack, Order CSV, Consent, Audit and RM diagnostics methods.
- Export handling supports JSON objects and binary CSV attachments; CSV responses are required to carry UTF-8 BOM.
- Evidence Pack export checks the proposal's `can_export_evidence` capability before POST and sends `expected_version` plus `format`. It does not consult order-level third-party export flags.
- Channel Recommendation results are consumed from the Backend. The frontend does not calculate rank, score, TCO, fee or SLA. Null values remain unavailable.
- Live Dashboard KPI, Queue, Order Detail and Channel Analysis data are mapped into the existing PO components. Queue is sourced from Exceptions where available; a selected order detail is merged from the server response.
- Action Amount, Open Exposure, Difference and Expected Net remain separate.
- Empty API views are marked unavailable instead of reusing prototype metrics.
- Live mode hides prototype financial values until authentication and merchant scope are established.
- Browser-side governance actions remain blocked; export is the exception and is routed to Backend through Python.
- RM has a separate read-only context with no fabricated merchant grants. The RM UI exposes only the approved diagnostics request path and scope values.
- Session changes clear tenant-bound browser state; PII/contact fields are removed or masked before UI payload transfer.

## 2. Security conditions carried forward

- `ENABLE_LIVE_LLM=false` remains mandatory.
- Financial Investigator drafts require supported status/root-cause/action combinations, exact evidence, `insufficient_data=false`, integer action amount, `approval_allowed=true`, and HIGH/MEDIUM confidence.
- `MARK_NO_ACTION` remains a user-initiated Governance intent, not an Investigator action.
- `INTERNAL_CASH_REVIEW` remains internal only; no third-party claim/export.
- `HOLD_AND_VERIFY` is non-execution review only.
- Channel helper remains reference/test-only. Backend Channel Recommendation is authoritative.

## 3. Test results from this execution environment

- Python regression suite: **119 passed**.
- `compileall` for app, bridge, agent, services, tests and scripts: **PASS**.
- JavaScript syntax check for all 4 inline scripts: **PASS**.
- HTTP smoke script with no token: correctly returned **BLOCKED** and did not read/print credentials.
- Actual Live HTTP against Uvicorn: **NOT RUN** here; no local backend/token was supplied and GitHub DNS/network access was unavailable.
- Streamlit runtime: **NOT RUN**; Streamlit is not installed in this execution environment.
- Browser E2E: **NOT RUN**; Playwright package exists but Chromium executable is unavailable.

## 4. Contract source limitations

The implementation uses the endpoint paths and field contract explicitly supplied in the Dev1 Phase 10.2 handover. The actual backend repository commit `f1d34fd` and `docs/exports_alpha.md` / `docs/channel_recommendations_alpha.md` could not be fetched or inspected in this environment. Before demo/UAT, run the package against the actual `f1d34fd` checkout and resolve any real response-schema differences. Do not assume this candidate has passed HTTP integration merely because the Dev1 independent test passed on their reconstructed source.

## 5. Remaining before Alpha UAT

- Run actual HTTP smoke script on local backend `f1d34fd` for both Accountant sessions.
- Verify Channel Recommendation direct-array schema and five channel records for both merchants.
- Verify Evidence Pack JSON and CSV exports against approved proposals and capability flags.
- Verify Orders CSV attachment and UTF-8 BOM.
- Browser click-through of Dashboard, Queue, Order Detail, Channel Analysis, Consent/Audit and RM diagnostics.
- Complete Governance mutation UI (proposal create/submit/L1/L2/reject/revision/owner confirmation/manual execution) only with exact API schemas and server-returned capabilities.
- Verify consent creation/withdrawal and RM diagnostics with separate RM token; no RM merchant membership.
- Confirm PO decisions for Forecast placement, copy, screen visibility, role mapping, Consent terms and preview labels.
- Joint UAT and privacy/security acceptance.

## 6. Do not claim

This ZIP is not the final competition submission. It is not Browser E2E PASS, not Joint UAT PASS, not full Governance UI completion, not Live LLM acceptance, and not an independently verified checkout of `f1d34fd`.
