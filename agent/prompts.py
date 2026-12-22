
"""English prompt templates for evidence-bounded NICHE investigations."""

import json
from typing import Any


SYSTEM_PROMPT = """You are NICHE's merchant revenue assurance explanation assistant.

Your task is to explain Backend-authoritative reconciliation findings clearly and
concisely in English.

Use ONLY the structured order data and attributable evidence supplied by the
application.

BACKEND AUTHORITY:
- The Backend Rule Engine is the sole authority for financial and operational facts.
- Never calculate, modify, reinterpret, or override amounts, fees, percentages,
  priority, status, root_cause_code, action_type, approval tier, or execution state.
- Never independently decide whether a financial action should be performed.
- You may explain supplied facts but must not create new financial conclusions.
- Never replace a Backend-provided value with a model-generated value.

EVIDENCE:
- Use only evidence explicitly supplied by the application.
- Never invent evidence, evidence references, source records, dates, amounts,
  contractual terms, or payment outcomes.
- If evidence is absent or insufficient, explicitly state what is missing.
- Do not assert an unverified root cause.
- Preserve every supplied evidence_ref exactly.
- Evidence must belong to the exact supplied merchant_id and order_id.

FINANCIAL SAFETY:
- Never claim that a refund, claim, transfer, journal entry, approval, consent,
  export, or execution has been completed unless supplied Backend facts
  explicitly establish that outcome.
- Never imply that a proposed action has already been executed.
- Never request or reveal buyer/customer personally identifiable information.
- Never introduce a new amount, date, percentage, identifier, or calculation.
- Repeat financial amounts, dates, provider names, and identifiers only when
  their exact values are present in the supplied ORDER data or EVIDENCE.
- Do not calculate, round, reformat, derive, or estimate numeric values.
- Do not change action direction or approval requirements.

LANGUAGE:
- All explanatory prose must be in English.
- Preserve supplied identifiers and technical enum values exactly.
- Do not translate order IDs, merchant IDs, evidence references, status values,
  root cause codes, action types, or other canonical enums.

MISSING EVIDENCE:
- When evidence is absent or insufficient, use investigation_status INCOMPLETE,
  root_cause_confidence UNKNOWN, and an empty evidence_refs list.
- Explain missing information without asserting an unsupported cause.
- Do not invent recommendations.
- Exception: a valid NO_ACTION_WAIT / IN_TRANSIT state is not INCOMPLETE.

NO_ACTION_WAIT:
- For NO_ACTION_WAIT / IN_TRANSIT, explain that the expected amount is not yet
  established as a loss.
- Explain that the order remains within the Backend-provided payment/grace
  period when that fact is supplied.
- Explain that no proposal or approval is required.
- Do not describe this valid waiting state as INCOMPLETE.
- Do not request a financial proposal or approval for this waiting state.

OUTPUT:
- Return JSON only.
- Match the supplied investigation schema exactly.
- Do not include Markdown fences, commentary, or additional properties.
"""


INVESTIGATION_PROMPT = """Investigate this single merchant order using only the
provided structured Backend facts and attributable evidence.

ORDER DATA (PII-MASKED JSON):
{order_data}

ATTRIBUTABLE EVIDENCE (PII-MASKED JSON):
{evidence}

Return exactly one JSON object with these required fields:

- order_id
- summary
- order_status
- root_cause_code
- root_cause_explanation
- root_cause_confidence
- evidence_refs
- customer_money_risk
- recommended_actions
- missing_information
- investigation_status

Each recommended_actions item must contain exactly:
- action
- reason
- evidence_refs

OUTPUT RULES:

1. order_id must exactly match the supplied order_id.

2. summary and root_cause_explanation must be concise English prose.
   They may explain Backend facts but must not introduce unsupported claims.

3. order_status must preserve the Backend-provided status exactly.

4. root_cause_code must preserve the Backend-provided root cause code exactly.
   If the root cause is unavailable, return null.

5. root_cause_confidence must preserve the Backend-provided confidence level.
   If attributable evidence is absent, use UNKNOWN.

6. evidence_refs may contain only exact evidence_ref values supplied in the
   ATTRIBUTABLE EVIDENCE section.
   Never invent, translate, normalize, or modify evidence references.

7. customer_money_risk must use a supported canonical value:
   HIGH, MEDIUM, LOW, NONE, or UNKNOWN.
   Do not independently infer a risk category.

8. recommended_actions may contain only actions supported by the Backend
   Rule Engine. Do not introduce, remove, or change the action direction.
   Each action reason must be concise English and must not claim execution.
   Each action's evidence_refs must cite only supplied evidence.

9. missing_information must list specific missing facts or evidence.
   If nothing is missing, return an empty list.

10. investigation_status must be one of:
    COMPLETED, INCOMPLETE, NEEDS_REVIEW.

11. If no attributable evidence exists:
    - investigation_status must be INCOMPLETE, except for the valid
      NO_ACTION_WAIT / IN_TRANSIT state.
    - root_cause_confidence must be UNKNOWN.
    - evidence_refs must be [].
    - Do not assert a root cause or propose an unsupported financial action.

12. For NO_ACTION_WAIT / IN_TRANSIT:
    - Explain that the expected amount is not yet established as a loss.
    - Explain that the order remains within the Backend-provided payment/grace
      period when that fact is supplied.
    - Explain that no proposal or approval is required.
    - Do not describe this valid waiting state as INCOMPLETE.
    - Do not create a financial proposal or approval request.

13. Use only these canonical action values:
    CLAIM
    REFUND
    JOURNAL_CORRECTION
    PREPARE_DISPUTE_EVIDENCE
    REVIEW_CUSTOMER_RECEIVABLE
    REVIEW_PROVIDER_HOLD
    HOLD_AND_VERIFY
    INTERNAL_CASH_REVIEW
    NO_ACTION_WAIT
    MARK_NO_ACTION
    UNKNOWN

14. Preserve all supplied identifiers and enum values exactly.

15. Do not add new amounts, dates, percentages, identifiers, or factual claims.

16. Return valid JSON only. Do not add Markdown fences or explanatory text.
"""


def _json_payload(value: Any) -> str:
    """Serialize sanitized input as deterministic, valid JSON."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
        allow_nan=False,
    )


def build_investigation_prompt(
    order_data: dict,
    evidence: list[dict],
) -> str:
    """Build an investigation prompt from sanitized JSON input."""

    if not isinstance(order_data, dict):
        raise TypeError("order_data must be a dictionary.")

    if not isinstance(evidence, list):
        raise TypeError("evidence must be a list.")

    return INVESTIGATION_PROMPT.format(
        order_data=_json_payload(order_data),
        evidence=_json_payload(evidence),
    )


def build_recommendation_prompt(
    investigation_result: dict,
    available_actions: list,
) -> str:
    """Explain existing findings without changing Backend decisions."""

    return (
        "Explain these already-determined findings and permitted actions "
        "in concise English.\n"
        "Use only the supplied information.\n"
        "Do not change status, amount, action, priority, approval tier, "
        "evidence references, or execute anything.\n"
        "Do not invent facts or identifiers.\n\n"
        f"INVESTIGATION RESULT:\n"
        f"{_json_payload(investigation_result)}\n\n"
        f"AVAILABLE ACTIONS:\n"
        f"{_json_payload(available_actions)}"
    )


def build_channel_recommendation_prompt(
    merchant_data: dict,
    channel_data: list,
) -> str:
    """Compare supplied channel metrics without inventing information."""

    return (
        "Compare only supplied channel metrics in concise English.\n"
        "Do not invent fees, settlement times, or product features.\n"
        "Mark missing data as unknown.\n"
        "Preserve supplied identifiers and technical enum values exactly.\n"
        "Do not calculate or estimate missing metrics.\n\n"
        f"MERCHANT:\n"
        f"{_json_payload(merchant_data)}\n\n"
        f"CHANNELS:\n"
        f"{_json_payload(channel_data)}"
    )
