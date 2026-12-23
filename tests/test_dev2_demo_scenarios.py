"""Scenario-level Dev2 smoke tests using captured API fixtures (not Live E2E)."""
from pathlib import Path
from services.data_client import DataClient, DataAccessDeniedError
from agent.investigator import investigate_order

ROOT = Path(__file__).resolve().parents[1]


def client(merchant_ids=None):
    return DataClient(mode="mock", mock_dir=ROOT / "mocks", allowed_merchant_ids=merchant_ids)


def test_four_required_demo_orders_keep_engine_truth_and_safe_fallback():
    cases = [
        ("MCH-018", "ORD-00047", "COD_NOT_REMITTED", "CLAIM", 418460, 1),
        ("MCH-011", "ORD-00373", "DUPLICATE_CAPTURE", "REFUND", 931000, 2),
        ("MCH-018", "ORD-02186", "IN_TRANSIT", "NO_ACTION_WAIT", None, 0),
        ("MCH-011", "ORD-01255", "STALE_FEE_SCHEDULE", "JOURNAL_CORRECTION", 2940, 2),
    ]
    dc = client({"MCH-011", "MCH-018"})
    for merchant_id, order_id, root, action, amount, approval_levels in cases:
        order = dc.get_order(merchant_id, order_id)
        evidence = dc.get_order_evidence(merchant_id, order_id)
        assert order["root_cause_code"] == root
        assert order["action_type"] == action
        assert order["approval_levels"] == approval_levels
        if amount is None:
            assert order.get("action_amount_vnd") is None
        else:
            assert order["action_amount_vnd"] == amount
        # No LLM credentials/network required: absent evidence or LLM failure falls back.
        result = investigate_order(order, evidence, llm_call=lambda _: (_ for _ in ()).throw(RuntimeError("offline test")))
        assert result["order_id"] == order_id
        if action == "NO_ACTION_WAIT":
            assert result["recommended_actions"][0]["action"] == action
        elif result["evidence_refs"]:
            assert result["recommended_actions"][0]["action"] == action
        else:
            assert result["recommended_actions"] == []
        if action == "NO_ACTION_WAIT":
            assert result["investigation_status"] == "COMPLETED"
            assert "chưa phải thất thoát" in result["summary"]
            assert result["engine_facts"]["expected_net_vnd"] == 120990
            assert result["engine_facts"]["grace_deadline"] == "2026-12-03"
        else:
            assert result["investigation_status"] == "NEEDS_REVIEW"
        allowed_refs = {e.get("evidence_ref") for e in evidence if e.get("source_found") is True}
        assert set(result["evidence_refs"]).issubset(allowed_refs)


def test_two_merchant_views_are_scoped_and_cross_tenant_reads_fail():
    dc = client({"MCH-011", "MCH-018"})
    for merchant_id in ("MCH-011", "MCH-018"):
        summary = dc.get_merchant_summary(merchant_id)
        assert summary["merchant_id"] == merchant_id
        assert all(row["merchant_id"] == merchant_id for row in dc.list_orders(merchant_id))
        assert all(row["merchant_id"] == merchant_id for row in dc.get_merchant_channels(merchant_id))
    restricted = client({"MCH-018"})
    try:
        restricted.get_order("MCH-011", "ORD-00373")
    except DataAccessDeniedError:
        pass
    else:
        raise AssertionError("Cross-merchant access was not blocked")


def test_no_action_wait_has_no_financial_amount_or_approval():
    order = client({"MCH-018"}).get_order("MCH-018", "ORD-02186")
    assert order["status"] == "IN_TRANSIT"
    assert order["is_exception"] is False
    assert order["open_exposure_vnd"] == 0
    assert order["action_type"] == "NO_ACTION_WAIT"
    assert order["action_amount_vnd"] is None
    assert order["approval_levels"] == 0


def test_po_confirmed_demo_evidence_ids_match_backend_fixtures():
    dc = client({"MCH-011", "MCH-018"})
    cases = {
        ("MCH-018", "ORD-02186"): {"CTR-0210", "PAY-002183", "SHP-000136"},
        ("MCH-018", "ORD-00047"): {"CTR-0211", "PAY-000045", "SHP-000003"},
        ("MCH-011", "ORD-00373"): {"PAY-000368", "PAY-000369"},
        ("MCH-011", "ORD-01255"): {"CTR-0118", "CTR-0119", "PAY-001254"},
    }
    for (merchant_id, order_id), expected_ids in cases.items():
        refs = {e["record_id"] for e in dc.get_order_evidence(merchant_id, order_id) if e.get("source_found") is True}
        assert expected_ids.issubset(refs)
