"""Human-in-the-Loop Action Draft validation and serialization."""
from __future__ import annotations
import re
from typing import Any
from agent.investigator import _canonical_evidence, _validate_prose_tokens
from agent.pii_masking import mask_text

REQUIRED = {"merchant_id","order_id","summary","root_cause_explanation","draft_type",
            "backend_action","action_reason","action_amount_vnd","currency","confidence_level",
            "root_cause_code","backend_status","approval_allowed","insufficient_data",
            "kpi_excluded","evidence_refs","draft_status"}

def _amount(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("Canonical action_amount_vnd must be a non-negative integer VND amount.")
    return value

def validate_human_draft(draft: dict[str, Any], order: dict[str, Any],
                         evidence: list[dict[str, Any]]) -> None:
    if not isinstance(draft, dict) or not isinstance(order, dict) or not isinstance(evidence, list):
        raise ValueError("Draft, Backend order and evidence must have valid object/list shapes.")
    missing = REQUIRED - set(draft)
    if missing:
        raise ValueError(f"Draft is missing required fields: {sorted(missing)}")
    if draft.get("merchant_id") != order.get("merchant_id") or draft.get("order_id") != order.get("order_id"):
        raise ValueError("Draft merchant/order scope does not match current Backend context.")
    if str(order.get("action_type") or "").upper() == "NO_ACTION_WAIT":
        raise ValueError("NO_ACTION_WAIT must not create or export a financial Action Draft.")
    if order.get("insufficient_data") is not False:
        raise ValueError("Financial Action Draft blocked: Backend insufficient_data is not false.")
    if order.get("approval_allowed") is not True:
        raise ValueError("Financial Action Draft blocked: Backend approval_allowed is not true.")
    if order.get("kpi_excluded") is True:
        raise ValueError("Financial Action Draft blocked: Backend kpi_excluded is true.")
    confidence = str(order.get("confidence_level") or "").upper()
    if confidence not in {"HIGH","MEDIUM"}:
        raise ValueError("Financial Action Draft blocked: Backend confidence is insufficient.")
    amount = _amount(order.get("action_amount_vnd"))
    draft_amount = _amount(draft.get("action_amount_vnd"))
    if draft_amount != amount:
        raise ValueError("Draft action_amount_vnd differs from canonical Backend amount.")
    if draft.get("currency") != "VND":
        raise ValueError("Draft currency must be normalized to VND.")
    if draft.get("backend_status") != order.get("status"):
        raise ValueError("Draft backend_status differs from canonical Backend status.")
    if draft.get("draft_status") not in {"DRAFT","EDITED","REJECTED"}:
        raise ValueError("Invalid draft lifecycle status.")
    if draft.get("draft_type") != "AI_ACTION_DRAFT":
        raise ValueError("Unsupported draft_type.")
    if draft.get("backend_action") != order.get("action_type"):
        raise ValueError("Draft action differs from canonical Backend action.")
    expected_reason = canonical_action_reason(order)
    if draft.get("action_reason") != expected_reason:
        raise ValueError("Draft action_reason differs from Backend-fact template.")
    for key in ("root_cause_code","approval_allowed","insufficient_data","kpi_excluded","confidence_level"):
        if draft.get(key) != order.get(key):
            raise ValueError(f"Draft cannot modify Backend-authoritative field: {key}.")
    summary, explanation = draft.get("summary"), draft.get("root_cause_explanation")
    expected_summary, expected_explanation = canonical_explanation(order)
    if summary != expected_summary or explanation != expected_explanation:
        if mask_text(str(summary or "")) != str(summary or "") or mask_text(str(explanation or "")) != str(explanation or ""):
            raise ValueError("Draft contains PII.")
        raise ValueError("Financial Action Draft prose must use the Backend-fact template.")
    if not isinstance(summary,str) or not summary.strip() or len(summary)>1200:
        raise ValueError("Draft summary must be non-empty and at most 1200 characters.")
    if not isinstance(explanation,str) or not explanation.strip() or len(explanation)>2000:
        raise ValueError("Draft explanation must be non-empty and at most 2000 characters.")
    if mask_text(summary) != summary or mask_text(explanation) != explanation:
        raise ValueError("Draft contains PII.")
    _validate_prose_tokens({"summary":summary,"root_cause_explanation":explanation,
                            "recommended_actions":[]}, order, evidence)
    prose=(summary+" "+explanation).casefold()
    unsupported_outcomes=("đã nhận lại tiền","đã nhận tiền","tiền đã về","đã chuyển lại",
                          "đã hoàn tiền","đã hoàn trả","đã thanh toán","đã xử lý xong",
                          "người mua đã nhận","khách hàng đã nhận","đã hoàn tất giao dịch")
    if any(term in prose for term in unsupported_outcomes):
        raise ValueError("Draft contains an unsupported claim that a transaction/outcome is complete.")
    canonical_refs=[x["evidence_ref"] for x in _canonical_evidence(order,evidence)]
    if draft.get("evidence_refs") != canonical_refs:
        raise ValueError("Draft evidence references changed; regenerate from current Backend evidence.")


def canonical_action_reason(order: dict[str, Any]) -> str:
    action = str(order.get("action_type") or "").upper()
    return {
        "CLAIM": "Đề xuất lập hồ sơ khiếu nại theo dữ kiện Backend đã xác minh; chờ người có thẩm quyền xem xét.",
        "REFUND": "Đề xuất rà soát hoàn tiền theo dữ kiện Backend đã xác minh; chờ người có thẩm quyền xem xét.",
        "JOURNAL_CORRECTION": "Đề xuất rà soát điều chỉnh bút toán theo dữ kiện Backend đã xác minh; chờ người có thẩm quyền xem xét.",
    }.get(action, "Không có hành động tài chính được Backend cho phép.")

def canonical_explanation(order: dict[str, Any]) -> tuple[str, str]:
    status = str(order.get("status") or "UNKNOWN")
    root = str(order.get("root_cause_code") or "CHƯA_XÁC_ĐỊNH")
    return (
        f"Backend ghi nhận trạng thái {status}; nguyên nhân được mã hóa là {root}.",
        f"Thông tin này được lấy từ Backend facts. Mọi quyết định tài chính phải được người có thẩm quyền xem xét; chưa có giao dịch nào được thực hiện.",
    )
