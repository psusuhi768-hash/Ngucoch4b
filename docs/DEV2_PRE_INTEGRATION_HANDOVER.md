# Dev2 — Pre-integration work status (13 Dec 2026)

This document distinguishes implemented local work from unverified browser/Live integration and dependencies owned by Dev1, PO or BA.

## Dev2-owned work with local evidence

- Streamlit Custom Component bridge and Python event validation/context checks.
- Authenticated Live context bootstrap via `/api/v1/me` and `/api/v1/merchants`; browser role/merchant claims are not authentication.
- Phase 9.1 read Data Client, error class separation, timeout configuration, merchant/order scope checks, no API→Mock fallback.
- Captured Mock fixtures for MCH-011/MCH-018 and four supplied demo orders.
- Evidence-bounded Investigator, PII-safe prompt preparation, strict output schema, engine consistency validation and deterministic fallback.
- UI investigation event and safe text-only backend panel in the component.
- Deterministic channel scoring helper that fails closed when metrics/data gates are missing.
- Prompt Engineering Document and tests for scenario boundaries.

## Local automated test coverage

- Unit tests cover bridge parsing, Data Client scope/errors, PII masking, LLM request prompt parity, Investigator validation/fallback and channel scoring gates.
- Scenario smoke tests exercise four captured orders and both merchant scopes through Mock Data Client → evidence → Investigator fallback.
- These tests are not browser E2E, not Live API integration, and not a substitute for Dev1's backend tests.

## Required external verification

### Dev1
- Confirm stable commit hash containing required Phase 9.2/9.3/9.4 routes and evidence scope fields.
- Provide reachable backend address, safe local test sessions for MCH-011/MCH-018, and response examples for current schemas.
- Confirm status/action enum parity, role mapping and governance write contracts.
- Confirm whether channel ranking is backend-owned or app-owned.

### PO
- Confirm intended role/screen access and Analyze → Forecast → Evaluate → Recommend navigation.
- Approve maker-checker, no-action/wait, consent, audit and RM experience.
- Approve AI explanation tone, draft wording and citation presentation.
- Confirm what is shown as disabled vs Demo Preview in Alpha.

### BA
- Confirm Golden Dataset expected outputs for all four scenarios and KPI definitions.
- Supply/approve channel TCO inputs, automation rubric evidence and dated VPBank product/fee/SLA sources.

## Remaining Dev2 work after alignment

- Map approved API fields into the PO's final visual components; replace prototype-only values without redesigning the layout.
- Finish channel recommendation UI only after BA/PO comparison inputs are available.
- Connect Maker-Checker/Consent UI only after Dev1 confirms stable routes and permission semantics.
- Run real browser E2E, Live API, cross-merchant negative tests and clean-environment setup.
- Finalize README and demo evidence against the final commit hash.
