import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from services.authorization import list_consents_for_authenticated_role, is_authenticated_owner
from services.data_client import DataAccessDeniedError

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


class ConsentClient:
    def __init__(self, result=None, error=None):
        self.calls = []
        self.result = result or []
        self.error = error

    def list_consents(self, merchant_id):
        self.calls.append(merchant_id)
        if self.error:
            raise self.error
        return self.result


def test_accountant_dashboard_skips_protected_consent_endpoint():
    client = ConsentClient()
    context = {"user_id": "USR-004", "merchants": [{"merchant_id": "MCH-011", "role": "ACCOUNTANT"}]}
    assert list_consents_for_authenticated_role(client, mode="api", context=context, merchant_id="MCH-011") == []
    assert client.calls == []
    assert not is_authenticated_owner(context, "MCH-011")


def test_owner_dashboard_reads_consent_from_backend():
    rows = [{"consent_id": "CNS-1", "status": "GRANTED"}]
    client = ConsentClient(result=rows)
    context = {"user_id": "USR-005", "merchants": [{"merchant_id": "MCH-011", "role": "OWNER"}]}
    assert list_consents_for_authenticated_role(client, mode="api", context=context, merchant_id="MCH-011") == rows
    assert client.calls == ["MCH-011"]
    assert is_authenticated_owner(context, "MCH-011")


def test_owner_consent_authorization_error_is_not_suppressed():
    client = ConsentClient(error=DataAccessDeniedError("HTTP 403"))
    context = {"user_id": "USR-005", "merchants": [{"merchant_id": "MCH-011", "role": "OWNER"}]}
    with pytest.raises(DataAccessDeniedError, match="HTTP 403"):
        list_consents_for_authenticated_role(client, mode="api", context=context, merchant_id="MCH-011")
    assert client.calls == ["MCH-011"]


def _run_frontend_helper(function_name, args):
    node = shutil.which("node")
    assert node, "Node.js is required for frontend behavioral tests"
    pattern = rf"function {function_name}\([^)]*\) \{{.*?\n  \}}"
    match = re.search(pattern, HTML, re.S)
    assert match, f"{function_name} helper missing"
    script = match.group(0) + f"\nprocess.stdout.write(JSON.stringify({function_name}(...{json.dumps(args)})));"
    completed = subprocess.run([node, "-e", script], check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_frontend_keeps_proposal_order_and_display_statuses_separate_for_us06():
    # Use Dev1's captured API v2.1 proposal and order responses, not synthetic strings.
    captures = json.loads((ROOT / "handover" / "api_samples_2c69a74.json").read_text(encoding="utf-8"))["captures"]
    proposal = next(row["response"] for row in captures if row["name"] == "L2_no_checker")
    order = next(row["response"] for row in captures if row["name"] == "ORD-01255_detail")
    mapped = _run_frontend_helper("mapCanonicalOrderStatuses", [proposal, order])
    assert mapped == {
        "backendStatus": "PENDING_L2",
        "orderStatus": "BOOK_MISMATCH",
        "displayStatus": "PENDING_SECOND_APPROVER",
    }


def test_frontend_matched_order_status_does_not_overwrite_proposal_state():
    mapped = _run_frontend_helper("mapCanonicalOrderStatuses", [
        {"status": "PROPOSED", "display_status": "PROPOSED"},
        {"status": "MATCHED"},
    ])
    assert mapped["backendStatus"] == "PROPOSED"
    assert mapped["orderStatus"] == "MATCHED"
    assert mapped["displayStatus"] == "PROPOSED"


def test_live_controls_are_not_blanket_disabled_after_streamlit_render():
    assert _run_frontend_helper("shouldDisablePrototypeControls", ["api"]) is False
    assert _run_frontend_helper("shouldDisablePrototypeControls", ["mock"]) is True
    assert 'if (shouldDisablePrototypeControls(config.mode)) {' in HTML
    assert 'Backend action is not implemented in this integration checkpoint.' not in HTML


def test_live_governance_and_consent_writes_remain_backend_event_driven():
    assert 'emit("governance_action"' in HTML
    assert 'emit("grant_consent"' in HTML
    assert 'emit("withdraw_consent"' in HTML
    # Live capture listener stops prototype click handlers; server response refreshes state.
    assert 'event.stopImmediatePropagation();' in HTML
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'client.list_proposals(active)' in app
    assert 'client.list_audit(active)' in app
    assert 'is_authenticated_owner(st.session_state.niche_context, active)' in app


def test_initial_and_refresh_dashboards_share_owner_only_consent_reader():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert app.count("list_consents_for_authenticated_role(") == 2
    # Direct reads are retained only after successful Owner grant/withdraw writes.
    assert app.count("client.list_consents(active)") == 2


def test_l2_self_approval_is_blocked_for_same_authenticated_actor_using_real_capture():
    captures = json.loads((ROOT / "handover" / "api_samples_2c69a74.json").read_text(encoding="utf-8"))["captures"]
    proposal = next(row["response"] for row in captures if row["name"] == "L2_no_checker")
    order = {"status": "BOOK_MISMATCH"}
    mapped = _run_frontend_helper("mapCanonicalOrderStatuses", [proposal, order])
    view_model = {**mapped, "state": "Pending L2", "approver1Id": proposal["approvals"][0]["approver_id"]}
    assert _run_frontend_helper("isSelfApprovalBlocked", [view_model, "USR-005"]) is True
    assert _run_frontend_helper("isSelfApprovalBlocked", [view_model, "USR-006"]) is False
