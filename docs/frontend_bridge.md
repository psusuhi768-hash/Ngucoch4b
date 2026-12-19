# Frontend Bridge — Checkpoint 2

## Event schema
Every event contains `event_type`, `event_id`, `bridge_version: "1.0"`, and `context_version` (integer issued by Python). Tenant/order identifiers are untrusted selectors, not credentials.

Supported:
- `select_order`: merchant_id + order_id
- `merchant_changed`: merchant_id; Python verifies it is in the authenticated grant list
- `refresh_view`: no identity claim required; Python uses active context
- `investigate_order`: merchant_id + order_id; currently returns pending until the AI/UI workflow is verified

Browser `session_changed` is rejected. A role switcher in the prototype cannot grant or change a real role.

## Acknowledgements
`RECEIVED` means event ID was observed/deduplicated only.
`SUCCESS` means the corresponding Python read operation completed.
`ERROR` means malformed, stale, unauthorized, unavailable or failed operation.
Ack is tagged with context_version; frontend ignores acknowledgements from an older context.

## Context isolation
Live context is established in Python using `GET /api/v1/me` and `GET /api/v1/merchants` with a Bearer token. The browser never supplies the authenticated role or grant list. Each order read uses the active merchant from Python session state; event merchant_id must match it. Backend authorization remains authoritative.

On mode, user/session or merchant changes, Python increments context_version and clears selected order, evidence, AI result, proposal selection, dashboard, filters and consent state. Duplicate IDs are cached per context. Stale event versions are rejected.

## Governance simulation
All prototype `[data-action]` and consent/audit controls are disabled pending confirmed backend integrations. No client-side approval, consent or audit write is treated as persisted.

## Runtime limitation
No browser runtime/E2E result is claimed by this checkpoint. Run `streamlit run app.py` with dependencies installed to verify component protocol and click behavior.
