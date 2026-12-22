from datetime import datetime, timedelta, timezone

import pytest

from services.data_client import DataAccessDeniedError, DataClient, DataValidationError


class FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload

    def raise_for_status(self):
        return None


class FakeSession:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return FakeResponse(self.payload)

    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return FakeResponse(self.payload)


def make_client(payload, allowed=("MCH-018",)):
    session = FakeSession(payload)
    client = DataClient(
        mode="api", base_url="https://backend.test", bearer_token="test-token",
        allowed_merchant_ids=allowed, session=session,
    )
    return client, session


def future_expiry():
    return (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()


def authorization_payload():
    return {
        "authorized": True,
        "merchant_id": "MCH-018",
        "order_id": "ORD-00047",
        "consent_purpose": DataClient.EXTERNAL_AI_PURPOSE,
        "consent_text_version": DataClient.EXTERNAL_AI_TERMS,
        "provider": DataClient.EXTERNAL_AI_PROVIDER,
        "model": DataClient.EXTERNAL_AI_MODEL,
        "base_url": DataClient.EXTERNAL_AI_BASE_URL,
        "data_scope": ["EXTERNAL_AI_PROCESSING"],
        "consent_id": "CONSENT-001",
        "authorization_id": "AUTH-001",
        "expiry": future_expiry(),
    }


def test_list_external_ai_consents_requires_exact_merchant_binding():
    client, session = make_client([{"merchant_id": "MCH-018", "consent_id": "C-1"}])
    rows = client.list_external_ai_consents("MCH-018")
    assert rows[0]["consent_id"] == "C-1"
    assert session.calls[0][1].endswith("/merchants/MCH-018/external-ai-consents")


@pytest.mark.parametrize("row", [
    {"consent_id": "C-1"},
    {"merchant_id": "MCH-011", "consent_id": "C-1"},
])
def test_list_external_ai_consents_rejects_missing_or_cross_tenant_binding(row):
    client, _ = make_client([row])
    with pytest.raises(DataAccessDeniedError):
        client.list_external_ai_consents("MCH-018")


@pytest.mark.parametrize("merchant_id", ["", " ", " MCH-018", "../MCH-018", "MCH/018", "MCH-018 "])
def test_external_ai_methods_reject_malformed_merchant_id_before_network(merchant_id):
    client, session = make_client([])
    with pytest.raises(DataValidationError):
        client.list_external_ai_consents(merchant_id)
    assert session.calls == []


def test_grant_external_ai_consent_sends_canonical_policy_and_checks_response():
    response = {
        "merchant_id": "MCH-018",
        "consent_purpose": DataClient.EXTERNAL_AI_PURPOSE,
        "consent_id": "CONSENT-001",
    }
    client, session = make_client(response)
    result = client.grant_external_ai_consent("MCH-018", expiry=future_expiry())
    method, url, kwargs = session.calls[0]
    assert method == "POST"
    assert url.endswith("/merchants/MCH-018/external-ai-consents")
    assert kwargs["json"]["provider"] == DataClient.EXTERNAL_AI_PROVIDER
    assert kwargs["json"]["model"] == DataClient.EXTERNAL_AI_MODEL
    assert result["consent_id"] == "CONSENT-001"


def test_grant_external_ai_consent_rejects_wrong_merchant_response():
    client, _ = make_client({
        "merchant_id": "MCH-011",
        "consent_purpose": DataClient.EXTERNAL_AI_PURPOSE,
    })
    with pytest.raises(DataAccessDeniedError):
        client.grant_external_ai_consent("MCH-018", expiry=future_expiry())


def test_withdraw_external_ai_consent_checks_exact_withdrawal_response():
    client, session = make_client({
        "merchant_id": "MCH-018", "consent_id": "CONSENT-001", "status": "WITHDRAWN"
    })
    result = client.withdraw_external_ai_consent("MCH-018", "CONSENT-001")
    assert result["status"] == "WITHDRAWN"
    assert session.calls[0][2]["json"]["reason"] == "Consent withdrawn by Owner"


@pytest.mark.parametrize("response", [
    {"merchant_id": "MCH-011", "consent_id": "CONSENT-001", "status": "WITHDRAWN"},
    {"merchant_id": "MCH-018", "consent_id": "OTHER", "status": "WITHDRAWN"},
    {"merchant_id": "MCH-018", "consent_id": "CONSENT-001", "status": "ACTIVE"},
])
def test_withdraw_external_ai_consent_rejects_mismatched_response(response):
    client, _ = make_client(response)
    with pytest.raises(DataAccessDeniedError):
        client.withdraw_external_ai_consent("MCH-018", "CONSENT-001")


def test_authorize_external_ai_returns_fully_bound_fresh_authorization():
    payload = authorization_payload()
    client, session = make_client(payload)
    result = client.authorize_external_ai("MCH-018", "ORD-00047")
    assert result == payload
    assert session.calls[0][2]["json"] == {
        "order_id": "ORD-00047",
        "provider": DataClient.EXTERNAL_AI_PROVIDER,
        "model": DataClient.EXTERNAL_AI_MODEL,
        "base_url": DataClient.EXTERNAL_AI_BASE_URL,
    }


@pytest.mark.parametrize("field,value", [
    ("merchant_id", "MCH-011"),
    ("order_id", "ORD-OTHER"),
    ("provider", "OtherProvider"),
    ("model", "other-model"),
    ("base_url", "https://attacker.test"),
    ("consent_id", ""),
    ("authorization_id", None),
    ("data_scope", ["VERIFIED_REVENUE"]),
])
def test_authorize_external_ai_rejects_missing_or_mismatched_bindings(field, value):
    payload = authorization_payload()
    payload[field] = value
    client, _ = make_client(payload)
    with pytest.raises(DataAccessDeniedError):
        client.authorize_external_ai("MCH-018", "ORD-00047")


def test_authorize_external_ai_rejects_expired_or_naive_expiry():
    for expiry in [
        (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        "2030-01-01T00:00:00",
    ]:
        payload = authorization_payload()
        payload["expiry"] = expiry
        client, _ = make_client(payload)
        with pytest.raises(DataAccessDeniedError):
            client.authorize_external_ai("MCH-018", "ORD-00047")
