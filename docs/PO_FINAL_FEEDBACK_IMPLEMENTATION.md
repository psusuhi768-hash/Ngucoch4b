# PO Final Feedback — Dev2 implementation note (2026-12-14)

## Confirmed against Data Package fixtures

- ORD-02186: `IN_TRANSIT / NO_ACTION_WAIT`, expected net 120,990 VND, exposure 0, action amount null, approval levels 0, grace deadline 2026-12-03. Evidence refs include `merchant_provider_contracts:CTR-0210`, `payments:PAY-002183`, and `cod_shipments:SHP-000136`. Provider is GHTK.
- ORD-00047: `COD_NOT_REMITTED`, `CLAIM` 418,460 VND, expected payout 2026-09-14, grace deadline 2026-09-15, JNT. Dataset evidence IDs include `payments:PAY-000045`, `merchant_provider_contracts:CTR-0211`, and `cod_shipments:SHP-000003`. The order was placed 2026-09-02; shipment delivery is 2026-09-03. Keep the Engine's 56-business-day overdue result; Dev2 does not recalculate it.
- ORD-00373: duplicate capture, `REFUND` 931,000 VND, exposure -922,807 VND, G1, approval levels 2, `impacts_books=true`. Dataset has two completed VNPAY payment records `PAY-000368` and `PAY-000369`, each 931,000 VND gross and 922,807 VND net.
- ORD-01255: `STALE_FEE_SCHEDULE`, `JOURNAL_CORRECTION` 2,940 VND, exposure 0, approval levels 2, `impacts_books=true`. Dataset contains effective fee records 110 bps (`CTR-0118`) and 150 bps (`CTR-0119`), a 16/10/2026 payment, and settlement/bank records for 723,975 VND.

The PO-supplied example IDs `CTR-0210 / PAY-002183 / SHP-000136` belong to ORD-02186. They are not substituted into other cases; exact evidence refs are read from Backend fixtures.

## Implemented in Dev2

1. Prompt now permits LLM to repeat only exact amounts, dates, and identifiers found in the supplied Engine order/evidence input. Added a strict output check; an unsupported number/date/identifier causes deterministic Rule Engine fallback.
2. Validated LLM explanation is exposed separately as `ai_explanation`; authoritative Engine facts, action, amount, confidence, and evidence refs remain Backend-controlled.
3. `IN_TRANSIT / NO_ACTION_WAIT` bypasses the LLM and returns a completed informational wait state, with no proposal, no approval, no financial amount, and a reassuring explanation. It is not classified as `INCOMPLETE`.
4. Confidence badge has High/Medium/Low-Insufficient-Data wording and colors, without percentages or `(Prototype)`. Medium missing-source details are shown when Backend supplies them; Low remains approval-locked.
5. Evidence chips are populated from exact Backend `evidence_ref` strings, not reconstructed IDs.
6. Fallback uses a neutral `Giải thích chuẩn từ Rule Engine (Verified Fallback)` label and explanatory note.
7. UI consumes Backend `display_status`, `l2_checker_available`, `eligible_l2_checker_count` and `can_approve_l2` directly. It never infers Checker availability from approval history or user identities.
8. Mock Preview now binds the captured Data Client fixtures rather than leaving the stale static prototype scenario cards in place.

## Remaining integration dependency

Dev1 must confirm the authoritative proposal response field(s) for the assigned L2 Checker under US-06 and return the exact L2 assignment state. Dev2 currently recognizes common checker identity fields and does not create or assign a checker. Backend remains the source of truth.

## Verification limits

- Python tests are run locally; the exact result is recorded in `DEV2_TEST_REPORT.md`.
- Live API, browser end-to-end, and joint PO/Dev1 UAT have not been performed in this package build. Do not describe these as passed.


## Follow-up refinements requested by PO (14 Dec 2026)
- `_validate_prose_tokens` now accepts Vietnamese thousands grouping such as `418.460` and `931.000`, while comparing normalized digits against values present in Engine input/evidence. Unprovided values remain rejected.
- Medium missing-source UI now uses normalized `confidenceKey === 'MEDIUM'`.
- The `Verified Fallback` label is hidden for the valid `NO_ACTION_WAIT` system-wait state.
- Regression tests cover accepted grouped amounts, rejection of unsupported amounts, normalized Medium confidence rendering, and fallback-label suppression for NO_ACTION_WAIT.
