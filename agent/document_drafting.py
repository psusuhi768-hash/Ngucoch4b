"""Evidence-grounded document drafting and fail-closed validation for NICHE.

Drafts are editable artifacts only. This module never sends messages or executes
refunds, claims, journal entries, or other financial transactions.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any

DRAFT_TYPES = {
    "PARTNER_COMPLAINT": "Thư khiếu nại đối tác",
    "REFUND_REQUEST": "Đề nghị xử lý hoàn tiền",
    "ACCOUNTING_CORRECTION": "Bản nháp xử lý sai lệch kế toán",
}
_ACTION_TO_DRAFT = {
    "CLAIM": "PARTNER_COMPLAINT",
    "PREPARE_DISPUTE_EVIDENCE": "PARTNER_COMPLAINT",
    "REFUND": "REFUND_REQUEST",
    "JOURNAL_CORRECTION": "ACCOUNTING_CORRECTION",
}
_FINANCIAL_ACTIONS = {"CLAIM", "REFUND", "JOURNAL_CORRECTION"}

@dataclass(frozen=True)
class DraftValidation:
    status: str
    reasons: tuple[str, ...]
    verified_evidence_refs: tuple[str, ...]
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

def _verified_refs(evidence: list[dict[str, Any]], merchant_id: str, order_id: str) -> set[str]:
    refs=set()
    for item in evidence:
        if not isinstance(item,dict) or item.get("source_found") is not True:
            continue
        if item.get("merchant_id") != merchant_id or item.get("order_id") != order_id:
            continue
        ref=item.get("evidence_ref")
        if isinstance(ref,str) and ref and ref == f'{item.get("source_table")}:{item.get("record_id")}':
            refs.add(ref)
    return refs

def build_document_draft(order: dict[str, Any], evidence: list[dict[str, Any]], draft_type: str | None = None) -> dict[str, Any]:
    """Build a conservative Vietnamese draft from Backend facts and verified evidence."""
    if not isinstance(order,dict) or not isinstance(evidence,list):
        raise ValueError("Cần dữ liệu đơn hàng và danh sách chứng từ hợp lệ.")
    action=order.get("action_type")
    kind=draft_type or _ACTION_TO_DRAFT.get(action)
    if kind not in DRAFT_TYPES:
        raise ValueError("Loại hồ sơ không phù hợp với action_type từ Backend.")
    mid, oid=order.get("merchant_id"), order.get("order_id")
    if not isinstance(mid,str) or not isinstance(oid,str):
        raise ValueError("Thiếu merchant_id/order_id từ Backend.")
    refs=sorted(_verified_refs(evidence,mid,oid))
    amount=order.get("action_amount_vnd")
    amount_text=(f"{amount:,.0f}".replace(",",".")+" VND") if isinstance(amount,int) and not isinstance(amount,bool) else "chưa được Backend xác định"
    root=order.get("root_cause_code") or "Chưa xác định"
    if kind=="PARTNER_COMPLAINT":
        subject=f"Đề nghị đối soát khoản tiền của đơn {oid}"
        body=(f"Kính gửi đối tác,\n\nChúng tôi đề nghị kiểm tra và đối soát đơn {oid}. "
              f"Nguyên nhân theo dữ liệu Backend: {root}. Giá trị hành động được Backend ghi nhận: {amount_text}. "
              "Đề nghị phản hồi kết quả kiểm tra và căn cứ đối soát.\n\n"
              "Đây là bản nháp để người có thẩm quyền rà soát; chưa được gửi và không xác nhận rằng khoản tiền đã được thu hồi.")
    elif kind=="REFUND_REQUEST":
        subject=f"Đề nghị xem xét xử lý hoàn tiền – {oid}"
        body=(f"Kính gửi bộ phận phụ trách,\n\nĐề nghị xem xét hồ sơ hoàn tiền liên quan đơn {oid}. "
              f"Action type từ Backend: {action}. Nguyên nhân: {root}. Số tiền theo Backend: {amount_text}. "
              "Vui lòng kiểm tra chứng từ và thực hiện quy trình phê duyệt hiện hành.\n\n"
              "Bản nháp này không phải lệnh hoàn tiền; chưa có giao dịch nào được thực hiện.")
    else:
        subject=f"Bản nháp rà soát sai lệch kế toán – {oid}"
        body=(f"Kính gửi bộ phận kế toán,\n\nĐề nghị rà soát bút toán liên quan đơn {oid}. "
              f"Nguyên nhân theo Backend: {root}. Giá trị tham chiếu từ Backend: {amount_text}. "
              "Đề nghị đối chiếu sổ phụ và chứng từ trước khi lập hoặc phê duyệt bút toán điều chỉnh.\n\n"
              "Bản nháp không tự tạo hoặc ghi sổ bút toán.")
    return {"draft_type":kind,"title":DRAFT_TYPES[kind],"merchant_id":mid,"order_id":oid,
            "action_type":action,"action_amount_vnd":amount,"root_cause_code":root,
            "evidence_refs":refs,"subject":subject,"body":body,"validation":None,
            "is_test_scenario":False}

def validate_document_draft(draft: dict[str, Any], order: dict[str, Any],
                            evidence: list[dict[str, Any]]) -> DraftValidation:
    """Compare structured facts and evidence with Backend; prose cannot override facts."""
    reasons=[]
    if not isinstance(draft,dict) or not isinstance(order,dict) or not isinstance(evidence,list):
        return DraftValidation("BLOCK",("Dữ liệu bản nháp/Backend không hợp lệ.",),())
    mid,oid=order.get("merchant_id"),order.get("order_id")
    if draft.get("merchant_id")!=mid or draft.get("order_id")!=oid:
        reasons.append("Merchant hoặc mã đơn trong bản nháp không khớp Backend.")
    if draft.get("action_type")!=order.get("action_type"):
        reasons.append("Loại hành động (action_type) không khớp Backend.")
    if draft.get("action_amount_vnd")!=order.get("action_amount_vnd"):
        reasons.append("Số tiền trong bản nháp không khớp action_amount_vnd từ Backend.")
    if draft.get("root_cause_code")!=order.get("root_cause_code"):
        reasons.append("Mã nguyên nhân (root_cause_code) không khớp Backend.")
    valid_refs=_verified_refs(evidence,mid,oid) if isinstance(mid,str) and isinstance(oid,str) else set()
    supplied=draft.get("evidence_refs")
    if not isinstance(supplied,list) or any(not isinstance(x,str) for x in supplied):
        reasons.append("Danh sách evidence_refs không hợp lệ.")
    else:
        if len(supplied)!=len(set(supplied)):
            reasons.append("Bản nháp chứa evidence_refs trùng lặp.")
        invalid=set(supplied)-valid_refs
        if invalid:
            reasons.append("Có chứng từ chưa được Backend xác minh hoặc không thuộc đúng merchant/đơn hàng.")
    if not isinstance(draft.get("subject"),str) or not draft["subject"].strip():
        reasons.append("Thiếu tiêu đề hồ sơ.")
    if not isinstance(draft.get("body"),str) or not draft["body"].strip():
        reasons.append("Nội dung hồ sơ đang trống.")
    if order.get("status") in {"NEEDS_REVIEW","OPERATIONAL_ALERT","MATCHED","IN_TRANSIT"} and order.get("action_type") in _FINANCIAL_ACTIONS:
        reasons.append("Trạng thái hiện tại không cho phép sử dụng bản nháp hành động tài chính.")
    return DraftValidation("BLOCK" if reasons else "PASS",tuple(reasons),tuple(sorted(valid_refs)))

def create_amount_mismatch_test_scenario(order: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
    """Explicitly labelled deterministic guardrail test; never a Live LLM result."""
    draft=build_document_draft(order,evidence)
    if order.get("order_id")=="ORD-00047":
        draft["action_amount_vnd"]=500000
    else:
        amount=order.get("action_amount_vnd")
        draft["action_amount_vnd"]=(amount+1) if isinstance(amount,int) else 1
    draft["is_test_scenario"]=True
    draft["test_scenario_label"]="KỊCH BẢN KIỂM THỬ CÓ CHỦ ĐÍCH — KHÔNG PHẢI OUTPUT LIVE LLM"
    return draft
