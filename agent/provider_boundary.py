"""Fail-closed provider boundary shared by merchant-processing callers."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable


@dataclass(frozen=True)
class ProviderAuthorization:
    merchant_id: str
    order_id: str
    consent_id: str
    authorization_id: str
    consent_purpose: str
    consent_text_version: str
    provider: str
    model: str
    base_url: str
    data_scope: tuple[str, ...]
    expiry: str
    _issuer: object


_ISSUER = object()
_PURPOSE = "AI_ASSISTED_INVESTIGATION"
_TERMS = "external-ai-v1-2026-12-20"
_PROVIDER = "TokenHarbor"
_MODEL = "claude-fable-5.2"
_BASE_URL = "https://tokenharbor.ai/v1/chat/completions"
_SCOPE = ("EXTERNAL_AI_PROCESSING",)


def _nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _expiry_is_future(value: object) -> bool:
    if not _nonempty(value):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None and parsed > datetime.now(timezone.utc)


def invoke_authorized_provider(*, merchant_id: str, order_id: str,
                               current_merchant: str, local_gate: bool,
                               authorize: Callable[[str, str], object],
                               provider: Callable[..., str], prompt: str) -> str:
    if local_gate is not True:
        raise PermissionError("Local External AI gate is closed.")
    if (not _nonempty(merchant_id) or not _nonempty(order_id)
            or current_merchant != merchant_id):
        raise PermissionError("Merchant/order context is invalid or stale.")

    decision = authorize(merchant_id, order_id)
    expected = {
        "merchant_id": merchant_id,
        "order_id": order_id,
        "consent_purpose": _PURPOSE,
        "consent_text_version": _TERMS,
        "provider": _PROVIDER,
        "model": _MODEL,
        "base_url": _BASE_URL,
    }
    if not isinstance(decision, dict) or decision.get("authorized") is not True:
        raise PermissionError("Backend External AI authorization was not granted.")
    if any(decision.get(key) != value for key, value in expected.items()):
        raise PermissionError("Backend authorization bindings are missing or mismatched.")
    scope = decision.get("data_scope")
    if not isinstance(scope, list) or tuple(scope) != _SCOPE:
        raise PermissionError("Backend authorization data scope is missing or mismatched.")
    consent_id = decision.get("consent_id")
    authorization_id = decision.get("authorization_id")
    expiry = decision.get("expiry")
    if not _nonempty(consent_id) or not _nonempty(authorization_id) or not _expiry_is_future(expiry):
        raise PermissionError("Backend authorization identifiers or expiry are invalid.")

    permit = ProviderAuthorization(
        merchant_id=merchant_id,
        order_id=order_id,
        consent_id=consent_id,
        authorization_id=authorization_id,
        consent_purpose=_PURPOSE,
        consent_text_version=_TERMS,
        provider=_PROVIDER,
        model=_MODEL,
        base_url=_BASE_URL,
        data_scope=_SCOPE,
        expiry=expiry,
        _issuer=_ISSUER,
    )
    return provider(prompt, _authorization=permit)


def is_valid_provider_authorization(value: object) -> bool:
    if not isinstance(value, ProviderAuthorization) or value._issuer is not _ISSUER:
        return False
    return (
        _nonempty(value.merchant_id)
        and _nonempty(value.order_id)
        and _nonempty(value.consent_id)
        and _nonempty(value.authorization_id)
        and value.consent_purpose == _PURPOSE
        and value.consent_text_version == _TERMS
        and value.provider == _PROVIDER
        and value.model == _MODEL
        and value.base_url == _BASE_URL
        and value.data_scope == _SCOPE
        and _expiry_is_future(value.expiry)
    )
