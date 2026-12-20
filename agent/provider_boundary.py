"""Fail-closed provider boundary shared by merchant-processing callers."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable

@dataclass(frozen=True)
class ProviderAuthorization:
    merchant_id: str
    order_id: str
    _issuer: object

_ISSUER = object()

def invoke_authorized_provider(*, merchant_id: str, order_id: str,
                               current_merchant: str, local_gate: bool,
                               authorize: Callable[[str,str], object],
                               provider: Callable[..., str], prompt: str) -> str:
    if not local_gate:
        raise PermissionError("Local External AI gate is closed.")
    if not merchant_id or not order_id or current_merchant != merchant_id:
        raise PermissionError("Merchant/order context is invalid or stale.")
    decision = authorize(merchant_id, order_id)
    if decision is not True and not (isinstance(decision, dict) and decision.get("authorized") is True):
        raise PermissionError("Backend External AI authorization was not granted.")
    permit = ProviderAuthorization(merchant_id, order_id, _ISSUER)
    return provider(prompt, _authorization=permit)

def is_valid_provider_authorization(value: object) -> bool:
    return isinstance(value, ProviderAuthorization) and value._issuer is _ISSUER
