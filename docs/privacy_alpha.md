# Phase 9.4 — Evidence scope and buyer display

Apply after Phase 9.3 (295-test baseline). No database migration required.

- Every evidence item in OrderDetail and GET /orders/{order_id}/evidence now has merchant_id and order_id, derived from the authorized order context. These fields identify the bundle scope; source_found still determines whether evidence exists. No change to evidence_ref.
- buyer_display is nullable; if present it has name, phone and city (each nullable). Name displays initials with stars, phone displays at most first/last three digits, city is limited to the four cities in this sandbox. Raw name/phone/city values are not sent to the rule engine. Buyer display is UI-only: Dev 2 must omit it from LLM input.
- Raw source notes, addresses and buyer fields remain excluded from evidence. Existing reason allowlists remain unchanged. Full log/export tokenization and free-text sanitization are not implemented by this patch. No claim of production PII compliance.
- No API routes removed, no new write routes, no financial calculation changes. The existing v2.0 contract is an integration baseline, not a finalized release.

Run python -m pytest tests/test_privacy_alpha.py tests/test_read_api.py -v --tb=short (25 expected), then python -m pytest tests/ -q (300 expected). The previous read test was updated to accept the documented nullable masked display object; new tests verify its contents and evidence scope.
