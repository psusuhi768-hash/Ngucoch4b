"""Evidence-bounded investigation; authoritative facts remain deterministic."""
from __future__ import annotations
import json
import re
from typing import Any
from agent.llm_experiment import call_llm
from agent.pii_masking import prepare_llm_payload
from agent.prompts import build_investigation_prompt
from agent.schemas import validate_investigation_result, ALLOWED_STATUSES

class InvestigationError(RuntimeError): pass

# HOLD_AND_VERIFY is a non-financial review instruction. MARK_NO_ACTION is
# deliberately excluded: it is a separate user-initiated Governance proposal.
ACTION_MAP={x:x for x in {"CLAIM","REFUND","JOURNAL_CORRECTION","PREPARE_DISPUTE_EVIDENCE",
    "REVIEW_CUSTOMER_RECEIVABLE","REVIEW_PROVIDER_HOLD","HOLD_AND_VERIFY","NO_ACTION_WAIT","INTERNAL_CASH_REVIEW"}}
_FINANCIAL_ACTIONS={"CLAIM","REFUND","JOURNAL_CORRECTION"}
# Only these status/root-cause/action combinations are currently supported by
# the confirmed Alpha demo rules. Unknown or contradictory combinations fail closed.
_FINANCIAL_COMBINATIONS={
    ("OVERDUE","COD_NOT_REMITTED","CLAIM"),
    ("DUPLICATE_CAPTURE","DUPLICATE_CAPTURE","REFUND"),
    ("BOOK_MISMATCH","STALE_FEE_SCHEDULE","JOURNAL_CORRECTION"),
}
_NON_FINANCIAL_STATUS_ACTIONS={
    ("IN_TRANSIT","IN_TRANSIT","NO_ACTION_WAIT"),
}
_BLOCK_FINANCIAL_STATUSES={"IN_TRANSIT","MATCHED","NEEDS_REVIEW","OPERATIONAL_ALERT"}


def _authoritative_facts(order):
    keys=("merchant_id","order_id","status","root_cause_code","confidence_level","action_type",
          "action_amount_vnd","open_exposure_vnd","difference_vnd","expected_net_vnd",
          "expected_payout_date","grace_deadline","approval_levels","priority","queue_group",
          "impacts_books","approval_allowed","insufficient_data")
    return {k:order.get(k) for k in keys if k in order}


def _canonical_evidence(order,evidence):
    """One validated evidence list is used for prompt, citations and UI output."""
    merchant_id,order_id=order.get("merchant_id"),order.get("order_id")
    canonical=[]
    for item in evidence:
        if not isinstance(item,dict) or item.get("source_found") is not True:continue
        if item.get("merchant_id")!=merchant_id or item.get("order_id")!=order_id:continue
        source,record,ref=item.get("source_table"),item.get("record_id"),item.get("evidence_ref")
        if not all(isinstance(x,str) and x for x in (source,record,ref)):continue
        if ref!=f"{source}:{record}":continue
        safe=prepare_llm_payload(item)
        if not safe or safe.get("evidence_ref")!=ref or safe.get("source_found") is not True:continue
        canonical.append(safe)
    return canonical


def _deterministic_fallback(order,evidence,reason):
    refs=[item["evidence_ref"] for item in evidence]
    status=str(order.get("status") or "NEEDS_REVIEW").upper()
    status=status if status in ALLOWED_STATUSES else "NEEDS_REVIEW"
    root=order.get("root_cause_code") if isinstance(order.get("root_cause_code"),str) else None
    confidence=str(order.get("confidence_level") or "UNKNOWN").upper()
    confidence=confidence if confidence in {"HIGH","MEDIUM","LOW","UNKNOWN"} else "UNKNOWN"
    engine_action=order.get("action_type")
    amount=order.get("action_amount_vnd")
    amount_valid=isinstance(amount,int) and not isinstance(amount,bool) and 0<=amount<=10**15
    enough_data=order.get("insufficient_data") is False
    combination=(status,root,engine_action)
    combination_valid=combination in _FINANCIAL_COMBINATIONS
    financial_gate=(bool(refs) and enough_data and amount_valid and order.get("approval_allowed") is True
                    and confidence in {"HIGH","MEDIUM"} and combination_valid
                    and status not in _BLOCK_FINANCIAL_STATUSES)
    actions=[]
    if engine_action in _FINANCIAL_ACTIONS and financial_gate:
        actions=[{"action":engine_action,"reason":"Bản nháp theo dữ kiện Rule Engine và chứng từ đã xác minh; cần người có thẩm quyền xem xét, phê duyệt. Chưa có thao tác tài chính nào được thực hiện.","evidence_refs":refs}]
    elif engine_action in {"PREPARE_DISPUTE_EVIDENCE","REVIEW_CUSTOMER_RECEIVABLE","REVIEW_PROVIDER_HOLD","HOLD_AND_VERIFY"} and refs and enough_data:
        actions=[{"action":engine_action,"reason":"Đề xuất rà soát nội bộ theo Rule Engine; không thực hiện giao dịch tài chính.","evidence_refs":refs}]
    elif engine_action=="INTERNAL_CASH_REVIEW" and refs and enough_data:
        actions=[{"action":"INTERNAL_CASH_REVIEW","reason":"Chỉ rà soát nội bộ đối với cash variance; không tạo claim bên thứ ba hoặc export hồ sơ claim.","evidence_refs":refs}]
    elif engine_action=="NO_ACTION_WAIT":
        actions=[{"action":"NO_ACTION_WAIT","reason":"Rule Engine xác định tiếp tục chờ; không tạo proposal hoặc yêu cầu phê duyệt.","evidence_refs":refs}]
    if engine_action=="NO_ACTION_WAIT" and status=="IN_TRANSIT":
        summary="Khoản tiền dự kiến chưa phải thất thoát. Đơn vẫn trong thời hạn thanh toán; không cần tạo proposal hoặc phê duyệt."
        explanation="Rule Engine xác định tiếp tục chờ đến hết hạn ân hạn; hệ thống sẽ đánh giá lại khi đến hạn nếu chưa ghi nhận thanh toán."
    else:
        summary="Rule Engine đã đối chiếu dữ kiện và chứng từ nguồn được Backend xác minh."
        explanation=f"Rule Engine ghi nhận nguyên nhân {root or 'chưa xác định'}; đề xuất chỉ là bản nháp chờ người có thẩm quyền xem xét."
    ready=bool(actions) and (bool(refs) or engine_action=="NO_ACTION_WAIT")
    investigation_status=("NEEDS_REVIEW" if reason else "COMPLETED") if engine_action=="NO_ACTION_WAIT" else ("NEEDS_REVIEW" if reason or not ready else "COMPLETED")
    return {"order_id":order.get("order_id",""),"summary":summary,"order_status":status,
            "root_cause_code":root,"root_cause_explanation":explanation,
            "root_cause_confidence":confidence if refs else "UNKNOWN","evidence_refs":refs,
            "customer_money_risk":"HIGH" if order.get("is_customer_money") is True else "UNKNOWN",
            "recommended_actions":actions,"missing_information":[reason] if reason else [],
            "investigation_status":investigation_status,
            "explanation_source":"STANDARD_RULE_EXPLANATION_VERIFIED_FALLBACK",
            "engine_facts":_authoritative_facts(order)}


def _validate_prose_tokens(parsed, order, evidence):
    """Reject every amount/date/identifier in prose unless it exists verbatim in Engine input/evidence."""
    source=json.dumps({"order":order,"evidence":evidence},ensure_ascii=False,sort_keys=True)
    prose=" ".join(str(parsed.get(k,"")) for k in ("summary","root_cause_explanation"))
    for action in parsed.get("recommended_actions",[]):
        prose += " " + str(action.get("reason",""))
    # Dates may be rendered as DD/MM/YYYY only when the same calendar date is in input.
    allowed_dates=set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b",source))
    for token in re.findall(r"\b\d{2}/\d{2}/\d{4}\b",prose):
        day,month,year=token.split("/")
        if f"{year}-{month}-{day}" not in allowed_dates:
            raise ValueError("AI prose contains a date outside Engine input.")
    iso_dates=set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b",prose))
    if iso_dates-allowed_dates:
        raise ValueError("AI prose contains a date outside Engine input.")
    # IDs such as ORD-..., PAY-..., CTR-..., SHP-... must occur in the source payload.
    ids=set(re.findall(r"\b[A-Z]{2,8}-[A-Z0-9]{2,}\b",prose))
    source_ids=set(re.findall(r"\b[A-Z]{2,8}-[A-Z0-9]{2,}\b",source))
    if ids-source_ids:
        raise ValueError("AI prose contains an identifier outside Engine input/evidence.")
    # Accept Vietnamese thousands separators (418.460 / 931.000) and
    # comma-separated formatting without permitting a new numeric value.
    number_pattern = r"(?<![A-Za-z])\d[\d.,]*\d?"
    def numeric_equivalents(token):
        compact = token.replace(",", "").replace(".", "")
        return {token, token.replace(",", ""), compact}
    source_numbers = set()
    for token in re.findall(number_pattern, source):
        source_numbers.update(numeric_equivalents(token))
    if re.search(r"(?<!\w)[−-]\s*\d", prose):
        raise ValueError("AI prose contains a negative financial/quantity value.")
    if re.search(r"(?<!\w)\d+[.,]\d+[.,]\d+(?!\w)", prose):
        raise ValueError("AI prose contains a malformed numeric token.")
    for token in re.findall(number_pattern, prose):
        if not (numeric_equivalents(token) & source_numbers):
            raise ValueError("AI prose contains a number outside Engine input/evidence.")

def investigate_order(order:dict[str,Any],evidence:list[dict[str,Any]],*,llm_call=call_llm)->dict[str,Any]:
    if not isinstance(order,dict) or not isinstance(evidence,list):raise ValueError("order must be object and evidence list.")
    merchant_id,order_id=order.get("merchant_id"),order.get("order_id")
    if not isinstance(merchant_id,str) or not merchant_id or not isinstance(order_id,str) or not order_id:
        raise ValueError("merchant_id and order_id are required.")
    canonical=_canonical_evidence(order,evidence)
    # A valid IN_TRANSIT wait state is a deterministic informational outcome,
    # not an AI investigation failure and must never be rendered as INCOMPLETE.
    if str(order.get("action_type") or "").upper()=="NO_ACTION_WAIT" and str(order.get("status") or "").upper()=="IN_TRANSIT":
        return _deterministic_fallback(order,canonical,None)
    if not canonical:
        return _deterministic_fallback(order,[],"Không có chứng từ nguồn đã xác minh đúng phạm vi merchant/order.")
    # Nested evidence is removed from the order payload: prompt and validator share
    # exactly the same canonical evidence list.
    safe_order=prepare_llm_payload({k:v for k,v in order.items() if k!="evidence"})
    allowed_refs={item["evidence_ref"] for item in canonical}
    try:
        prompt=build_investigation_prompt(safe_order,canonical)
        raw=llm_call(prompt)
        parsed=json.loads(raw)
        validate_investigation_result(parsed,expected_order_id=order_id,allowed_evidence_refs=allowed_refs)
        _validate_prose_tokens(parsed,safe_order,canonical)
        # Never accept model-authored financial claims, action direction/reason, or
        # transaction outcomes. Return deterministic Backend-fact templates instead.
        baseline = _deterministic_fallback(order, canonical, None)
        expected_action = baseline["recommended_actions"]
        model_actions = parsed.get("recommended_actions") or []
        model_action_names = [x.get("action") for x in model_actions if isinstance(x, dict)]
        expected_action_names = [x.get("action") for x in expected_action]
        if model_action_names != expected_action_names or parsed.get("root_cause_code") not in {None, baseline["root_cause_code"]}:
            raise ValueError("Model-authored action/root-cause fields differ from Backend facts.")
        parsed["summary"] = baseline["summary"]
        parsed["root_cause_explanation"] = baseline["root_cause_explanation"]
        parsed["recommended_actions"] = baseline["recommended_actions"]
        parsed["engine_facts"] = baseline["engine_facts"]
        parsed["root_cause_code"] = baseline["root_cause_code"]
        parsed["order_status"] = baseline["order_status"]
        parsed["evidence_refs"] = baseline["evidence_refs"]
        parsed["explanation_source"] = "STANDARD_RULE_EXPLANATION_VERIFIED_FALLBACK"
        expected_status=str(order.get("status") or "NEEDS_REVIEW").upper()
        if expected_status not in ALLOWED_STATUSES or parsed.get("order_status")!=expected_status:
            raise ValueError("AI status conflicts with Rule Engine.")
        if parsed.get("root_cause_code")!=order.get("root_cause_code"):
            raise ValueError("AI root cause conflicts with Rule Engine.")
        expected_conf=str(order.get("confidence_level") or "UNKNOWN").upper()
        if parsed.get("root_cause_confidence")!=(expected_conf if canonical else "UNKNOWN"):
            raise ValueError("AI confidence conflicts with Rule Engine.")
        expected_action=order.get("action_type")
        proposed={a["action"] for a in parsed.get("recommended_actions",[])}
        if expected_action=="MARK_NO_ACTION":
            raise ValueError("MARK_NO_ACTION is user-initiated Governance, not an Investigator action.")
        if expected_action=="NO_ACTION_WAIT":
            if proposed-{"NO_ACTION_WAIT"}:raise ValueError("AI action conflicts with no-action decision.")
        elif expected_action in ACTION_MAP:
            if proposed-{expected_action}:raise ValueError("AI action conflicts with Rule Engine.")
        elif proposed:
            raise ValueError("AI proposed action without engine action.")
        if expected_action in _FINANCIAL_ACTIONS:
            amount=order.get("action_amount_vnd")
            combo=(expected_status,order.get("root_cause_code"),expected_action)
            if (order.get("insufficient_data") is not False or order.get("approval_allowed") is not True
                or not isinstance(amount,int) or isinstance(amount,bool) or amount<0
                or str(order.get("confidence_level") or "").upper() not in {"HIGH","MEDIUM"}
                or combo not in _FINANCIAL_COMBINATIONS or expected_status in _BLOCK_FINANCIAL_STATUSES):
                raise ValueError("Financial action failed strict status/action/evidence gating.")
        result=_deterministic_fallback(order,canonical,None)
        prose=" ".join(str(parsed.get(k,"")) for k in ("summary","root_cause_explanation"))
        unsafe_phrases=("đã nhận lại tiền","đã nhận tiền","tiền đã về","đã chuyển lại","đã hoàn tiền",
                        "đã hoàn trả","đã thanh toán","đã xử lý xong","người mua đã nhận",
                        "khách hàng đã nhận","khoản tiền đã")
        if any(phrase in prose.casefold() for phrase in unsafe_phrases):
            raise ValueError("AI prose claims an unverified completed financial outcome.")
        # Render the approved explanation from Backend facts only. Model prose is
        # deliberately discarded even when syntactically valid; it is not a source
        # of financial semantics, customer identity, or transaction outcomes.
        result["explanation_source"]="STANDARD_RULE_EXPLANATION_VERIFIED_FALLBACK"
        result["model_explanation_used"]=False
        return result
    except Exception as exc:
        return _deterministic_fallback(order,canonical,f"AI không vượt qua kiểm tra an toàn ({type(exc).__name__}); dùng dữ liệu Rule Engine.")
