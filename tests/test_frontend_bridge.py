import pytest
from frontend_bridge import normalize_bridge_event, event_matches_context

def ev(**updates):
    base={"event_type":"select_order","event_id":"evt-123","bridge_version":"1.0",
          "context_version":7,"merchant_id":"MCH-018","order_id":"ORD-00047"}
    base.update(updates)
    return base

def test_accepts_select_order_with_versioned_context():
    assert normalize_bridge_event(ev()) == ev()

@pytest.mark.parametrize("bad", [["select_order"], {"bad":"object"}, 7, None])
def test_malformed_event_type_never_crashes(bad):
    assert normalize_bridge_event(ev(event_type=bad)) is None

def test_rejects_unknown_event():
    assert normalize_bridge_event(ev(event_type="approve_proposal")) is None

def test_rejects_bad_bridge_or_context_version():
    assert normalize_bridge_event(ev(bridge_version="2.0")) is None
    assert normalize_bridge_event(ev(context_version=True)) is None
    assert normalize_bridge_event(ev(context_version=-1)) is None

def test_rejects_bad_ids_and_shape():
    assert normalize_bridge_event(ev(merchant_id="MCH-9999")) is None
    assert normalize_bridge_event(ev(order_id="../secret")) is None
    assert normalize_bridge_event([]) is None

def test_session_changed_browser_event_is_not_trusted():
    assert normalize_bridge_event(ev(event_type="session_changed")) is None

def test_event_context_must_match_current_context():
    event=normalize_bridge_event(ev())
    assert event_matches_context(event,merchant_id="MCH-018",context_version=7)
    assert not event_matches_context(event,merchant_id="MCH-011",context_version=7)
    assert not event_matches_context(event,merchant_id="MCH-018",context_version=8)

def test_merchant_changed_event():
    raw=ev(event_type="merchant_changed")
    raw.pop("order_id")
    assert normalize_bridge_event(raw)["merchant_id"]=="MCH-018"

def test_draft_state_event_requires_boolean_and_no_order_id():
    raw={"event_type":"draft_state_changed","event_id":"evt-draft","bridge_version":"1.0",
         "context_version":7,"merchant_id":"MCH-018","has_unsaved_draft":True}
    assert normalize_bridge_event(raw)["has_unsaved_draft"] is True
    assert normalize_bridge_event({**raw,"has_unsaved_draft":"yes"}) is None


def test_export_orders_event_is_allowed_without_browser_identity():
    from frontend_bridge import normalize_bridge_event
    event={"event_type":"export_orders_csv","event_id":"e1","bridge_version":"1.0","context_version":1}
    assert normalize_bridge_event(event)["event_type"]=="export_orders_csv"


def test_export_evidence_pack_event_requires_valid_order_and_format():
    from frontend_bridge import normalize_bridge_event
    base={"event_type":"export_evidence_pack","event_id":"e2","bridge_version":"1.0","context_version":1,
          "merchant_id":"MCH-018","order_id":"ORD-00047","format":"json"}
    assert normalize_bridge_event(base)["format"]=="json"
    assert normalize_bridge_event({**base,"format":"exe"}) is None


def test_governance_event_requires_server_target_and_positive_version():
    base={"event_type":"governance_action","event_id":"g1","bridge_version":"1.0","context_version":7,
          "merchant_id":"MCH-018","action":"approve_l2","proposal_id":"PRP-1234567890","expected_version":2}
    assert normalize_bridge_event(base)["action"]=="approve_l2"
    assert normalize_bridge_event({**base,"expected_version":0}) is None
    assert normalize_bridge_event({**base,"action":"execute_payment"}) is None


def test_consent_events_require_explicit_scope_and_expiry():
    base={"event_type":"grant_consent","event_id":"c1","bridge_version":"1.0","context_version":7,
          "merchant_id":"MCH-018","consent_text_version":"v1","data_scope":["VERIFIED_REVENUE"],"expiry":"2027-01-01T00:00:00Z"}
    assert normalize_bridge_event(base)["data_scope"]==["VERIFIED_REVENUE"]
    assert normalize_bridge_event({**base,"data_scope":["ALL_DATA"]}) is None
