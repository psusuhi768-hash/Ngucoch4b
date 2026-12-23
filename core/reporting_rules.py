"""BA 1.2 reporting boundaries. Internal helpers, not authorized API endpoints."""
from datetime import date, timedelta
from core.forecast import is_business_day
import pandas as pd


def business_ageing(grace, as_of):
    """Count business days strictly after grace through the snapshot date."""
    if isinstance(grace, str):
        grace = date.fromisoformat(grace)
    if isinstance(as_of, str):
        as_of = date.fromisoformat(as_of)
    return sum(is_business_day(grace + timedelta(days=i))
               for i in range(1, max(0, (as_of-grace).days)+1))


G1 = {'DUPLICATE_CAPTURE', 'CANCEL_NOT_REFUNDED'}
G2 = {'CHARGEBACK','COD_NOT_REMITTED','SETTLEMENT_LATE','PROVIDER_HOLD',
      'SHIPPING_OMITTED','PARTIAL_PAYMENT','FALSE_PAYMENT_SUCCESS','PAYOUT_NETTING'}
G3 = {'FEE_NOT_ACCRUED','FEE_OVERCHARGE','STALE_FEE_SCHEDULE','REFUND_NOT_SYNCED',
      'TRANSFER_UNMATCHED','PLATFORM_SUBSIDY_MISSING','COMMISSION_NOT_ACCRUED',
      'ORDER_MAPPING_ERROR','WITHHOLDING_NOT_ACCRUED'}


def queue_group(result):
    code = result.get('root_cause_code')
    if code == 'CASH_DRAWER_SHORT':
        return 'INTERNAL_CASH_ALERT'
    if result.get('insufficient_data') or result.get('confidence_level') == 'LOW':
        return 'MANUAL_REVIEW_LOW_CONFIDENCE'
    if code == 'NONE':
        return None
    if code == 'IN_TRANSIT':
        return 'G4'
    if code in G1:
        return 'G1'
    if code in G2 or result.get('status') == 'EXCESS':
        return 'G2'
    if code in G3:
        return 'G3'
    return 'MANUAL_REVIEW_LOW_CONFIDENCE'


def queue_rows(results, merchant_id):
    """Return actionable queue and watchlist only, sorted by BA 1.2."""
    rows = []
    for r in results:
        if r['merchant_id'] != merchant_id:
            continue
        group = queue_group(r)
        if group in {'G1','G2','G3','G4'}:
            rows.append(dict(r, queue_group=group))
    return sorted(rows, key=lambda r: (r['queue_group'], -(r.get('overdue_days') or 0),
                                     -abs(r.get('action_amount_vnd') or 0), r['order_id']))


def cash_views(cash_rows, merchant_id):
    """One alert per validated shortage day and separate CSV projection.

    Caller supplies reconciled rows; unallocated confirmed shortages go to review.
    Does not write audit events: persist those atomically in the future service.
    """
    alerts, anchors = [], []
    seen = set()
    for r in cash_rows.to_dict('records'):
        if r['merchant_id'] != merchant_id:
            continue
        amount = r.get('shortage_vnd')
        if pd.isna(amount) or amount <= 0:
            continue
        if r['cash_status'] not in {'CASH_DRAWER_SHORT','INSUFFICIENT_DATA'}:
            continue
        day = r['business_date']
        if day in seen:
            raise ValueError('Duplicate merchant/day cash finding')
        seen.add(day)
        finding_id = f'CASH/{merchant_id}/{day}'
        order = r.get('allocated_order_id')
        valid_anchor = r['cash_status']=='CASH_DRAWER_SHORT' and pd.notna(order) and bool(order)
        alert = dict(finding_id=finding_id, merchant_id=merchant_id, business_date=day,
                     root_cause_code='CASH_DRAWER_SHORT', shortage_vnd=int(amount),
                     variance_vnd=-int(amount), allocated_order_id=str(order) if valid_anchor else None,
                     label='Operational Alert — Internal Check Only', kpi_excluded=True,
                     claim_allowed=False, third_party_export_allowed=False,
                     manual_review_export=not valid_anchor)
        alerts.append(alert)
        if valid_anchor:
            anchors.append(dict(merchant_id=merchant_id, order_id=str(order),
                                root_cause_code='CASH_DRAWER_SHORT', is_exception=1,
                                loss_stage='realized', owner='store_ops', open_exposure_vnd=int(amount),
                                allocated_amount_vnd=int(amount), allocation_scope='DAY_LEVEL_ALLOCATED_TO_ANCHOR',
                                parent_finding_id=finding_id, kpi_excluded=True))
    return {'alerts':alerts, 'csv_anchors':anchors}
