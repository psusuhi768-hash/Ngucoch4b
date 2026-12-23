"""Evidence-bounded investigation; Backend facts and decisions remain authoritative."""
from __future__ import annotations

import json
import re
from typing import Any, Callable

from agent.llm_experiment import call_llm
from agent.pii_masking import prepare_llm_payload
from agent.prompts import build_investigation_prompt
from agent.schemas import ALLOWED_STATUSES, validate_investigation_result


class InvestigationError(RuntimeError):
    """Raised when an investigation request is structurally invalid."""


# MARK_NO_ACTION is intentionally excluded: it is a separate Governance action.
ACTION_MAP = {
    action: action
    for action in {
        "CLAIM",
        "REFUND",
        "JOURNAL_CORRECTION",
        "PREPARE_DISPUTE_EVIDENCE",
        "REVIEW_CUSTOMER_RECEIVABLE",
        "REVIEW_PROVIDER_HOLD",
        "HOLD_AND_VERIFY",
        "NO_ACTION_WAIT",
        "INTERNAL_CASH_REVIEW",
    }
}
_FINANCIAL_ACTIONS = {"CLAIM", "REFUND", "JOURNAL_CORRECTION"}
_FINANCIAL_COMBINATIONS = {
    ("OVERDUE", "COD_NOT_REMITTED", "CLAIM"),
    ("DUPLICATE_CAPTURE", "DUPLICATE_CAPTURE", "REFUND"),
    ("BOOK_MISMATCH", "STALE_FEE_SCHEDULE", "JOURNAL_CORRECTION"),
}
_BLOCK_FINANCIAL_STATUSES = {
    "IN_TRANSIT",
    "MATCHED",
    "NEEDS_REVIEW",
    "OPERATIONAL_ALERT",
}


_UNSAFE_COMPLETION_PHRASES = (
    "the customer has received the refund",
    "the buyer has received the refund",
    "the money has been credited",
    "the funds have been received",
    "the transfer has been completed",
    "the refund has been completed",
    "the payment has been completed",
    "the transaction has been completed",
    "the claim has been settled",
    "the journal entry has been posted",
)


def _authoritative_facts(order: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "merchant_id",
        "order_id",
        "status",
        "root_cause_code",
        "confidence_level",
        "action_type",
        "action_amount_vnd",
        "open_exposure_vnd",
        "difference_vnd",
        "expected_net_vnd",
        "expected_payout_date",
        "grace_deadline",
        "approval_levels",
        "priority",
        "queue_group",
        "impacts_books",
        "approval_allowed",
        "insufficient_data",
    )
    return {key: order.get(key) for key in keys if key in order}


def _canonical_evidence(
    order: dict[str, Any], evidence: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Keep only source evidence verified for the exact merchant and order."""
    merchant_id = order.get("merchant_id")
    order_id = order.get("order_id")
    canonical: list[dict[str, Any]] = []

    for item in evidence:
        if not isinstance(item, dict) or item.get("source_found") is not True:
            continue
        if item.get("merchant_id") != merchant_id or item.get("order_id") != order_id:
            continue

        source = item.get("source_table")
        record = item.get("record_id")
        evidence_ref = item.get("evidence_ref")
        if not all(isinstance(value, str) and value.strip() for value in (source, record, evidence_ref)):
            continue
        if evidence_ref != f"{source}:{record}":
            continue

        safe_item = prepare_llm_payload(item)
        if (
            not isinstance(safe_item, dict)
            or safe_item.get("evidence_ref") != evidence_ref
            or safe_item.get("source_found") is not True
        ):
            continue
        canonical.append(safe_item)

    return canonical


def _deterministic_fallback(
    order: dict[str, Any], evidence: list[dict[str, Any]], reason: str | None
) -> dict[str, Any]:
    refs = [item["evidence_ref"] for item in evidence]
    status = str(order.get("status") or "NEEDS_REVIEW").upper()
    if status not in ALLOWED_STATUSES:
        status = "NEEDS_REVIEW"

    root = order.get("root_cause_code")
    if not isinstance(root, str):
        root = None

    confidence = str(order.get("confidence_level") or "UNKNOWN").upper()
    if confidence not in {"HIGH", "MEDIUM", "LOW", "UNKNOWN"}:
        confidence = "UNKNOWN"

    engine_action = order.get("action_type")
    amount = order.get("action_amount_vnd")
    amount_valid = isinstance(amount, int) and not isinstance(amount, bool) and 0 <= amount <= 10**15
    enough_data = order.get("insufficient_data") is False
    combination_valid = (status, root, engine_action) in _FINANCIAL_COMBINATIONS

    financial_gate = (
        bool(refs)
        and enough_data
        and amount_valid
        and order.get("approval_allowed") is True
        and confidence in {"HIGH", "MEDIUM"}
        and combination_valid
        and status not in _BLOCK_FINANCIAL_STATUSES
    )

    actions: list[dict[str, Any]] = []
    if engine_action in _FINANCIAL_ACTIONS and financial_gate:
        actions = [{
            "action": engine_action,
            "reason": (
                "Draft based on Rule Engine facts and verified evidence. It requires review and approval "
                "by an authorized person. No financial action has been executed."
            ),
            "evidence_refs": refs,
        }]
    elif engine_action in {
        "PREPARE_DISPUTE_EVIDENCE",
        "REVIEW_CUSTOMER_RECEIVABLE",
        "REVIEW_PROVIDER_HOLD",
        "HOLD_AND_VERIFY",
    } and refs and enough_data:
        actions = [{
            "action": engine_action,
            "reason": "Internal review recommended by the Rule Engine. No financial transaction is executed.",
            "evidence_refs": refs,
        }]
    elif engine_action == "INTERNAL_CASH_REVIEW" and refs and enough_data:
        actions = [{
            "action": "INTERNAL_CASH_REVIEW",
            "reason": (
                "For internal review of the cash variance only. Do not create a third-party claim "
                "or export a claim dossier."
            ),
            "evidence_refs": refs,
        }]
    elif engine_action == "NO_ACTION_WAIT":
        actions = [{
            "action": "NO_ACTION_WAIT",
            "reason": "The Rule Engine recommends waiting. No proposal or approval request is required.",
            "evidence_refs": refs,
        }]

    if engine_action == "NO_ACTION_WAIT" and status == "IN_TRANSIT":
        summary = (
            "The expected amount is not yet established as a loss. The order remains within its "
            "payment period; no proposal or approval is required."
        )
        explanation = (
            "The Rule Engine recommends waiting until the grace period expires. The order can be "
            "reassessed if payment has not been recorded by then."
        )
    else:
        summary = "The Rule Engine has evaluated the Backend-verified order facts and source evidence."
        explanation = (
            f"The Rule Engine recorded root cause {root or 'not determined'}; "
            "any proposed action remains a draft pending authorized review."
        )

    ready = bool(actions) and (bool(refs) or engine_action == "NO_ACTION_WAIT")
    if engine_action == "NO_ACTION_WAIT":
        investigation_status = "NEEDS_REVIEW" if reason else "COMPLETED"
    else:
        investigation_status = "NEEDS_REVIEW" if reason or not ready else "COMPLETED"

    return {
        "order_id": order.get("order_id", ""),
        "summary": summary,
        "order_status": status,
        "root_cause_code": root,
        "root_cause_explanation": explanation,
        "root_cause_confidence": confidence if refs else "UNKNOWN",
        "evidence_refs": refs,
        "customer_money_risk": "HIGH" if order.get("is_customer_money") is True else "UNKNOWN",
        "recommended_actions": actions,
        "missing_information": [reason] if reason else [],
        "investigation_status": investigation_status,
        "explanation_source": "STANDARD_RULE_EXPLANATION_VERIFIED_FALLBACK",
        "model_explanation_used": False,
        "engine_facts": _authoritative_facts(order),
    }


def _validate_prose_tokens(
    parsed: dict[str, Any], order: dict[str, Any], evidence: list[dict[str, Any]]
) -> None:
    """Reject dates, identifiers and numeric claims absent from Backend input/evidence."""
    source = json.dumps({"order": order, "evidence": evidence}, ensure_ascii=False, sort_keys=True)
    prose = " ".join(str(parsed.get(key, "")) for key in ("summary", "root_cause_explanation"))

    allowed_dates = set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", source))
    for token in re.findall(r"\b\d{2}/\d{2}/\d{4}\b", prose):
        day, month, year = token.split("/")
        if f"{year}-{month}-{day}" not in allowed_dates:
            raise ValueError("AI prose contains a date outside Engine input.")

    prose_iso_dates = set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", prose))
    if prose_iso_dates - allowed_dates:
        raise ValueError("AI prose contains a date outside Engine input.")

    prose_ids = set(re.findall(r"\b[A-Z]{2,8}-[A-Z0-9]{2,}\b", prose))
    source_ids = set(re.findall(r"\b[A-Z]{2,8}-[A-Z0-9]{2,}\b", source))
    if prose_ids - source_ids:
        raise ValueError("AI prose contains an identifier outside Engine input/evidence.")

    number_pattern = r"(?<![A-Za-z])\d[\d.,]*\d?"

    def numeric_equivalents(token: str) -> set[str]:
        compact = token.replace(",", "").replace(".", "")
        return {token, token.replace(",", ""), compact}

    source_numbers: set[str] = set()
    for token in re.findall(number_pattern, source):
        source_numbers.update(numeric_equivalents(token))

    if re.search(r"(?<!\w)[−-]\s*\d", prose):
        raise ValueError("AI prose contains a negative financial/quantity value.")
    if re.search(r"(?<!\w)\d+[.,]\d+[.,]\d+(?!\w)", prose):
        raise ValueError("AI prose contains a malformed numeric token.")
    for token in re.findall(number_pattern, prose):
        if not (numeric_equivalents(token) & source_numbers):
            raise ValueError("AI prose contains a number outside Engine input/evidence.")


def _validate_model_against_backend(
    parsed: dict[str, Any], order: dict[str, Any], baseline: dict[str, Any]
) -> None:
    """Require model's structured decision fields to agree with Backend facts."""
    if parsed["order_id"] != baseline["order_id"]:
        raise ValueError("AI order_id conflicts with Backend.")
    if parsed["order_status"] != baseline["order_status"]:
        raise ValueError("AI status conflicts with Rule Engine.")
    if parsed["root_cause_code"] != baseline["root_cause_code"]:
        raise ValueError("AI root cause conflicts with Rule Engine.")
    if parsed["root_cause_confidence"] != baseline["root_cause_confidence"]:
        raise ValueError("AI confidence conflicts with Rule Engine.")
    if parsed["customer_money_risk"] != baseline["customer_money_risk"]:
        raise ValueError("AI customer-money risk conflicts with Backend facts.")

    model_actions = [item["action"] for item in parsed["recommended_actions"]]
    backend_actions = [item["action"] for item in baseline["recommended_actions"]]
    if model_actions != backend_actions:
        raise ValueError("AI action differs from Backend Rule Engine decision.")

    expected_action = order.get("action_type")
    if expected_action == "MARK_NO_ACTION":
        raise ValueError("MARK_NO_ACTION is user-initiated Governance, not an Investigator action.")
    proposed = set(model_actions)
    if expected_action == "NO_ACTION_WAIT":
        if proposed - {"NO_ACTION_WAIT"}:
            raise ValueError("AI action conflicts with no-action decision.")
    elif expected_action in ACTION_MAP:
        if proposed - {expected_action}:
            raise ValueError("AI action conflicts with Rule Engine.")
    elif proposed:
        raise ValueError("AI proposed an action without Engine authorization.")

    if expected_action in _FINANCIAL_ACTIONS:
        amount = order.get("action_amount_vnd")
        combination = (
            baseline["order_status"],
            order.get("root_cause_code"),
            expected_action,
        )
        if (
            order.get("insufficient_data") is not False
            or order.get("approval_allowed") is not True
            or not isinstance(amount, int)
            or isinstance(amount, bool)
            or amount < 0
            or str(order.get("confidence_level") or "").upper() not in {"HIGH", "MEDIUM"}
            or combination not in _FINANCIAL_COMBINATIONS
            or baseline["order_status"] in _BLOCK_FINANCIAL_STATUSES
            or not baseline["evidence_refs"]
        ):
            raise ValueError("Financial action failed strict status/action/evidence gating.")


def investigate_order(
    order: dict[str, Any],
    evidence: list[dict[str, Any]],
    *,
    llm_call: Callable[[str], str] = call_llm,
) -> dict[str, Any]:
    """Generate evidence-bounded prose while preserving Backend-owned decisions."""
    if not isinstance(order, dict) or not isinstance(evidence, list):
        raise ValueError("order must be object and evidence list.")

    merchant_id = order.get("merchant_id")
    order_id = order.get("order_id")
    if not isinstance(merchant_id, str) or not merchant_id.strip():
        raise ValueError("merchant_id is required.")
    if not isinstance(order_id, str) or not order_id.strip():
        raise ValueError("order_id is required.")

    canonical = _canonical_evidence(order, evidence)

    # A valid wait state is deterministic and does not need an LLM call.
    if (
        str(order.get("action_type") or "").upper() == "NO_ACTION_WAIT"
        and str(order.get("status") or "").upper() == "IN_TRANSIT"
    ):
        return _deterministic_fallback(order, canonical, None)

    # No verified evidence: fail closed and do not send an evidence-free case to the LLM.
    if not canonical:
        return _deterministic_fallback(
            order,
            [],
            "No verified source evidence is available for this merchant and order.",
        )

    safe_order = prepare_llm_payload({key: value for key, value in order.items() if key != "evidence"})
    allowed_refs = {item["evidence_ref"] for item in canonical}
    baseline = _deterministic_fallback(order, canonical, None)

    try:
        prompt = build_investigation_prompt(safe_order, canonical)
        raw = llm_call(prompt)
        parsed = json.loads(raw)

        validate_investigation_result(
            parsed,
            expected_order_id=order_id,
            allowed_evidence_refs=allowed_refs,
        )
        _validate_prose_tokens(parsed, safe_order, canonical)
        _validate_model_against_backend(parsed, order, baseline)

        prose = " ".join(
            str(parsed.get(key, ""))
            for key in ("summary", "root_cause_explanation")
        ).casefold()
        if any(phrase in prose for phrase in _UNSAFE_COMPLETION_PHRASES):
            raise ValueError("AI prose claims an unverified completed financial outcome.")

        # Copy Backend result, then replace only the two explanatory text fields.
        # Actions, amounts, status, confidence, risk, root cause and evidence stay Backend-owned.
        result = dict(baseline)
        result["summary"] = parsed["summary"].strip()
        result["root_cause_explanation"] = parsed["root_cause_explanation"].strip()
        result["explanation_source"] = "LLM_EVIDENCE_BOUNDED"
        result["model_explanation_used"] = True
        return result

    except Exception as exc:
        # Preserve a safe deterministic result and record only the exception class,
        # not provider response bodies, prompts, credentials or potentially sensitive data.
        fallback = _deterministic_fallback(
            order,
            canonical,
            f"AI output did not pass safety validation ({type(exc).__name__}); Backend Rule Engine facts are shown instead.",
        )
        fallback["model_explanation_used"] = False
        return fallback
