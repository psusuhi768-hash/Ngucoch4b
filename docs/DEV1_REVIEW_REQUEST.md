# Dev1 review request — Dev2 pre-integration checkpoint

Please review this package as a code checkpoint, not as a claim of full integration.

## What Dev2 added in this checkpoint
- Scenario-level Mock workflow tests for all four captured orders and two merchant views.
- Deterministic channel scoring helper implementing BA RULE-23..26 gates and weights; missing data remains unranked.
- Updated Prompt Engineering Document with exact runtime system prompt, parameters, PII boundary, output validator, fallback behavior and four scenario constraints.
- Updated README and pre-PO/pre-integration handover.

## Please confirm
1. Latest stable backend commit hash and which Phase 9.2/9.3/9.4 routes are included.
2. Actual response schema for evidence scope fields and nullable buyer display behavior.
3. Current canonical order status/action/confidence enums and any changes since Phase 9.1 captures.
4. Whether channel recommendation scoring should remain in Dev2 application code or move to backend; confirm ownership of automation rubric/TCO inputs.
5. Session role/merchant-grant semantics and test session availability for MCH-011/MCH-018.
6. Whether any bridge event or payload fields need to change before browser E2E and Live Read API testing.

## Verification boundaries
Local pytest validates Dev2 Python logic against captured fixtures. It does not validate Dev1 backend, browser runtime, Live API, real LLM provider connectivity or final PO UX. Those must be tested with the stable backend and approved UX.
