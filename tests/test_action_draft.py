from agent.action_draft import validate_human_draft, canonical_explanation, canonical_action_reason
import pytest

ORDER = {
    "merchant_id": "MCH-018", "order_id": "ORD-00047",
    "status": "OVERDUE", "root_cause_code": "COD_NOT_REMITTED",
    "confidence_level": "HIGH", "action_type": "CLAIM",
    "action_amount_vnd": 418460, "approval_allowed": True,
    "insufficient_data": False, "kpi_excluded": False,
}
EVIDENCE = [{
    "merchant_id": "MCH-018", "order_id": "ORD-00047", "source_found": True,
    "source_table": "cod_remittances", "record_id": "COD-1",
    "evidence_ref": "cod_remittances:COD-1", "facts": {"received_vnd": 0},
}]

def valid_draft():
    return {
        "merchant_id": "MCH-018", "order_id": "ORD-00047",
        "summary": canonical_explanation(ORDER)[0],
        "root_cause_explanation": canonical_explanation(ORDER)[1],
        "draft_type": "AI_ACTION_DRAFT",
        "backend_action": "CLAIM", "action_reason": canonical_action_reason(ORDER),
        "action_amount_vnd": 418460, "currency": "VND",
        "confidence_level": "HIGH", "root_cause_code": "COD_NOT_REMITTED",
        "backend_status": "OVERDUE", "approval_allowed": True,
        "insufficient_data": False, "kpi_excluded": False,
        "draft_status": "DRAFT",
        "evidence_refs": ["cod_remittances:COD-1"],
    }

def test_valid_human_draft_passes():
    validate_human_draft(valid_draft(), ORDER, EVIDENCE)

@pytest.mark.parametrize("field,value", [
    ("summary", "Khoản cần xử lý là 999999 VND."),
    ("summary", "Khách hàng đã nhận lại tiền."),
    ("root_cause_explanation", "Đơn ORD-99999 có lỗi."),
    ("backend_action", "REFUND"),
    ("action_amount_vnd", 500000),
    ("action_amount_vnd", -418460),
    ("action_amount_vnd", "418.46.0"),
    ("currency", "USD"),
    ("backend_status", "MATCHED"),
    ("root_cause_code", "OTHER"),
    ("approval_allowed", False),
    ("insufficient_data", True),
    ("confidence_level", "LOW"),
    ("kpi_excluded", True),
    ("draft_status", "SENT"),
    ("merchant_id", "MCH-011"),
    ("evidence_refs", ["fake:REF-1"]),
])
def test_unsafe_or_out_of_scope_human_edits_are_blocked(field, value):
    draft = valid_draft()
    draft[field] = value
    with pytest.raises(ValueError):
        validate_human_draft(draft, ORDER, EVIDENCE)

def test_no_action_wait_cannot_be_exported_as_action_draft():
    order = {**ORDER, "action_type": "NO_ACTION_WAIT", "action_amount_vnd": None, "approval_allowed": False}
    with pytest.raises(ValueError, match="NO_ACTION_WAIT"):
        validate_human_draft(valid_draft(), order, EVIDENCE)


def test_human_draft_cannot_change_canonical_financial_amount():
    draft = {**valid_draft(), "action_amount_vnd": 999999}
    with pytest.raises(ValueError, match="action_amount_vnd"):
        validate_human_draft(draft, ORDER, EVIDENCE)


def test_human_draft_rejects_pii_phone_and_email():
    for text in ("Call me at 0901234567", "Contact test@example.com"):
        draft = {**valid_draft(), "summary": text}
        with pytest.raises(ValueError, match="PII"):
            validate_human_draft(draft, ORDER, EVIDENCE)

@pytest.mark.parametrize("bad_text", [
    "−418.460 VND", "418.46.0 VND", "Tiền đã được chuyển",
    "Đề nghị hoàn tiền thay vì khiếu nại", "Người mua: Nguyễn Văn A",
])
def test_dev1_p0_02_exact_adversarial_prose_is_blocked(bad_text):
    draft = valid_draft()
    draft["summary"] = bad_text
    with pytest.raises(ValueError):
        validate_human_draft(draft, ORDER, EVIDENCE)

def test_float_financial_amount_is_rejected():
    draft = valid_draft(); draft["action_amount_vnd"] = 418460.0
    with pytest.raises(ValueError):
        validate_human_draft(draft, ORDER, EVIDENCE)

def test_action_reason_tampering_is_rejected():
    draft = valid_draft(); draft["action_reason"] = "Đề nghị hoàn tiền thay vì khiếu nại"
    with pytest.raises(ValueError, match="action_reason"):
        validate_human_draft(draft, ORDER, EVIDENCE)
