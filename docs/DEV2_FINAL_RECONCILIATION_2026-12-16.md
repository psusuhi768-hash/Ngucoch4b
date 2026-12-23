# Dev2 Final Reconciliation — 2026-12-16

## Baseline
- Source baseline: `NICHE_Dev2_Defect_Fixes_2026-12-15.zip`.
- Dev2 source checkpoint/base SHA: `c45edf6469e411519e19fc2e54722d9d06628fba`. This is the existing Dev2 checkpoint, not a newly created commit.
- Baseline regression before changes: 159 passed.
- This package preserves the baseline application, Governance Write adapters, Consent grant/withdraw, Backend investigation persistence, proposal version contract, current-version approvals, L1/L2 capabilities, US-06 handling, Watchlist integration, search focus restoration, Browser E2E, API v2.1 handover, and the original three regression test files.

## Ported changes
- INT-001: `reset_context()` recreates the downstream session keys after clearing tenant-bound state.
- INT-002: Integration Controls are in a Streamlit expander and the Streamlit header/padding are restored.
- INT-003: parent `streamlit:render` message validates source, object shape, type, args, and bridge_config without requiring `isStreamlitMessage`.
- Authenticated actor fields and merchant name are passed to the frontend from `/api/v1/me` and its authenticated merchant grants. The `/api/v1/me` grants are not overwritten by a second merchant catalogue request.
- Ageing mapping follows API v2.1 object schema and retains `UNKNOWN` as `Unknown Ageing`.
- Order Detail shows Evidence record count and distinct source table count.
- Existing backend match-rate denominator mapping is preserved.

## Behavioral fixtures
Captured API response fixtures for MCH-018 and MCH-011 are included under `tests/fixtures/api_v2_1_captures/`. Tests execute the frontend ageing mapper against those actual response payloads and verify UNKNOWN amounts (23,000 VND and 100,000 VND), order counts, totals, and backend match-rate denominators.

## Scope / limitations
No Backend Rule Engine or financial calculations were changed. Live LLM remains disabled and no Live Mode mock fallback was introduced. Live HTTP, Browser E2E, Governance Write against integration backend, Maker-Checker, Consent, RM, Audit, Export, and Joint UAT require the Dev1 integration environment and are not claimed as passed here.
