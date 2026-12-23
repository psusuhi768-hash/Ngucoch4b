import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "api_v2_1_captures"
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")

def captured_response(name):
    payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return payload["response"]

def run_frontend_ageing_mapper(summary):
    node = shutil.which("node")
    assert node, "Node.js is required for browser-mapping behavioral tests"
    match = re.search(r"function mapAgeingBuckets\(ageingBuckets\) \{.*?\n  \}", HTML, re.S)
    assert match, "Frontend ageing mapper not found"
    script = match.group(0) + "\nprocess.stdout.write(JSON.stringify(mapAgeingBuckets(" + json.dumps(summary["ageing_buckets"]) + ")));"
    result = subprocess.run([node, "-e", script], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)

def test_actual_mch018_api_capture_maps_unknown_ageing_without_reclassification():
    summary = captured_response("MCH-018_summary.json")
    rows = run_frontend_ageing_mapper(summary)
    unknown = next(row for row in rows if row["isUnknown"])
    assert unknown["bucket"] == "Unknown Ageing"
    assert unknown["orders"] == 1
    assert unknown["amount"] == 23000
    assert unknown["bucketKey"] == "UNKNOWN"
    assert sum(row["amount"] or 0 for row in rows) == 1590890

def test_actual_mch011_api_capture_maps_unknown_ageing_without_reclassification():
    summary = captured_response("MCH-011_summary.json")
    rows = run_frontend_ageing_mapper(summary)
    unknown = next(row for row in rows if row["isUnknown"])
    assert unknown["bucket"] == "Unknown Ageing"
    assert unknown["orders"] == 1
    assert unknown["amount"] == 100000
    assert unknown["bucketKey"] == "UNKNOWN"
    assert sum(row["amount"] or 0 for row in rows) == 1838585

def test_actual_api_captures_keep_backend_match_rate_denominator():
    expected = {"MCH-018": (36, 43, 83.72, 59), "MCH-011": (46, 54, 85.19, 59)}
    for merchant, values in expected.items():
        summary = captured_response(f"{merchant}_summary.json")
        assert (summary["matched_orders"], summary["match_rate_denominator"],
                summary["match_rate_pct"], summary["total_orders"]) == values

def test_actual_me_captures_contain_authenticated_merchant_grants():
    for suffix, merchant, name in [("018", "MCH-018", "Organic Góc Bếp"), ("011", "MCH-011", "Denim Dust Studio")]:
        me = captured_response(f"me_{suffix}.json")
        assert me["user_id"] and me["display_name"]
        assert me["merchants"][0]["merchant_id"] == merchant
        assert me["merchants"][0]["merchant_name"] == name


def test_actual_watchlist_capture_contains_no_action_order_02186():
    payload = json.loads((FIXTURES / "MCH-018_watchlist.json").read_text(encoding="utf-8"))
    rows = payload["response"]
    order = next(row for row in rows if row["order_id"] == "ORD-02186")
    assert order["action_type"] == "NO_ACTION_WAIT"
    assert order["queue_group"] == "G4"


def test_data_client_authenticates_using_captured_me_grants_as_authority():
    from unittest.mock import Mock
    from services.data_client import DataClient, DataAccessDeniedError

    me = Mock(status_code=200)
    me.json.return_value = captured_response("me_011.json")
    me.raise_for_status.return_value = None
    session = Mock()
    session.get.return_value = me
    client = DataClient(mode="api", base_url="http://capture.test", session=session, bearer_token="capture-token")

    context = client.authenticate_context()
    assert context["user_id"] == "USR-004"
    assert context["display_name"] == "Accountant 011"
    assert context["merchants"][0]["merchant_id"] == "MCH-011"
    assert context["merchants"][0]["merchant_name"] == "Denim Dust Studio"
    assert client.allowed_merchant_ids == {"MCH-011"}
    assert session.get.call_count == 1
    with __import__("pytest").raises(DataAccessDeniedError):
        client.get_merchant_summary("MCH-018")
