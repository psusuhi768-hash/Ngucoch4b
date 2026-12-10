"""
PII Masking module for Hack4Biz AI Merchant Revenue Assurance Agent.

Purpose:
    Remove or mask personally identifiable information (PII)
    before sending merchant/order data to an LLM.

Important:
    - Preserve business identifiers and financial information.
    - Mask customer names, phone numbers, emails and addresses.
    - Never modify the original input data.
"""

import re
from copy import deepcopy
from typing import Any


# Fields containing personal information
NAME_FIELDS = {
    "customer_name",
    "buyer_name",
    "full_name",
    "recipient_name",
    "contact_name",
    "receiver_name",
}

PHONE_FIELDS = {
    "phone",
    "phone_number",
    "customer_phone",
    "buyer_phone",
    "mobile",
    "mobile_number",
    "contact_phone",
}

EMAIL_FIELDS = {
    "email",
    "email_address",
    "customer_email",
    "buyer_email",
    "contact_email",
}

ADDRESS_FIELDS = {
    "address",
    "customer_address",
    "buyer_address",
    "shipping_address",
    "billing_address",
    "delivery_address",
}


# Replacement values
MASKED_NAME = "[REDACTED_NAME]"
MASKED_PHONE = "[REDACTED_PHONE]"
MASKED_EMAIL = "[REDACTED_EMAIL]"
MASKED_ADDRESS = "[REDACTED_ADDRESS]"


def normalize_key(key: Any) -> str:
    """Normalize dictionary keys for consistent field detection."""
    return str(key).strip().lower().replace("-", "_").replace(" ", "_")


def mask_text(text: str) -> str:
    """
    Mask phone numbers and email addresses appearing in free text.

    This function does not modify order IDs, merchant IDs,
    transaction IDs or financial values.
    """

    # Mask email addresses
    text = re.sub(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        MASKED_EMAIL,
        text,
    )

    # Mask Vietnamese phone numbers
    phone_pattern = (
        r"(?<!\w)"
        r"(?:\+84|0084|0)"
        r"[\s.-]?"
        r"(?:\d[\s.-]?){8,10}"
        r"(?!\w)"
    )

    text = re.sub(phone_pattern, MASKED_PHONE, text)

    return text


def mask_value(key: str, value: Any) -> Any:
    """Mask a value based on its field name."""

    normalized_key = normalize_key(key)

    if normalized_key in NAME_FIELDS:
        return MASKED_NAME

    if normalized_key in PHONE_FIELDS:
        return MASKED_PHONE

    if normalized_key in EMAIL_FIELDS:
        return MASKED_EMAIL

    if normalized_key in ADDRESS_FIELDS:
        return MASKED_ADDRESS

    if isinstance(value, dict):
        return mask_pii(value)

    if isinstance(value, list):
        return [
            mask_pii(item) if isinstance(item, (dict, list))
            else item
            for item in value
        ]

    # Mask phone numbers and emails in free-text fields
    if isinstance(value, str):
        return mask_text(value)

    return value


def mask_pii(data: Any) -> Any:
    """
    Recursively mask PII in dictionaries and lists.

    Args:
        data: Original order, merchant or evidence data.

    Returns:
        A new object with PII masked.
    """

    if isinstance(data, dict):
        masked_data = {}

        for key, value in data.items():
            masked_data[key] = mask_value(str(key), value)

        return masked_data

    if isinstance(data, list):
        return [
            mask_pii(item) if isinstance(item, (dict, list))
            else item
            for item in data
        ]

    if isinstance(data, str):
        return mask_text(data)

    return deepcopy(data)


def is_pii_masked(data: Any) -> bool:
    """
    Check whether known structured PII fields have been masked.

    Returns True if no unmasked values remain in those fields.
    """

    if isinstance(data, dict):
        for key, value in data.items():
            normalized_key = normalize_key(key)

            if normalized_key in NAME_FIELDS and value != MASKED_NAME:
                return False

            if normalized_key in PHONE_FIELDS and value != MASKED_PHONE:
                return False

            if normalized_key in EMAIL_FIELDS and value != MASKED_EMAIL:
                return False

            if normalized_key in ADDRESS_FIELDS and value != MASKED_ADDRESS:
                return False

            if isinstance(value, (dict, list)):
                if not is_pii_masked(value):
                    return False

        return True

    if isinstance(data, list):
        return all(is_pii_masked(item) for item in data)

    return True
