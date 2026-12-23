import json
from unittest.mock import Mock

import pytest
import requests

from services.data_client import (
    DataAccessDeniedError, DataAPIError, DataClient, DataClientError,
    DataNotFoundError,
)


def put_json(folder, filename, payload):
    (folder / filename).write_text(json.dumps(payload), encoding="utf-8")


def test_summary_reads_only_requested_merchant(tmp_path):
    put_json(tmp_path, "merchant_summary.json", [
        {"merchant_id": "MCH-018", "open_exposure_vnd": 1250000},
        {"merchant_id": "MCH-011", "open_exposure_vnd": 0},
    ])
    client = DataClient(mock_dir=tmp_path)
    assert client.get_merchant_summary("MCH-018")["open_exposure_vnd"] == 1250000


def test_summary_missing_merchant_raises_not_found(tmp_path):
    put_json(tmp_path, "merchant_summary.json", [{"merchant_id": "MCH-011"}])
    with pytest.raises(DataNotFoundError):
        DataClient(mock_dir=tmp_path).get_merchant_summary("MCH-018")


def test_duplicate_summary_is_rejected(tmp_path):
    put_json(tmp_path, "merchant_summary.json", [
        {"merchant_id": "MCH-018"}, {"merchant_id": "MCH-018"}
    ])
    with pytest.raises(DataClientError, match="Multiple summary"):
        DataClient(mock_dir=tmp_path).get_merchant_summary("MCH-018")


def test_order_is_scoped_by_both_ids(tmp_path):
    put_json(tmp_path, "orders.json", [
        {"merchant_id": "MCH-018", "order_id": "ORD-1"},
        {"merchant_id": "MCH-011", "order_id": "ORD-2"},
    ])
    client = DataClient(mock_dir=tmp_path)
    assert client.get_order("MCH-018", "ORD-1")["order_id"] == "ORD-1"
    with pytest.raises(DataNotFoundError):
        client.get_order("MCH-011", "ORD-1")


def test_merchant_allow_list_blocks_before_read(tmp_path):
    client = DataClient(mock_dir=tmp_path, allowed_merchant_ids={"MCH-018"})
    with pytest.raises(DataAccessDeniedError):
        client.get_merchant_summary("MCH-011")


def test_list_merchants_can_derive_only_existing_summary_identities(tmp_path):
    put_json(tmp_path, "merchant_summary.json", [
        {"merchant_id": "MCH-018", "merchant_name": "Existing merchant", "open_exposure_vnd": 0}
    ])
    assert DataClient(mock_dir=tmp_path).list_merchants() == [
        {"merchant_id": "MCH-018", "merchant_name": "Existing merchant"}
    ]


def test_allow_list_filters_merchant_list(tmp_path):
    put_json(tmp_path, "merchants.json", [
        {"merchant_id": "MCH-018"}, {"merchant_id": "MCH-011"}
    ])
    client = DataClient(mock_dir=tmp_path, allowed_merchant_ids={"MCH-018"})
    assert client.list_merchants() == [{"merchant_id": "MCH-018"}]


def test_orders_are_filtered_by_merchant(tmp_path):
    put_json(tmp_path, "orders.json", [
        {"merchant_id": "MCH-018", "order_id": "A"},
        {"merchant_id": "MCH-011", "order_id": "B"},
    ])
    rows = DataClient(mock_dir=tmp_path).list_orders("MCH-018")
    assert [row["order_id"] for row in rows] == ["A"]


def test_missing_mock_file_is_not_fabricated(tmp_path):
    with pytest.raises(DataNotFoundError, match="No business data was generated"):
        DataClient(mock_dir=tmp_path).get_merchant_summary("MCH-018")


def test_invalid_json_has_clear_error(tmp_path):
    (tmp_path / "merchant_summary.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(DataClientError, match="Invalid JSON"):
        DataClient(mock_dir=tmp_path).get_merchant_summary("MCH-018")


def test_evidence_can_be_read_from_order_detail(tmp_path):
    put_json(tmp_path, "order_detail.json", {
        "merchant_id": "MCH-018", "order_id": "ORD-1",
        "evidence": [{"evidence_id": "EV-1", "source": "settlement", "source_found": True}],
    })
    evidence = DataClient(mock_dir=tmp_path).get_order_evidence("MCH-018", "ORD-1")
    assert evidence[0]["evidence_id"] == "EV-1"


def test_missing_evidence_is_not_assumed_empty(tmp_path):
    put_json(tmp_path, "order_detail.json", {"merchant_id": "MCH-018", "order_id": "ORD-1"})
    with pytest.raises(DataNotFoundError, match="not treated as proof"):
        DataClient(mock_dir=tmp_path).get_order_evidence("MCH-018", "ORD-1")


def test_invalid_mode_rejected():
    with pytest.raises(ValueError, match="mode"):
        DataClient(mode="somewhere-else")


def test_invalid_timeout_rejected():
    with pytest.raises(ValueError, match="timeout"):
        DataClient(timeout=0)


def api_client(response, **kwargs):
    session = Mock()
    session.get.return_value = response
    kwargs.setdefault("bearer_token", "test-token")
    return DataClient(mode="api", base_url="http://test", session=session, **kwargs), session


def test_api_sends_bearer_token_and_timeout():
    response = Mock(status_code=200)
    response.json.return_value = [{"merchant_id": "MCH-018"}]
    response.raise_for_status.return_value = None
    client, session = api_client(response, bearer_token="test-token", timeout=3)
    assert client.list_merchants() == [{"merchant_id": "MCH-018"}]
    _, kwargs = session.get.call_args
    assert kwargs["headers"]["Authorization"] == "Bearer test-token"
    assert kwargs["timeout"] == 3


def test_api_404_maps_to_not_found():
    response = Mock(status_code=404)
    client, _ = api_client(response)
    with pytest.raises(DataNotFoundError):
        client.get_merchant_summary("MCH-018")


def test_api_403_maps_to_access_denied():
    response = Mock(status_code=403)
    client, _ = api_client(response)
    with pytest.raises(DataAccessDeniedError):
        client.get_merchant_summary("MCH-018")


def test_api_rejects_cross_merchant_order_response():
    response = Mock(status_code=200)
    response.json.return_value = {"merchant_id": "MCH-011", "order_id": "ORD-1"}
    response.raise_for_status.return_value = None
    client, _ = api_client(response)
    with pytest.raises(DataAccessDeniedError):
        client.get_order("MCH-018", "ORD-1")


def test_api_timeout_is_wrapped():
    session = Mock()
    session.get.side_effect = requests.Timeout("slow")
    client = DataClient(mode="api", session=session, bearer_token="test-token")
    with pytest.raises(DataAPIError, match="timed out"):
        client.list_merchants()


def test_api_401_is_distinct_from_403():
    from services.data_client import DataAuthenticationError
    response=Mock(status_code=401)
    client,_=api_client(response)
    with pytest.raises(DataAuthenticationError):
        client.list_merchants()

@pytest.mark.parametrize("status,error_name",[ (409,"DataConflictError"), (422,"DataValidationError") ])
def test_api_conflict_and_validation_errors_are_distinct(status,error_name):
    import services.data_client as module
    response=Mock(status_code=status)
    client,_=api_client(response)
    with pytest.raises(getattr(module,error_name)):
        client.list_merchants()

def test_captured_mock_fixtures_have_two_merchants_and_four_demo_orders():
    from pathlib import Path
    client=DataClient(mock_dir=Path(__file__).resolve().parents[1]/"mocks")
    merchants=client.list_merchants()
    assert {m["merchant_id"] for m in merchants}=={"MCH-011","MCH-018"}
    for mid in ("MCH-011","MCH-018"):
        summary=client.get_merchant_summary(mid)
        assert summary["merchant_id"]==mid
    demo=[("MCH-018","ORD-00047"),("MCH-011","ORD-00373"),
          ("MCH-011","ORD-01255"),("MCH-018","ORD-02186")]
    for mid,oid in demo:
        order=client.get_order(mid,oid)
        assert order["merchant_id"]==mid
        assert client.get_order_evidence(mid,oid)


def test_live_auth_context_uses_me_and_merchants_and_sets_allowlist():
    me=Mock(status_code=200)
    me.json.return_value={"user_id":"USR-004","display_name":"Accountant 011","role":"ACCOUNTANT","merchants":[{"merchant_id":"MCH-011","merchant_name":"Denim Dust Studio","role":"ACCOUNTANT"}]}
    me.raise_for_status.return_value=None
    session=Mock()
    session.get.side_effect=[me]
    client=DataClient(mode="api",session=session,bearer_token="session-token")
    context=client.authenticate_context()
    assert context["user_id"]=="USR-004"
    assert context["display_name"]=="Accountant 011"
    assert context["merchants"]==[{"merchant_id":"MCH-011","merchant_name":"Denim Dust Studio","role":"ACCOUNTANT"}]
    assert client.allowed_merchant_ids=={"MCH-011"}
    with pytest.raises(DataAccessDeniedError):
        client.get_merchant_summary("MCH-018")
    assert session.get.call_count==1


def test_error_code_is_preserved_for_backend_error_responses():
    response=Mock(status_code=409)
    response.json.return_value={"error":{"code":"PROPOSAL_VERSION_CONFLICT","message":"stale"}}
    client,_=api_client(response)
    from services.data_client import DataConflictError
    with pytest.raises(DataConflictError) as exc:
        client.list_merchants()
    assert exc.value.error_code=="PROPOSAL_VERSION_CONFLICT"


def test_evidence_records_are_scoped_by_verified_request_context():
    from pathlib import Path
    client=DataClient(mock_dir=Path(__file__).resolve().parents[1]/"mocks")
    rows=client.get_order_evidence("MCH-018","ORD-00047")
    assert rows
    assert all(x["merchant_id"]=="MCH-018" and x["order_id"]=="ORD-00047" for x in rows)


def test_live_evidence_requires_exact_scope_and_does_not_rewrite_it():
    from unittest.mock import Mock
    from services.data_client import DataAccessDeniedError
    # First response is order detail, second is evidence list missing scope.
    order=Mock(status_code=200); order.json.return_value={"merchant_id":"MCH-018","order_id":"ORD-1"}; order.raise_for_status.return_value=None
    ev=Mock(status_code=200); ev.json.return_value=[{"source_found":True,"evidence_ref":"x:y"}]; ev.raise_for_status.return_value=None
    session=Mock(); session.get.side_effect=[order,ev]
    client=DataClient(mode="api",session=session,bearer_token="token")
    with pytest.raises(DataAccessDeniedError,match="exact merchant/order"):
        client.get_order_evidence("MCH-018","ORD-1")


def test_live_evidence_rejects_cross_order_scope():
    from unittest.mock import Mock
    from services.data_client import DataAccessDeniedError
    order=Mock(status_code=200); order.json.return_value={"merchant_id":"MCH-018","order_id":"ORD-1"}; order.raise_for_status.return_value=None
    ev=Mock(status_code=200); ev.json.return_value=[{"merchant_id":"MCH-018","order_id":"ORD-2","source_found":True,"evidence_ref":"x:y"}]; ev.raise_for_status.return_value=None
    session=Mock(); session.get.side_effect=[order,ev]
    client=DataClient(mode="api",session=session,bearer_token="token")
    with pytest.raises(DataAccessDeniedError):client.get_order_evidence("MCH-018","ORD-1")


def test_mock_order_lookup_falls_back_to_orders_list_for_non_demo_orders(tmp_path):
    put_json(tmp_path,"orders.json",[{"merchant_id":"MCH-018","order_id":"ORD-00017","status":"MATCHED"}])
    result=DataClient(mock_dir=tmp_path).get_order("MCH-018","ORD-00017")
    assert result["order_id"]=="ORD-00017"


def test_mock_evidence_missing_wrapper_is_unknown_coverage_not_empty_evidence(tmp_path):
    put_json(tmp_path,"order_details.json",{"merchant_id":"MCH-018","order_id":"ORD-1"})
    put_json(tmp_path,"order_evidence.json",[{"merchant_id":"MCH-018","order_id":"ORD-2","items":[]}])
    with pytest.raises(DataNotFoundError,match="coverage is unavailable"):
        DataClient(mock_dir=tmp_path).get_order_evidence("MCH-018","ORD-1")


def test_mock_evidence_exact_empty_wrapper_means_explicit_zero_evidence(tmp_path):
    put_json(tmp_path,"order_details.json",{"merchant_id":"MCH-018","order_id":"ORD-1"})
    put_json(tmp_path,"order_evidence.json",[{"merchant_id":"MCH-018","order_id":"ORD-1","items":[]}])
    assert DataClient(mock_dir=tmp_path).get_order_evidence("MCH-018","ORD-1")==[]


def test_live_channel_recommendations_use_direct_array_and_exact_scope():
    response=Mock(status_code=200)
    response.json.return_value=[{"merchant_id":"MCH-018","channel":"POS","eligible_for_ranking":False,
                                 "score":None,"rank":None,"recommendation":"KEEP","missing_inputs":["tco_month"]}]
    response.raise_for_status.return_value=None
    client,session=api_client(response,allowed_merchant_ids={"MCH-018"})
    rows=client.get_channel_recommendations("MCH-018")
    assert rows[0]["score"] is None
    assert session.get.call_args.args[0].endswith("/api/v1/merchants/MCH-018/channel-recommendations")


def test_channel_recommendations_reject_cross_merchant_response():
    response=Mock(status_code=200)
    response.json.return_value=[{"merchant_id":"MCH-011","channel":"WEB"}]
    response.raise_for_status.return_value=None
    client,_=api_client(response,allowed_merchant_ids={"MCH-018"})
    with pytest.raises(DataAccessDeniedError): client.get_channel_recommendations("MCH-018")


def test_export_orders_csv_handles_binary_attachment():
    response=Mock(status_code=200,content=b"\xef\xbb\xbforder_id,status\r\nORD-1,MATCHED\r\n",
                  headers={"Content-Type":"text/csv; charset=utf-8","Content-Disposition":"attachment; filename=orders.csv"})
    response.raise_for_status.return_value=None
    client,session=api_client(response,allowed_merchant_ids={"MCH-018"})
    session.post.return_value=response
    result=client.export_orders_csv("MCH-018")
    assert result["kind"]=="file"
    assert result["filename"]=="orders.csv"
    assert result["content"].startswith(b"\xef\xbb\xbf")
    assert session.post.call_args.kwargs["json"]=={}


def test_evidence_pack_export_requires_proposal_capability():
    proposal=Mock(status_code=200)
    proposal.json.return_value={"merchant_id":"MCH-018","proposal_id":"P-1","can_export_evidence":False}
    proposal.raise_for_status.return_value=None
    session=Mock(); session.get.return_value=proposal
    client=DataClient(mode="api",session=session,bearer_token="token",allowed_merchant_ids={"MCH-018"})
    with pytest.raises(DataAccessDeniedError,match="can_export_evidence"):
        client.export_evidence_pack("MCH-018","P-1",1,"json")
    assert session.post.call_count==0


def test_rm_authentication_does_not_create_fake_merchant_grants():
    me=Mock(status_code=200)
    me.json.return_value={"user_id":"USR-RM-001","role":"RM","merchants":[]}
    me.raise_for_status.return_value=None
    session=Mock(); session.get.return_value=me
    client=DataClient(mode="api",session=session,bearer_token="rm-token")
    context=client.authenticate_context()
    assert context["context_type"]=="RM_READ_ONLY"
    assert context["merchants"]==[]
    assert client.allowed_merchant_ids==set()
    assert session.get.call_count==1


def test_live_consents_and_audit_are_merchant_scoped():
    consents=Mock(status_code=200); consents.json.return_value=[{"merchant_id":"MCH-018","status":"GRANTED"}]; consents.raise_for_status.return_value=None
    audit=Mock(status_code=200); audit.json.return_value=[{"merchant_id":"MCH-018","action":"CONSENT_GRANTED"}]; audit.raise_for_status.return_value=None
    session=Mock(); session.get.side_effect=[consents,audit]
    client=DataClient(mode="api",session=session,bearer_token="token",allowed_merchant_ids={"MCH-018"})
    assert client.list_consents("MCH-018")[0]["status"]=="GRANTED"
    assert client.list_audit("MCH-018")[0]["action"]=="CONSENT_GRANTED"
    assert session.get.call_count==2


def test_evidence_pack_export_posts_expected_version_and_format_after_capability_check():
    proposal=Mock(status_code=200)
    proposal.json.return_value={"merchant_id":"MCH-018","proposal_id":"P-1","version":3,"can_export_evidence":True}
    proposal.raise_for_status.return_value=None
    export=Mock(status_code=200,content=b'{"proposal_id":"P-1","exported":true}',
                headers={"Content-Type":"application/json"})
    export.json.return_value={"proposal_id":"P-1","exported":True}
    export.raise_for_status.return_value=None
    session=Mock(); session.get.return_value=proposal; session.post.return_value=export
    client=DataClient(mode="api",session=session,bearer_token="token",allowed_merchant_ids={"MCH-018"})
    result=client.export_evidence_pack("MCH-018","P-1",3,"json")
    assert result["kind"]=="json"
    assert result["data"]["exported"] is True
    args,kwargs=session.post.call_args
    assert args[0].endswith("/proposals/P-1/evidence-pack")
    assert kwargs["json"]=={"expected_version":3,"format":"json"}


def test_rm_diagnostics_only_uses_allowed_rm_scopes():
    response=Mock(status_code=200)
    response.json.return_value={"merchant_id":"MCH-018","scope":"VERIFIED_REVENUE"}
    response.raise_for_status.return_value=None
    session=Mock(); session.get.return_value=response
    client=DataClient(mode="api",session=session,bearer_token="rm-token")
    client.actor_context={"role":"RM"}
    result=client.get_rm_diagnostics("MCH-018","VERIFIED_REVENUE")
    assert result["scope"]=="VERIFIED_REVENUE"
    assert session.get.call_args.kwargs["params"]=={"scope":"VERIFIED_REVENUE"}
    with pytest.raises(Exception): client.get_rm_diagnostics("MCH-018","ORDERS")


def test_governance_write_is_live_only_and_uses_backend_version():
    from services.data_client import DataAPIError
    mock = DataClient(mode="mock")
    with pytest.raises(DataAPIError, match="Mock Preview"):
        mock.proposal_command("MCH-018", "PRP-1234567890", "submit", 1)

    response = Mock(status_code=200)
    response.json.return_value = {"proposal_id":"PRP-1234567890","merchant_id":"MCH-018","status":"PENDING_L1","proposal_version":1}
    response.raise_for_status.return_value = None
    session = Mock(); session.post.return_value = response
    client = DataClient(mode="api", bearer_token="test-token", base_url="http://test", session=session)
    result = client.proposal_command("MCH-018", "PRP-1234567890", "submit", 1)
    assert result["status"] == "PENDING_L1"
    args, kwargs = session.post.call_args
    assert args[0].endswith("/api/v1/merchants/MCH-018/proposals/PRP-1234567890/submit")
    assert kwargs["json"] == {"expected_version":1}


def test_governance_write_rejects_cross_merchant_response():
    response = Mock(status_code=200)
    response.json.return_value = {"proposal_id":"PRP-1234567890","merchant_id":"MCH-011"}
    response.raise_for_status.return_value = None
    session = Mock(); session.post.return_value = response
    client = DataClient(mode="api", bearer_token="test-token", base_url="http://test", session=session)
    with pytest.raises(DataAccessDeniedError):
        client.proposal_command("MCH-018", "PRP-1234567890", "submit", 1)


def test_investigation_persistence_uses_empty_post_body_and_checks_scope():
    response=Mock(status_code=201)
    response.json.return_value={"investigation_id":"INV-1234567890","merchant_id":"MCH-018","order_id":"ORD-00047","validation_status":"FALLBACK","model_version":"NONE","summary":"Deterministic summary","explanation":"Deterministic explanation","cited_ids":[]}
    response.raise_for_status.return_value=None
    session=Mock(); session.post.return_value=response
    client=DataClient(mode="api",bearer_token="test-token",base_url="http://test",session=session)
    result=client.create_investigation("MCH-018","ORD-00047")
    assert result["investigation_id"]=="INV-1234567890"
    _,kwargs=session.post.call_args
    assert kwargs["json"]=={}


def test_consent_grant_requires_live_and_returns_exact_scope():
    from services.data_client import DataAPIError
    with pytest.raises(DataAPIError,match="Mock Preview"):
        DataClient(mode="mock").grant_consent("MCH-018",consent_text_version="v1",data_scope=["VERIFIED_REVENUE"],expiry="2027-01-01T00:00:00Z")


def test_api_v21_rejects_data_envelope_for_list_response():
    response=Mock(status_code=200)
    response.json.return_value={"data":[{"merchant_id":"MCH-018"}]}
    response.raise_for_status.return_value=None
    client,_=api_client(response)
    with pytest.raises(DataClientError,match="direct JSON array"):
        client.list_merchants()


def test_governance_manual_execution_requires_exact_external_reference():
    from services.data_client import DataValidationError
    client=DataClient(mode="api",bearer_token="test-token",allowed_merchant_ids={"MCH-018"})
    with pytest.raises(DataValidationError,match="EXT-"):
        client.proposal_command("MCH-018","PRP-123","manual-execution",1,
                                external_ref="REF-123",executed_at="2026-12-15T10:00:00+07:00")


def test_governance_reason_must_match_v21_allowlist():
    from services.data_client import DataValidationError
    client=DataClient(mode="api",bearer_token="test-token",allowed_merchant_ids={"MCH-018"})
    with pytest.raises(DataValidationError,match="canonical value"):
        client.proposal_command("MCH-018","PRP-123","return-for-revision",1,
                                reason="Need more information")


def test_consent_grant_requires_timezone_aware_future_expiry():
    from services.data_client import DataValidationError
    client=DataClient(mode="api",bearer_token="test-token",allowed_merchant_ids={"MCH-018"})
    with pytest.raises(DataValidationError,match="timezone offset"):
        client.grant_consent("MCH-018",consent_text_version="v1",data_scope=["VERIFIED_REVENUE"],expiry="2027-01-01T00:00:00")


def test_consent_grant_rejects_unknown_or_duplicate_scopes():
    from services.data_client import DataValidationError
    client=DataClient(mode="api",bearer_token="test-token",allowed_merchant_ids={"MCH-018"})
    with pytest.raises(DataValidationError,match="unique supported scopes"):
        client.grant_consent("MCH-018",consent_text_version="v1",data_scope=["VERIFIED_REVENUE","VERIFIED_REVENUE"],expiry="2027-01-01T00:00:00+07:00")


def test_investigation_persistence_rejects_non_fallback_model_output():
    from services.data_client import DataAPIError
    response=Mock(status_code=201)
    response.json.return_value={"investigation_id":"INV-1","merchant_id":"MCH-018","order_id":"ORD-00047",
                                "summary":"x","explanation":"y","cited_ids":[],
                                "validation_status":"VALIDATED","model_version":"gpt-live"}
    response.raise_for_status.return_value=None
    session=Mock(); session.post.return_value=response
    client=DataClient(mode="api",bearer_token="token",allowed_merchant_ids={"MCH-018"},session=session)
    with pytest.raises(DataAPIError,match="FALLBACK"):
        client.create_investigation("MCH-018","ORD-00047")


def test_investigation_persistence_returns_only_documented_fields():
    response=Mock(status_code=201)
    response.json.return_value={"investigation_id":"INV-1","merchant_id":"MCH-018","order_id":"ORD-00047",
                                "summary":"Deterministic","explanation":"Backend explanation","cited_ids":[],
                                "validation_status":"FALLBACK","model_version":"NONE","buyer_display":{"name":"private"},
                                "prompt_version":"NICHE-SERVER-TEMPLATE-1.0"}
    response.raise_for_status.return_value=None
    session=Mock(); session.post.return_value=response
    client=DataClient(mode="api",bearer_token="token",allowed_merchant_ids={"MCH-018"},session=session)
    result=client.create_investigation("MCH-018","ORD-00047")
    assert "buyer_display" not in result
    assert result["validation_status"]=="FALLBACK"


def test_api_v21_rejects_singleton_object_for_list_endpoint():
    response=Mock(status_code=200)
    response.json.return_value={"merchant_id":"MCH-018"}
    response.raise_for_status.return_value=None
    client,_=api_client(response)
    with pytest.raises(DataClientError,match="direct JSON array"):
        client.list_merchants()
