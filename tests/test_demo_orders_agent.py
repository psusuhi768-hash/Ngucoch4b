import json
from pathlib import Path
from agent.investigator import investigate_order, _canonical_evidence

ROOT = Path(__file__).resolve().parents[1]
ORDERS = json.loads((ROOT / "mocks" / "order_details.json").read_text(encoding="utf-8"))
EVIDENCE = json.loads((ROOT / "mocks" / "order_evidence.json").read_text(encoding="utf-8"))
EV_BY_ID = {row["order_id"]: row for row in EVIDENCE}

def scoped_evidence(order):
    wrapper = EV_BY_ID[order["order_id"]]
    assert wrapper["merchant_id"] == order["merchant_id"]
    return [{**item, "merchant_id": wrapper["merchant_id"], "order_id": wrapper["order_id"]}
            for item in wrapper["items"]]

def model_output(order, evidence):
    refs = [item["evidence_ref"] for item in _canonical_evidence(order, evidence)]
    return json.dumps({
        "order_id": order["order_id"],
        "summary": "Dữ liệu nguồn đã được đối chiếu; cần người có thẩm quyền xem xét.",
        "order_status": order["status"],
        "root_cause_code": order["root_cause_code"],
        "root_cause_explanation": "Nguyên nhân được trình bày theo dữ kiện Rule Engine và chứng từ đã xác minh.",
        "root_cause_confidence": order["confidence_level"],
        "evidence_refs": refs,
        "customer_money_risk": "UNKNOWN",
        "recommended_actions": [{
            "action": order["action_type"],
            "reason": "Đây là bản nháp để con người xem xét; chưa thực hiện giao dịch.",
            "evidence_refs": refs
        }],
        "missing_information": [],
        "investigation_status": "COMPLETED"
    }, ensure_ascii=False)

def test_four_mandatory_demo_orders_keep_backend_action():
    expected = {
        "ORD-00047": "CLAIM",
        "ORD-00373": "REFUND",
        "ORD-01255": "JOURNAL_CORRECTION",
        "ORD-02186": "NO_ACTION_WAIT",
    }
    for order in ORDERS:
        evidence = scoped_evidence(order)
        calls = []
        result = investigate_order(
            order, evidence,
            llm_call=lambda prompt, o=order, e=evidence: (calls.append(prompt) or model_output(o, e))
        )
        assert result["investigation_status"] == "COMPLETED"
        assert result["recommended_actions"][0]["action"] == expected[order["order_id"]]
        if order["action_type"] == "NO_ACTION_WAIT":
            assert calls == []
        else:
            assert result["explanation_source"] == "STANDARD_RULE_EXPLANATION_VERIFIED_FALLBACK"
            assert result["model_explanation_used"] is False
