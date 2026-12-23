# Captured API fixtures

These files are response bodies extracted from `NICHE_Dev1_API_captures_9_1.zip` (Phase 9.1 capture package).
They are synthetic BTC dataset snapshots dated 2026-12-02, not current production/live data.

- `merchants.json`: MCH-011 and MCH-018 grants as represented in captures.
- `merchant_summaries.json`: summary snapshots for both merchants.
- `channels.json`, `orders.json`, `exceptions.json`, `watchlist.json`, `manual_review.json`,
  `cash_alerts.json`, `proposals.json`: scoped list responses.
- `order_details.json` and `order_evidence.json`: four captured demo orders:
  MCH-018/ORD-00047, MCH-011/ORD-00373, MCH-011/ORD-01255, MCH-018/ORD-02186.

Fixture wrappers preserve merchant scope around collection resources. The client unwraps the inner `items`.
Never use captured proposal IDs/session expiry in Live API. Mock mode is visibly labeled and is not authentication.
No values are generated to fill missing fields; null remains null.
