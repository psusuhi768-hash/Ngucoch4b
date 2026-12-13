# Analyze phase 7.1 — internal reporting draft

BA RULE-22 / US-01, fixed reference date 2026-12-02. `core.analyze.analyze_merchant(merchant_id, data=None, results=None)` returns `summary`, `channels`, `cash_alerts`, `cash_csv_anchors`, `queue_order_ids`, `manual_review_order_ids`. This is an internal Python interface, not the frozen HTTP API. The caller must authorize the merchant before invoking it. Optional evaluation results must be trusted server-side data.

- Channel grouping uses `sales_orders.channel_code` only. Full snapshot only; period filtering and provider/rail breakdown are not implemented yet.
- Match rate = NONE / evaluated eligible orders, excluding in-transit, insufficient data, and cash shortage/anchor. `match_rate_denominator` exposes coverage. `exception_count` counts confirmed eligible exceptions; manual review is separate. `unresolved_count` reflects source snapshot exceptions, not application proposal state.
- Expected/actual and exposure totals are known subtotals, not complete merchant totals where inputs are unknown. Display coverage counts and use null/N/A rather than imputing missing values. `open_exposure_vnd` is a signed alias of `net_exposure_vnd`; display positive and negative separately. Actual uses known evaluated receipts, not all gross sales or all bank credits. Customer refund obligation is separate.
- Ageing buckets count positive known exposures by business days after grace, with UNKNOWN separately. Negative and unknown exposures are not put into positive ageing buckets.
- Cash shortage is independent of channel KPIs and queue; CSV anchors are projections only. Audit and CSV export endpoints remain future work.
- Confirmed capital and bank interest are non-sales credits; bank fees are separate signed debits. Unidentified positive credits are separate because some may be sales transfer candidates. Personal transfers require evidence and are not inferred from unknowns.
- `total_deductions_vnd`, `effective_fee_pct`, and `median_settlement_business_days` intentionally remain null until evidence-based metrics are implemented. No channel ranking here. No use of contractual fees as actual fees.
- API contract, authenticated tenant isolation, PII masking of all responses/logs, and end-to-end UAT are not implemented by this module.
