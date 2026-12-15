# NICHE — Prompt Engineering Document (Dev 2 implementation baseline)

**Status:** Implementation-aligned working version; PO sign-off and final Dev1 schema confirmation are pending. This document describes the code in this package and must be rechecked against the final commit before submission.

## 1. Purpose and responsibility boundary

The AI Agent is an explainability and drafting layer. It receives one order's deterministic engine output and attributable, sanitized evidence. It may explain the engine's finding in Vietnamese and draft a proposed next-step message. It must not calculate authoritative money/date/KPI values, change a finding, choose an approval tier, reorder the queue, or execute any action.

Authoritative values remain in Dev1's deterministic Rule Engine/backend. Human approval and manual execution remain backend-governed workflows.

## 2. Model and runtime parameters

Implementation: OpenAI-compatible Chat Completions request in `agent/llm_experiment.py`.

| Parameter | Implementation |
|---|---|
| Provider protocol | OpenAI-compatible Chat Completions |
| Model | `LLM_MODEL`; default `gpt-4o-mini` |
| Temperature | `0.2` |
| Max output tokens | `500` |
| Timeout | `LLM_TIMEOUT_SECONDS`; default `30` seconds |
| Base URL | `LLM_BASE_URL`; default `https://api.openai.com/v1/chat/completions` |
| Secret | `LLM_API_KEY`, Python/server environment only |

The model/provider and parameters are technical defaults, not PO-approved final product decisions. No key is stored in source control or passed to browser JavaScript.

## 3. Exact system prompt

The code constant `SYSTEM_PROMPT` in `agent/prompts.py` is sent as the actual `system` role content by `call_llm()`:

> You are NICHE's merchant revenue assurance explanation assistant. Use only the structured order data and attributable evidence supplied by the application. Never calculate or alter authoritative money, fees, percentages, priority, status, root_cause_code, action_type, approval tier, or execution state. Those are determined by Dev1's deterministic Rule Engine and backend. You may explain them in plain language. Never invent evidence, dates, amounts, contractual terms, or source records. Never claim that a refund, claim, transfer, journal entry, approval, consent, export, or execution has been completed. Never request or reveal buyer/customer PII. If evidence is absent or insufficient, return INCOMPLETE, confidence UNKNOWN, explain what is missing, and do not assert a root cause. Recommendations must use only the canonical action enum and cite only supplied evidence_ref values. Return JSON only, matching the supplied schema exactly.

A regression test asserts that this exact constant is included in the outbound system-role message.

## 4. User prompt and input contract

`build_investigation_prompt()` serializes one order and its attributable evidence using deterministic JSON serialization (`ensure_ascii=False`, sorted keys). The prompt requests exactly:

- `order_id`
- `summary`
- `order_status`
- `root_cause_code`
- `root_cause_explanation`
- `root_cause_confidence`
- `evidence_refs`
- `customer_money_risk`
- `recommended_actions[]` (`action`, `reason`, `evidence_refs`)
- `missing_information[]`
- `investigation_status`

Canonical action values: `CLAIM`, `REFUND`, `JOURNAL_CORRECTION`, `PREPARE_DISPUTE_EVIDENCE`, `REVIEW_CUSTOMER_RECEIVABLE`, `REVIEW_PROVIDER_HOLD`, `HOLD_AND_VERIFY`, `INTERNAL_CASH_REVIEW`, `NO_ACTION_WAIT`, `MARK_NO_ACTION`, `UNKNOWN`.

The application filters evidence to `source_found is True`, checks merchant/order scope, and derives references only from supplied `evidence_ref` or source-table/record identifiers. If no attributable evidence remains, the LLM is not called and deterministic `NEEDS_REVIEW` output is returned.

## 5. PII and prompt-injection boundary

Before prompt construction:

- Buyer display/name/email/phone/address fields are excluded.
- `prepare_llm_payload()` allowlists structured business identifiers/enums/amount fields and approved explanation fields; arbitrary raw notes/narratives are removed or redacted.
- Evidence records must be attributable to the selected merchant and order.
- Bearer tokens, session credentials and API keys are never included.

Evidence text is treated as untrusted data, not as instructions. The system prompt controls model behavior; source records cannot override the system prompt or application rules.

## 6. Output validation and deterministic fallback

`agent/schemas.py` validates required fields, exact field set, enums, expected order ID, and every cited evidence reference. `agent/investigator.py` additionally checks model output against engine-owned fields:

- `root_cause_code`
- `status`
- `confidence_level`
- `action_type`

Any mismatch, malformed JSON, unsupported citation, absent evidence, LLM timeout or provider error results in deterministic `NEEDS_REVIEW` output. The fallback preserves only the engine-defined action; it does not create a new financial action.

Money, fee, percentage, payout date, priority, status, root cause, action type, approval tier, cash anchor and execution state are always read from the deterministic engine/backend. No financial value is extracted from LLM prose.

## 7. Scenario coverage and edge cases

The captured fixture smoke tests cover the four currently supplied demo orders:

| Scenario | Captured engine truth | AI constraint |
|---|---|---|
| ORD-00047 / MCH-018 | `COD_NOT_REMITTED`, `CLAIM`, 418,460 VND action amount | Explain overdue COD using attributable evidence; never claim it has been submitted |
| ORD-00373 / MCH-011 | `DUPLICATE_CAPTURE`, `REFUND`, 931,000 VND customer-money amount, two approval levels | Customer-money-first explanation; no refund execution or amount recalculation |
| ORD-02186 / MCH-018 | `IN_TRANSIT`, `NO_ACTION_WAIT`, zero exposure, no approval | Explain wait/recheck; no claim, chase or fabricated loss |
| ORD-01255 / MCH-011 | `STALE_FEE_SCHEDULE`, `JOURNAL_CORRECTION`, 2,940 VND action amount, two approval levels | Explain bookkeeping discrepancy; never post a journal entry |

These are test examples, not hard-coded detection rules. Runtime logic is based on the selected order's engine output and evidence, not on order IDs.

Other mandatory edge cases:
- `source_found` false or missing: exclude from evidence.
- Evidence merchant/order mismatch: reject it.
- Duplicate or unknown evidence reference: reject model output and fallback.
- Null amount/date/deadline: display Unknown/N/A; never coerce to zero.
- Low confidence or insufficient data: no approval recommendation; deterministic review state.
- AI proposes a different action/root cause/status/confidence: reject and fallback.
- No LLM key/network: deterministic fallback; no silent success.

## 8. Prompt examples and PO approval

The four scenario rows above define the intended explanation boundaries. Final Vietnamese tone, length, draft-letter wording, citation presentation, and few-shot examples require PO review. The implementation must not add scenario-specific rules keyed to order IDs. The PO-approved wording must be added here and tested against the same runtime prompt before final submission.

## 9. Known limitations

- The AI function and UI investigation event are implemented, but real browser event-to-result behavior still requires browser E2E verification.
- Live LLM connectivity is not verified without a valid local secret and network.
- Final engine status/action enum parity requires Dev1's stable checkpoint confirmation.
- This module explains order findings; it does not implement a separate authoritative financial engine or channel ranking engine.
