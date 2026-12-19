"""Authorization helpers derived only from the authenticated /api/v1/me context."""
from __future__ import annotations


def merchant_grant(context: dict | None, merchant_id: str | None) -> dict:
    if not isinstance(context, dict) or not isinstance(merchant_id, str) or not merchant_id:
        return {}
    grants = context.get("merchants")
    if not isinstance(grants, list):
        return {}
    return next((row for row in grants if isinstance(row, dict) and row.get("merchant_id") == merchant_id), {})


def merchant_role(context: dict | None, merchant_id: str | None) -> str | None:
    grant = merchant_grant(context, merchant_id)
    role = grant.get("role")
    if not isinstance(role, str) or not role.strip():
        return None
    return role.strip().upper()


def list_consents_for_authenticated_role(client, *, mode: str, context: dict | None, merchant_id: str):
    """Only an authenticated OWNER grant may read the merchant Consent collection.

    Non-owner roles receive an empty UI collection without calling the protected API.
    API authorization failures for OWNER are deliberately allowed to propagate.
    """
    if mode != "api" or merchant_role(context, merchant_id) != "OWNER":
        return []
    return client.list_consents(merchant_id)


def is_authenticated_owner(context: dict | None, merchant_id: str | None) -> bool:
    return merchant_role(context, merchant_id) == "OWNER"
