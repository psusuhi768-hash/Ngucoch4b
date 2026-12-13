"""Phase 7.1: fixed snapshot reporting (BA RULE-22 / US-01).
Internal helpers only, not authentication or final API schemas.
"""
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from core.forecast import AS_OF_DATE
from core.reporting_rules import business_ageing, cash_views, queue_rows
from core.evaluate import evaluate_merchant, load_evaluation_inputs
from core.reconcile import classify_bank_entries
from core.financial_metrics import financial_metrics


def _sum_known(values):
    known = [int(v) for v in values if v is not None]
    return (sum(known) if known else None, len(known))


def _review(r):
    return (r.get('insufficient_data', True) or r.get('confidence_level') == 'LOW'
            or r.get('root_cause_code') is None or r.get('is_exception') is None)


def _excluded(r, anchors):
    return (r['order_id'] in anchors or r.get('kpi_excluded', False)
            or r.get('root_cause_code') == 'CASH_DRAWER_SHORT')


def summarize_orders(rows, anchor_ids=()):
    """Known subtotals plus coverage, not imputed totals. One merchant only."""
    rows = list(rows)
    anchor_ids = set(anchor_ids)
    keys = [(r['merchant_id'], r['order_id']) for r in rows]
    if len(set(keys)) != len(keys) or len({k[0] for k in keys}) > 1:
        raise ValueError('Expected unique orders in one merchant scope')
    if any(r.get('as_of_date') != AS_OF_DATE.isoformat() for r in rows):
        raise ValueError('Mixed or unsupported snapshot')
    included = [r for r in rows if not _excluded(r, anchor_ids)]
    eligible = [r for r in included if not _review(r) and r['root_cause_code'] != 'IN_TRANSIT']
    matched = sum(r['root_cause_code'] == 'NONE' for r in eligible)
    exceptions = [r for r in eligible if r['is_exception'] == 1]
    review = [r for r in included if _review(r)]
    transit = [r for r in included if not _review(r) and r['root_cause_code'] == 'IN_TRANSIT']
    expected, expected_n = _sum_known(r.get('expected_net_vnd') for r in rows)
    actual, actual_n = _sum_known(r.get('actual_received_vnd') if not _review(r) else None for r in rows)
    transit_amount, transit_n = _sum_known(r.get('expected_net_vnd') for r in transit)
    amounts = [r.get('open_exposure_vnd') if not _review(r) else None for r in included]
    known = [int(v) for v in amounts if v is not None]
    positive = sum(v for v in known if v > 0) if known else None
    negative = sum(v for v in known if v < 0) if known else None
    buckets = {k: {'order_count': 0, 'exposure_vnd': 0} for k in ('NOT_OVERDUE', '1-7', '8-30', '31+', 'UNKNOWN')}
    for r in included:
        if _review(r) or (r.get('open_exposure_vnd') or 0) <= 0:
            continue
        age = r.get('overdue_days')
        if age is None and r.get('grace_deadline'):
            age = business_ageing(r['grace_deadline'], AS_OF_DATE)
        bucket = ('UNKNOWN' if age is None else 'NOT_OVERDUE' if age <= 0 else
                  '1-7' if age <= 7 else '8-30' if age <= 30 else '31+')
        buckets[bucket]['order_count'] += 1
        buckets[bucket]['exposure_vnd'] += int(r['open_exposure_vnd'])
    customer_due, due_n = _sum_known(r.get('customer_money_due_vnd') if not _review(r) else None for r in included)
    return dict(total_orders=len(rows), matched_orders=matched,
                match_rate_denominator=len(eligible),
                match_rate_pct=float((Decimal(100*matched)/Decimal(len(eligible))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if eligible else None,
                exception_count=len(exceptions), unresolved_count=len(exceptions),
                unresolved_count_basis='SOURCE_SNAPSHOT_NOT_PROPOSAL_STATUS',
                manual_review_count=len(review), in_transit_count=len(transit),
                cash_excluded_order_count=len(rows)-len(included),
                root_cause_counts=dict(sorted(Counter(r['root_cause_code'] for r in eligible).items())),
                expected_revenue_vnd=expected, expected_known_order_count=expected_n,
                actual_received_vnd=actual, actual_known_order_count=actual_n,
                amount_basis='KNOWN_SUBTOTALS_NOT_IMPUTED_TOTALS',
                in_transit_vnd=transit_amount if transit else 0,
                in_transit_known_order_count=transit_n,
                positive_exposure_vnd=positive, negative_exposure_vnd=negative,
                net_exposure_vnd=sum(known) if known else None,
                open_exposure_vnd=sum(known) if known else None,
                exposure_known_order_count=len(known), exposure_unknown_order_count=len(included)-len(known),
                customer_money_due_vnd=customer_due, customer_money_known_order_count=due_n,
                ageing_buckets=buckets, total_deductions_vnd=None, effective_fee_pct=None,
                median_settlement_business_days=None)


def analyze_merchant(merchant_id, data=None, results=None):
    """Full fixed snapshot. Caller must supply trusted, server-side data."""
    if data is None:
        data = load_evaluation_inputs()
    orders = data['orders'].loc[data['orders']['merchant_id'].eq(merchant_id)]
    if orders.empty:
        raise ValueError('Merchant has no orders in snapshot')
    if orders['order_id'].duplicated().any():
        raise ValueError('Duplicate source order')
    if results is None:
        results = evaluate_merchant(merchant_id, data)
    rows = list(results)
    if (len(rows) != len(orders) or any(r['merchant_id'] != merchant_id for r in rows)
            or {r['order_id'] for r in rows} != set(orders['order_id'])):
        raise ValueError('Incomplete or wrong-merchant evaluation results')
    channels = dict(zip(orders['order_id'], orders['channel_code']))
    if any(r['channel'] != channels[r['order_id']] for r in rows):
        raise ValueError('Inconsistent source channel')
    cash = cash_views(data['cash'], merchant_id)
    anchors = {r['order_id'] for r in cash['csv_anchors']}
    summary = summarize_orders(rows, anchors)
    financial_summary, financial_channels = financial_metrics(merchant_id, data)
    summary.update(financial_summary)
    channel_rows = []
    for channel in sorted(set(channels.values())):
        metrics = summarize_orders([r for r in rows if r['channel'] == channel], anchors)
        metrics.update(financial_channels[channel])
        channel_rows.append(dict(merchant_id=merchant_id, channel=channel, as_of_date=AS_OF_DATE.isoformat(), **metrics))
    # Unknown positive credits may be sales candidates: not proven non-sales.
    bank = data['bank'].loc[data['bank']['merchant_id'].eq(merchant_id)].copy()
    settlements = data['settlements'].loc[data['settlements']['merchant_id'].eq(merchant_id)]
    bank = bank.loc[bank['booking_date'].astype(str).str[:10] <= AS_OF_DATE.isoformat()]
    classified = classify_bank_entries(bank, settlements)
    def bank_total(category, positive_only=False):
        values = classified.loc[classified['bank_category'].eq(category), 'amount_vnd']
        if values.isna().any():
            return None
        if positive_only:
            values = values[values > 0]
        return int(values.sum())
    capital = bank_total('OWNER_CAPITAL', True)
    interest = bank_total('BANK_INTEREST', True)
    non_sales = None if capital is None or interest is None else capital + interest
    summary.update(merchant_id=merchant_id, as_of_date=AS_OF_DATE.isoformat(),
                   non_sales_credits_vnd=non_sales, owner_topup_vnd=capital,
                   bank_interest_vnd=interest, bank_fee_signed_vnd=bank_total('BANK_FEE'),
                   unidentified_credit_vnd=bank_total('UNCLASSIFIED', True),
                   cash_shortage_vnd=sum(a['shortage_vnd'] for a in cash['alerts']),
                   cash_alert_count=len(cash['alerts']))
    return dict(summary=summary, channels=channel_rows, cash_alerts=cash['alerts'],
                cash_csv_anchors=cash['csv_anchors'],
                queue_order_ids=[r['order_id'] for r in queue_rows([r for r in rows if not _excluded(r, anchors)], merchant_id)],
                manual_review_order_ids=sorted(r['order_id'] for r in rows if not _excluded(r, anchors) and _review(r)))
