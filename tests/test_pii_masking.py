import pytest

from agent.pii_masking import (
    mask_pii,
    is_pii_masked,
    MASKED_NAME,
    MASKED_PHONE,
    MASKED_EMAIL,
    MASKED_ADDRESS,
)


def sample_customer_data():
    return {
        "order_id": "ORD-00047",
        "merchant_id": "MCH-018",
        "customer_name": "Nguyen Van A",
        "customer_phone": "0912345678",
        "customer_email": "customer@example.com",
        "shipping_address": "123 Nguyen Trai, Hanoi",
        "customer_paid_vnd": 500000,
        "expected_net_vnd": 480000,
    }


def test_mask_customer_personal_information():
    data = sample_customer_data()

    masked = mask_pii(data)

    assert masked["customer_name"] == MASKED_NAME
    assert masked["customer_phone"] == MASKED_PHONE
    assert masked["customer_email"] == MASKED_EMAIL
    assert masked["shipping_address"] == MASKED_ADDRESS


def test_preserve_business_and_financial_information():
    data = sample_customer_data()

    masked = mask_pii(data)

    assert masked["order_id"] == "ORD-00047"
    assert masked["merchant_id"] == "MCH-018"
    assert masked["customer_paid_vnd"] == 500000
    assert masked["expected_net_vnd"] == 480000


def test_mask_nested_customer_information():
    data = {
        "order_id": "ORD-00047",
        "customer": {
            "full_name": "Nguyen Van B",
            "phone_number": "0987654321",
            "email": "buyer@example.com",
        },
    }

    masked = mask_pii(data)

    assert masked["customer"]["full_name"] == MASKED_NAME
    assert masked["customer"]["phone_number"] == MASKED_PHONE
    assert masked["customer"]["email"] == MASKED_EMAIL


def test_mask_information_inside_list():
    data = {
        "evidence": [
            {
                "customer_name": "Tran Thi C",
                "customer_phone": "0901234567",
            }
        ]
    }

    masked = mask_pii(data)

    assert masked["evidence"][0]["customer_name"] == MASKED_NAME
    assert masked["evidence"][0]["customer_phone"] == MASKED_PHONE


def test_mask_email_and_phone_in_free_text():
    text = "Contact customer at customer@example.com or 0912345678."

    masked = mask_pii({"note": text})

    assert "customer@example.com" not in masked["note"]
    assert "0912345678" not in masked["note"]


def test_original_data_is_not_modified():
    data = sample_customer_data()
    original = sample_customer_data()

    mask_pii(data)

    assert data == original


def test_is_pii_masked_returns_true():
    data = sample_customer_data()

    masked = mask_pii(data)

    assert is_pii_masked(masked) is True


def test_is_pii_masked_returns_false_for_unmasked_data():
    data = sample_customer_data()

    assert is_pii_masked(data) is False


def test_empty_data():
    assert mask_pii({}) == {}
    assert mask_pii([]) == []
