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
        "evidence": [{"evidence_id": "EV-1", "source": "settlement"}],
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
    return DataClient(mode="api", base_url="http://test", session=session, **kwargs), session


def test_api_sends_bearer_token_and_timeout():
    response = Mock(status_code=200)
    response.json.return_value = {"data": [{"merchant_id": "MCH-018"}]}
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
    client = DataClient(mode="api", session=session)
    with pytest.raises(DataAPIError, match="timed out"):
        client.list_merchants()
