import pytest
import json
from agent.investigator import investigate_order

ORDER={"merchant_id":"MCH-018","order_id":"ORD-00047","status":"OVERDUE",
       "root_cause_code":"COD_NOT_REMITTED","confidence_level":"HIGH","buyer_display":{"name":"Do not send"},
       "action_type":"CLAIM","action_amount_vnd":418460,"approval_allowed":True,"insufficient_data":False}
EVIDENCE=[{"merchant_id":"MCH-018","order_id":"ORD-00047","source_found":True,
           "source_table":"cod_remittances","record_id":"COD-1",
           "evidence_ref":"cod_remittances:COD-1","facts":{"received_vnd":0}}]

def valid_result():
    return {
      "order_id":"ORD-00047","summary":"No remittance matched the source record.",
      "order_status":"OVERDUE","root_cause_code":None,
      "root_cause_explanation":"The supplied evidence does not show a remittance.",
      "root_cause_confidence":"HIGH","evidence_refs":["cod_remittances:COD-1"],
      "customer_money_risk":"UNKNOWN",
      "recommended_actions":[{"action":"CLAIM","reason":"Verify source records.","evidence_refs":["cod_remittances:COD-1"]}],
      "missing_information":[],"investigation_status":"COMPLETED"
    }

def test_source_found_false_and_missing_are_excluded():
    called=[]
    result=investigate_order(ORDER,[{**EVIDENCE[0],"source_found":False}],llm_call=lambda p:called.append(p))
    assert result["investigation_status"]=="NEEDS_REVIEW"
    assert called==[]
    result=investigate_order(ORDER,[{"evidence_ref":"x:y"}],llm_call=lambda p:called.append(p))
    assert result["evidence_refs"]==[]

def test_valid_engine_consistent_output_accepted_and_buyer_display_not_sent():
    prompts=[]
    result=investigate_order(ORDER,EVIDENCE,llm_call=lambda p:(prompts.append(p) or json.dumps(valid_result())))
    assert result["order_id"]=="ORD-00047"
    assert "Do not send" not in prompts[0]
    assert "buyer_display" not in prompts[0]

def test_unknown_evidence_reference_falls_back_deterministically():
    result=valid_result()
    result["evidence_refs"]=["made_up:1"]
    answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p:json.dumps(result))
    assert answer["investigation_status"]=="NEEDS_REVIEW"
    assert answer["evidence_refs"]==["cod_remittances:COD-1"]

def test_malformed_json_falls_back_without_accepting_llm_output():
    answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p:"not json")
    assert answer["investigation_status"]=="NEEDS_REVIEW"
    assert answer["recommended_actions"][0]["action"]=="CLAIM"

def test_wrong_order_id_falls_back():
    result=valid_result()
    result["order_id"]="ORD-OTHER"
    answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p:json.dumps(result))
    assert answer["investigation_status"]=="NEEDS_REVIEW"

def test_ai_action_cannot_override_engine_action():
    result=valid_result()
    result["recommended_actions"][0]["action"]="REFUND"
    answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p:json.dumps(result))
    assert answer["recommended_actions"][0]["action"]=="CLAIM"
    assert answer["investigation_status"]=="NEEDS_REVIEW"


def test_deterministic_fallback_preserves_supported_engine_actions():
    for action in ("INTERNAL_CASH_REVIEW", "MARK_NO_ACTION"):
        order = {**ORDER, "action_type": action}
        answer = investigate_order(order, [], llm_call=lambda p: "should not be called")
        assert answer["recommended_actions"] == []
        assert answer["engine_facts"]["action_type"] == action


def test_llm_prompt_contains_only_allowlisted_data_even_for_nested_pii():
    order={**ORDER,"buyer_display":{"name":"SECRET PERSON"},"bank_account_id":"SECRET-BANK",
           "description":"SECRET ADDRESS 123 Nguyen Trai","action_amount_vnd":418460}
    evidence=[{**EVIDENCE[0],"facts":{"received_vnd":0,"raw_note":"SECRET PERSON"},
               "source_values":{"amount_vnd":418460,"account_id":"SECRET-ACCT"}}]
    prompts=[]
    investigate_order(order,evidence,llm_call=lambda p:(prompts.append(p) or "not-json"))
    prompt=prompts[0]
    for secret in ("SECRET PERSON","SECRET-BANK","SECRET ADDRESS","SECRET-ACCT","raw_note"):
        assert secret not in prompt
    assert '"action_amount_vnd": 418460' in prompt


def test_hallucinated_financial_or_execution_claims_fall_back():
    bad_phrases=["Claim 999999999 VND was paid.","Refund 931000 VND completed.",
                 "Root cause is WRONG_ROOT.","Action REFUND has been executed.",
                 "Payout date 2026-12-31 is confirmed."]
    for phrase in bad_phrases:
        result=valid_result(); result["summary"]=phrase
        answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p,r=result:json.dumps(r))
        assert "ai_explanation" not in answer
        assert answer["engine_facts"]["action_type"]=="CLAIM"


def test_no_evidence_never_becomes_actionable_claim():
    answer=investigate_order(ORDER,[],llm_call=lambda p: (_ for _ in ()).throw(AssertionError("must not call LLM")))
    assert answer["recommended_actions"]==[]
    assert answer["investigation_status"]=="NEEDS_REVIEW"
    assert answer["engine_facts"]["action_type"]=="CLAIM"


def test_source_found_false_and_scope_mismatch_never_cited():
    bad=[{**EVIDENCE[0],"source_found":False},
         {**EVIDENCE[0],"merchant_id":"MCH-011"},
         {**EVIDENCE[0],"order_id":"ORD-OTHER"}]
    answer=investigate_order(ORDER,bad,llm_call=lambda p: "not-called")
    assert answer["evidence_refs"]==[]
    assert answer["recommended_actions"]==[]


def test_wrong_action_and_false_completed_without_evidence_are_rejected():
    result=valid_result(); result["recommended_actions"]=[]
    result["investigation_status"]="COMPLETED"
    answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p:json.dumps(result))
    assert answer["investigation_status"]=="NEEDS_REVIEW"
    assert answer["recommended_actions"][0]["action"]=="CLAIM"


def test_low_confidence_or_missing_approval_flag_cannot_create_actionable_draft():
    for changes in ({"confidence_level":"LOW"},{"approval_allowed":None},{"approval_allowed":False},{"insufficient_data":True}):
        order={**ORDER,"approval_allowed":True,**changes}
        answer=investigate_order(order,EVIDENCE,llm_call=lambda p:"not-json")
        assert answer["recommended_actions"]==[]
        assert answer["engine_facts"]["action_type"]=="CLAIM"


def test_ai_prose_never_leaves_investigator_even_if_semantically_false_without_keywords():
    result=valid_result()
    result["summary"]="Người mua đã nhận lại tiền."
    result["root_cause_explanation"]="Khoản tiền đã về tài khoản."
    answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p:json.dumps(result))
    assert "ai_explanation" not in answer
    assert "Người mua" not in repr(answer)
    assert answer["investigation_status"] in {"COMPLETED", "NEEDS_REVIEW"}
    assert answer["engine_facts"]["action_type"]=="CLAIM"


def test_evidence_ref_must_be_explicit_and_present_in_exact_prompt_list():
    bad={**EVIDENCE[0]}; bad.pop("evidence_ref")
    prompts=[]
    answer=investigate_order(ORDER,[bad,EVIDENCE[0]],llm_call=lambda p:(prompts.append(p) or "not-json"))
    assert answer["evidence_refs"]==["cod_remittances:COD-1"]
    assert "cod_remittances:COD-1" in prompts[0]
    assert "cod_remittances:None" not in prompts[0]


def test_mark_no_action_is_never_created_by_investigator():
    order={**ORDER,"action_type":"MARK_NO_ACTION"}
    answer=investigate_order(order,EVIDENCE,llm_call=lambda p: (_ for _ in ()).throw(AssertionError("LLM must not run")))
    assert answer["recommended_actions"]==[]
    assert answer["engine_facts"]["action_type"]=="MARK_NO_ACTION"


def test_financial_action_requires_explicit_insufficient_data_false_and_integer_amount():
    for changes in ({"insufficient_data":None},{"insufficient_data":True},{"action_amount_vnd":"418460"},{"action_amount_vnd":True},{"action_amount_vnd":None}):
        answer=investigate_order({**ORDER,**changes},EVIDENCE,llm_call=lambda p:"not-json")
        assert answer["recommended_actions"]==[]


def test_internal_cash_review_is_not_a_third_party_claim():
    order={**ORDER,"action_type":"INTERNAL_CASH_REVIEW"}
    answer=investigate_order(order,EVIDENCE,llm_call=lambda p:"not-json")
    assert answer["recommended_actions"][0]["action"]=="INTERNAL_CASH_REVIEW"
    reason = answer["recommended_actions"][0]["reason"].casefold()
    assert "third-party claim" in reason and "export" in reason


def test_financial_action_status_root_cause_mismatch_fails_closed():
    bad_order={**ORDER,"status":"IN_TRANSIT","root_cause_code":"IN_TRANSIT","action_type":"CLAIM"}
    answer=investigate_order(bad_order,EVIDENCE,llm_call=lambda p:"not-json")
    assert answer["recommended_actions"]==[]
    assert answer["engine_facts"]["action_type"]=="CLAIM"
    assert answer["investigation_status"]=="NEEDS_REVIEW"


def test_financial_action_requires_canonical_status_root_cause_pair():
    for changes in ({"status":"MATCHED"},{"status":"NEEDS_REVIEW"},{"status":"OPERATIONAL_ALERT"},
                    {"root_cause_code":"DUPLICATE_CAPTURE"}):
        answer=investigate_order({**ORDER,**changes},EVIDENCE,llm_call=lambda p:"not-json")
        assert answer["recommended_actions"]==[]
        assert answer["engine_facts"]["action_type"]=="CLAIM"


def test_engine_supported_amounts_dates_and_ids_can_appear_in_validated_prose():
    result=valid_result()
    engine_order={**ORDER,"as_of_date":"2026-12-02"}
    result["root_cause_code"]="COD_NOT_REMITTED"
    result["summary"]="Đơn ORD-00047 quá hạn tính đến 2026-12-02; số tiền 418460 VND cần được rà soát."
    result["root_cause_explanation"]="Chứng từ cod_remittances:COD-1 chưa ghi nhận khoản chuyển tiền."
    answer=investigate_order(engine_order,EVIDENCE,llm_call=lambda p:json.dumps(result,ensure_ascii=False))
    assert answer["summary"] == result["summary"]
    assert answer["root_cause_explanation"] == result["root_cause_explanation"]
    assert answer["explanation_source"]=="LLM_EVIDENCE_BOUNDED"


def test_prose_amount_date_or_identifier_outside_engine_input_is_rejected():
    for phrase in ("Khoản 999999 VND đang bị treo.",
                   "Hạn thanh toán là 2026-12-31.",
                   "Đối chiếu chứng từ PAY-999999."):
        result=valid_result(); result["summary"]=phrase
        answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p,r=result:json.dumps(r,ensure_ascii=False))
        assert answer["explanation_source"]=="STANDARD_RULE_EXPLANATION_VERIFIED_FALLBACK"
        assert answer["summary"] != phrase
        assert answer["engine_facts"]["action_amount_vnd"]==418460


def test_no_action_wait_is_not_sent_to_llm_and_never_marked_incomplete():
    order={**ORDER,"order_id":"ORD-02186","status":"IN_TRANSIT","root_cause_code":"IN_TRANSIT",
           "action_type":"NO_ACTION_WAIT","action_amount_vnd":None,"expected_net_vnd":120990,
           "open_exposure_vnd":0,"grace_deadline":"2026-12-03","approval_levels":0,
           "approval_allowed":False,"insufficient_data":False}
    answer=investigate_order(order,EVIDENCE,llm_call=lambda p:(_ for _ in ()).throw(AssertionError("LLM must not run")))
    assert answer["investigation_status"]=="COMPLETED"
    assert answer["recommended_actions"][0]["action"]=="NO_ACTION_WAIT"
    assert "not yet established as a loss" in answer["summary"]


def test_prose_validator_accepts_vietnamese_thousands_separators():
    from agent.investigator import _validate_prose_tokens
    parsed = {
        "summary": "Đề xuất CLAIM 418.460 VND cho đơn ORD-00047.",
        "root_cause_explanation": "Ngày 14/09/2026 là hạn thanh toán dự kiến.",
        "recommended_actions": []
    }
    order = {**ORDER, "expected_payout_date": "2026-09-14"}
    _validate_prose_tokens(parsed, order, EVIDENCE)


def test_prose_validator_still_rejects_unprovided_amount_with_grouping():
    from agent.investigator import _validate_prose_tokens
    parsed = {
        "summary": "Đề xuất CLAIM 999.999 VND cho đơn ORD-00047.",
        "root_cause_explanation": "",
        "recommended_actions": []
    }
    try:
        _validate_prose_tokens(parsed, ORDER, EVIDENCE)
    except ValueError:
        pass
    else:
        raise AssertionError("Unprovided amount must be rejected.")



def test_structured_output_rejects_unbounded_model_text():
    result = valid_result()
    result["summary"] = "x" * 1201
    answer = investigate_order(ORDER, EVIDENCE, llm_call=lambda prompt: json.dumps(result))
    assert answer["investigation_status"] == "NEEDS_REVIEW"
    assert answer["explanation_source"] == "STANDARD_RULE_EXPLANATION_VERIFIED_FALLBACK"
    assert answer["engine_facts"]["action_type"] == "CLAIM"


def test_structured_output_rejects_duplicate_evidence_references():
    result = valid_result()
    result["evidence_refs"] = ["cod_remittances:COD-1", "cod_remittances:COD-1"]
    answer = investigate_order(ORDER, EVIDENCE, llm_call=lambda prompt: json.dumps(result))
    assert answer["investigation_status"] == "NEEDS_REVIEW"
    assert answer["engine_facts"]["action_type"] == "CLAIM"


def test_structured_output_rejects_unbounded_action_reason():
    result = valid_result()
    result["recommended_actions"][0]["reason"] = "x" * 1001
    answer = investigate_order(ORDER, EVIDENCE, llm_call=lambda prompt: json.dumps(result))
    assert answer["investigation_status"] == "NEEDS_REVIEW"
    assert answer["engine_facts"]["action_type"] == "CLAIM"


def test_model_output_never_changes_authoritative_financial_facts():
    result = valid_result()
    result["summary"] = "Amount 418460 VND is recorded in supplied facts."
    answer = investigate_order(ORDER, EVIDENCE, llm_call=lambda prompt: json.dumps(result))
    assert answer["engine_facts"]["action_amount_vnd"] == 418460
    assert answer["recommended_actions"][0]["action"] == "CLAIM"
    # This fixture deliberately omits the authoritative root_cause_code, so the
    # model response must fail closed rather than surface an inconsistent explanation.
    assert answer["explanation_source"] == "STANDARD_RULE_EXPLANATION_VERIFIED_FALLBACK"
    assert answer["summary"] != result["summary"]

@pytest.mark.parametrize("bad", [
    "−418.460 VND", "418.46.0 VND", "Tiền đã được chuyển",
    "Đề nghị hoàn tiền thay vì khiếu nại", "Người mua: Nguyễn Văn A",
])
def test_dev1_p0_02_model_authored_financial_and_pii_claims_never_render(bad):
    result=valid_result(); result["summary"]=bad; result["root_cause_explanation"]=bad
    answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p:json.dumps(result,ensure_ascii=False))
    assert bad not in answer["summary"]
    assert bad not in answer["root_cause_explanation"]
    assert answer["recommended_actions"][0]["action"] == "CLAIM"

def test_model_action_reason_cannot_override_backend_action():
    result=valid_result(); result["recommended_actions"][0]["reason"]="Đề nghị hoàn tiền thay vì khiếu nại"
    answer=investigate_order(ORDER,EVIDENCE,llm_call=lambda p:json.dumps(result,ensure_ascii=False))
    assert answer["recommended_actions"][0]["action"] == "CLAIM"
    assert "hoàn tiền thay vì khiếu nại" not in answer["recommended_actions"][0]["reason"]
