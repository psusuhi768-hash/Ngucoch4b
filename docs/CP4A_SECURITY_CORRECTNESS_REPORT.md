# NICHE Dev2 — CP4A Security & Correctness Report

**Input:** `NICHE_Dev2_pre_integration_checkpoint3.zip`  
**Scope:** P0 correctness/security fixes from Dev1 master review.  
**Mode:** local unit/regression verification; no Live backend or browser runtime available in this build environment.

## Changed files

- `agent/pii_masking.py` — replaced broad recursive scrub with explicit allowlist projection; arbitrary `*_id`, buyer fields, nested free text, account identifiers and unknown fields are dropped. Evidence facts/source values are separately allowlisted.
- `agent/investigator.py` — separates `engine_facts` from non-authoritative `ai_explanation`; requires exact evidence scope and `source_found=true`; rejects unsupported status/root/action/confidence and factual free-text claims; deterministic Vietnamese fallback; no actionable claim/refund/journal draft without attributable evidence; NO_ACTION_WAIT remains non-proposal.
- `agent/schemas.py` — canonical status/action enum validation and stronger COMPLETED requirements.
- `agent/prompts.py` — Vietnamese concise explanation instruction and prohibition on numeric/date/status/action claims in model prose.
- `services/data_client.py` — Live evidence must carry exact merchant/order scope; no scope rewriting or nested-order fallback in Live; explicit mock-only captured wrapper adapter; mock order lookup falls back to scoped `orders.json` when detail fixture is absent.
- `agent/channel_recommendations.py` — numeric metrics must be finite and non-bool; existing range/gate validation rejects invalid negative/range/rubric values.
- `app.py` — clear old order AI/evidence/proposal state before new select/investigation; purge protected state on 403 and invalidate session on 401; bound event acknowledgement cache.
- Regression tests in `tests/test_pii_masking.py`, `tests/test_investigator.py`, `tests/test_data_client.py`, `tests/test_channel_recommendations.py`, `tests/test_dev2_demo_scenarios.py`.

## Test results

| Check | CP3 baseline | CP4A actual |
|---|---:|---:|
| Python tests | 69 passed | 87 passed |
| Python compilation | Pass | Pass (`compileall`) |
| JavaScript syntax | Pass | Pass (Node syntax check; frontend source unchanged) |
| ZIP integrity | Pass | Pass (`unzip -t`) |

The first regression run after patching had 8 failures; these exposed mismatched legacy test expectations and a missing evidence projection path. Both code and tests were corrected. Final current suite: **85 passed**.

## P0 status

| Issue | Status | Notes |
|---|---|---|
| P0-01 AI hallucinated amount/action/date/root/status in prose | Fixed with fail-closed prose checks and deterministic engine facts | Numeric/date/action/status claims rejected; factual UI text comes from deterministic Vietnamese template. |
| P0-02 Raw PII to model | Fixed at payload construction | Strict allowlist, not regex-only masking. Prompt-level tests inspect final prompt. |
| P0-03 Evidence scope rewrite/fallback | Fixed | Live exact-scope fail-closed; mock wrapper compatibility is explicitly mock-only. |
| P0-04 Action/evidence gating | Fixed in investigator | No evidence means no actionable claim/refund/journal recommendation. Engine action remains separately in `engine_facts`. |
| P0-05 Stale order/session context | Partially fixed | Order changes clear prior result before fetch; 401/403 purge protected state; event cache bounded. Browser pending-request invalidation and full browser state reset still require runtime E2E. |
| P0-06 NaN/Infinity channel score | Fixed | `math.isfinite`, bool exclusion, bounds/rubric/TCO checks. |

## Verification limits / not claimed

- Browser E2E: **NOT VERIFIED** (Streamlit/browser runtime unavailable here).
- Live API integration: **NOT VERIFIED** (only Phase 9.1 capture ZIP is present; no running Dev1 backend/session token).
- Phase 9.2–9.5 endpoint compatibility: **NOT VERIFIED** against a stable pushed commit.
- P0-05 full stale asynchronous response invalidation: not proven by unit tests/browser execution.
- P1 frontend PO layout binding, Governance UI, RM diagnostics context and full Channel API remain outside CP4A.

## Required Dev1 input

1. Stable pushed commit hash for Phase 9.4 or 9.5 and regression evidence.
2. Confirm exact Phase 9.4 evidence response scope and source shape, including empty-list semantics.
3. Confirm canonical `status` enum values and whether `MARK_NO_ACTION` may appear as an engine action before Phase 9.5 is stable.
4. Provide a disposable local demo session/token procedure and a stable backend launch checkpoint for Live Read smoke tests.

## PO/BA decisions

No new PO/BA decision is required for CP4A security fixes. Keep pending the existing decisions on UI wording, Forecast placement, Consent terms version, role mapping and channel recommendation/TCO eligibility.

## Next step

CP4B stable Backend handover, then CP5 Live Read smoke tests. Do not enable Governance writes until Dev1 confirms the corresponding backend phase and capability flags.
