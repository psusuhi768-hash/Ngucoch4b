# Hack4Biz — API Contract v1.0 (DRAFT)
Date: 2026-12-09. Status: pending approval by both developers and BA/PO where relevant.
This document is an initial integration contract, not a completed API specification or evidence of implementation. Changes must be agreed and committed before consumers change their code.

## Common conventions
- Prefix `/api/v1`; JSON request/response; snake_case keys.
- VND integer; dates YYYY-MM-DD; timestamps include Vietnam offset +07:00. Snapshot cut-off: 2026-12-02T23:59:59+07:00.
- `null` means unknown/not applicable; 0 means known zero. Do not treat unknown actual receipts as zero. Percentage values use 0–100, not 0–1.
- Merchant access must be verified server-side against the authenticated actor; merchant_id is not authentication. Demo authentication mechanism and role mapping require agreement before integration. Never use a frontend selector as access control.
- No buyer names, phone numbers, addresses or unmasked free text in AI inputs/logs/evidence returned to AI. Read-only AI tools are scoped to the authorized merchant.

## Read endpoints — Data & Rule Engine (Nguyen)
| Method | Path | Response |
|---|---|---|
| GET | /api/v1/merchants | Array of authorized merchant summaries (at least merchant_id, merchant_name) |
| GET | /api/v1/merchants/{merchant_id}/summary | MerchantSummary |
| GET | /api/v1/merchants/{merchant_id}/channels | Array of channel metrics |
| GET | /api/v1/merchants/{merchant_id}/orders | Array of OrderDetail; optional pagination/filter contract TBD |
| GET | /api/v1/merchants/{merchant_id}/exceptions | Array of OrderDetail with unresolved findings |
| GET | /api/v1/merchants/{merchant_id}/orders/{order_id} | OrderDetail |
| GET | /api/v1/merchants/{merchant_id}/orders/{order_id}/evidence | Array of Evidence |

The example schemas below are proposed, not frozen. The existing order and summary field names are preserved from the team discussion. Confirm semantics and nullable fields with BA before coding against them.

### OrderDetail
| Field | JSON type | Meaning |
|---|---|---|
| order_id, merchant_id, channel, payment_method | string | Identifiers and source channel/method |
| provider | string/null | Provider label, if identified |
| customer_paid_vnd | integer/null | Actual successful customer collections (avoid counting failed attempts; duplicate captures may exceed the amount due) |
| contractual_fee_vnd | integer/null | Contractual processing fee; confirm whether other deductions need separate fields |
| expected_net_vnd | integer/null | Contractual net per Appendix A |
| actual_received_vnd | integer/null | Attributable confirmed merchant receipts by cut-off; null if insufficient evidence |
| difference_vnd | integer/null | expected_net_vnd minus actual_received_vnd if both known; raw difference, not loss |
| expected_payout_date | string/null | Expected settlement date per Appendix A |
| as_of_date | string | 2026-12-02 for sandbox |
| status | string | Primary display status; precedence to be agreed |
| open_exposure_vnd | integer/null | Unresolved merchant exposure; exclude valid in-transit balances; avoid double counting |
| customer_money_due_vnd | integer/null | Customer refund obligation, separate from merchant exposure |
| root_cause_code | string/null | Code from root_causes.csv (or documented mapping) |
| priority | string | Proposed HIGH/MEDIUM/LOW/NONE; customer-money first regardless of amount |
| evidence | array | Evidence references, sanitized |
| findings | array | Proposed multi-finding extension; see below |

Proposed Status values: MATCHED, IN_TRANSIT, OVERDUE, SHORT_PAYMENT, EXCESS_PAYMENT, DUPLICATE_CAPTURE, REFUND_PENDING, BOOK_MISMATCH, NEEDS_REVIEW, NO_CAPTURE. They are not the official root cause catalogue. Multiple findings may coexist. Primary status selection, cancellation/refund accounting and tolerance require BA agreement.

Proposed Evidence shape: `{ "source_table": "payments", "record_id": "synthetic-id", "facts": {} }`. Use allowlisted structured facts and real source record keys in live mode. Do not pass buyer PII or raw free text. Proposed Finding shape: `{ "finding_id": "...", "status": "...", "root_cause_code": null, "open_exposure_vnd": null, "customer_money_due_vnd": null, "evidence": [] }`. These extensions need review.

### MerchantSummary
See `mocks/merchant_summary.json` for initial field names. All money fields are integer/null, counts integer, ratios and duration number/null. `expected_revenue_vnd` means expected contractual net in this draft, not GMV. Confirm match-rate denominator, treatment of non-captured orders, actual vs contractual fees, non-sales credits and settlement-speed population with BA. Add ageing buckets, unresolved difference measures and customer-money totals before freezing. Define per-channel metrics with channel, provider and/or payment_method grouping agreed with BA; no invented fee data.

### Error contract (proposed)
200 success; 400 invalid request; 401 unauthenticated; 403 unauthorized; 404 missing resource; 422 validation failure; 500 server error. Use a stable shape such as `{"error":{"code":"VALIDATION_ERROR","message":"Invalid request"}}`. No private data or stack traces in responses. FastAPI default error shape must be normalized or agreed before freeze.

## Application endpoints — AI & Application developer
Proposed paths, pending schema and security agreement:
- POST /api/v1/merchants/{merchant_id}/orders/{order_id}/investigations — create evidence-based AI investigation, not a financial action.
- POST /api/v1/merchants/{merchant_id}/proposals — record proposal; server derives approval requirements from verified amounts/type, never trusts LLM or UI.
- POST /api/v1/merchants/{merchant_id}/proposals/{proposal_id}/approvals — record named approval by authorized human; distinct second approver when required.
- GET /api/v1/merchants/{merchant_id}/channel-recommendations — evidence-based recommendation and conditional VPBank alternative.
- POST /api/v1/merchants/{merchant_id}/consents — record purpose-specific merchant consent.
- GET /api/v1/merchants/{merchant_id}/audit — authorized audit history.
No endpoint executes refunds, claims, chargeback responses, journal entries or write-offs. Approving a proposal does not execute it. All writes require server-side authorization. Agree how app routes are mounted in the shared FastAPI service and who owns application bootstrap to avoid duplicate files.

## Integration rules
Use a Data Client with mock mode and real API mode. Mock files are synthetic examples only; never present them as actual reconciliation or demo evidence. Use the same response schema in both modes. Validate schemas, merchant isolation, null handling and errors. Add actual evidence from the engine, not from hard-coded order IDs.

## Freeze checklist
- Both developers accept endpoint names, field names, types, and ownership.
- BA approves definitions, tolerances, fee/date logic, priority and channel ranking.
- PO approves UI flow and approval/consent acceptance criteria.
- Define remaining list/channel/ageing/finding/evidence schemas, app endpoint schemas, auth roles and error shape.
- Agree and test mock fixtures; commit reviewed revision and record changes in dev_handover.md.
