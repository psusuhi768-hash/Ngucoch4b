"""Scoped Alpha exports. No raw buyer fields, no external financial actions."""
import csv
import io
import json
from fastapi.responses import Response
from typing import Literal
from api.governance import Version, StrictBody

class EvidenceExport(Version):
    format: Literal['json','csv']='json'

class OrdersExport(StrictBody):
    pass

# Source: BTC reference/root_causes.csv; unknown classification remains blank.
STAGES={
    'NONE':'none','IN_TRANSIT':'in_transit','FEE_NOT_ACCRUED':'accounting',
    'FEE_OVERCHARGE':'at_risk','STALE_FEE_SCHEDULE':'accounting','SETTLEMENT_LATE':'at_risk',
    'REFUND_NOT_SYNCED':'accounting','COD_NOT_REMITTED':'at_risk','TRANSFER_UNMATCHED':'unapplied',
    'DUPLICATE_CAPTURE':'excess','PARTIAL_PAYMENT':'at_risk','PLATFORM_SUBSIDY_MISSING':'accounting',
    'COMMISSION_NOT_ACCRUED':'accounting','PROVIDER_HOLD':'at_risk','SHIPPING_OMITTED':'at_risk',
    'CHARGEBACK':'realized','CANCEL_NOT_REFUNDED':'excess','ORDER_MAPPING_ERROR':'allocation',
    'FALSE_PAYMENT_SUCCESS':'at_risk','CASH_DRAWER_SHORT':'realized','WITHHOLDING_NOT_ACCRUED':'accounting',
    'PAYOUT_NETTING':'at_risk',
}
ORDER_FIELDS='merchant_id order_id as_of_date channel root_cause_code status is_exception loss_stage owner expected_net_vnd expected_payout_date grace_deadline actual_received_vnd open_exposure_vnd action_type action_amount_vnd confidence_level insufficient_data overdue_days approval_levels kpi_excluded allocated_amount_vnd allocation_scope parent_finding_id'.split()
PACK_FIELDS='merchant_id order_id proposal_id proposal_version status root_cause_code action_type amount_vnd open_exposure_vnd expected_net_vnd expected_payout_date grace_deadline impacts_books approval_levels as_of_date'.split()


def _cell(v):
    if v is None: return ''
    if isinstance(v,bool): return int(v)
    if isinstance(v,(dict,list)): v=json.dumps(v,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r','\n')): return "'"+v
    return v


def csv_response(rows,fields,filename):
    f=io.StringIO(newline=''); writer=csv.DictWriter(f,fieldnames=fields)
    writer.writeheader()
    for row in rows: writer.writerow({k:_cell(row.get(k)) for k in fields})
    return Response(content=f.getvalue().encode('utf-8-sig'),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':f'attachment; filename="{filename}"','Cache-Control':'no-store'})


def order_rows(mid,rows,report):
    """Exactly one row per source order; cash override only a valid anchor."""
    by_id={r['order_id']:r for r in rows}
    if len(by_id)!=len(rows) or any(r['merchant_id']!=mid for r in rows): raise ValueError('Invalid order scope')
    anchors=report['cash_csv_anchors']; by_anchor={a['order_id']:a for a in anchors}
    if len(by_anchor)!=len(anchors) or any(a['merchant_id']!=mid or a['order_id'] not in by_id or a['root_cause_code']!='CASH_DRAWER_SHORT' or not a['kpi_excluded'] or a['allocated_amount_vnd']<=0 for a in anchors): raise ValueError('Invalid cash projection')
    if len({a['parent_finding_id'] for a in anchors})!=len(anchors): raise ValueError('Duplicate cash finding')
    alerts={a['finding_id']:a for a in report['cash_alerts']}
    for a in anchors:
        parent=alerts.get(a['parent_finding_id'])
        if not parent or parent['merchant_id']!=mid or parent['allocated_order_id']!=a['order_id'] or parent['shortage_vnd']!=a['allocated_amount_vnd'] or a['open_exposure_vnd']!=a['allocated_amount_vnd']:
            raise ValueError('Cash allocation does not match parent alert')
    out=[]
    for oid,r in sorted(by_id.items()):
        row={k:r.get(k) for k in ORDER_FIELDS}; row.update(loss_stage=STAGES.get(r['root_cause_code']),owner=r.get('default_owner'))
        if oid in by_anchor:
            row.update(by_anchor[oid]); row.update(status='OPERATIONAL_ALERT',action_type=None,action_amount_vnd=None,overdue_days=None,approval_levels=0)
        out.append(row)
    return out


def pack_data(p,order,refs,levels):
    # Re-check authoritative facts against the approved proposal, not AI prose.
    if (p['status']!='APPROVED' or p['action_type']=='MARK_NO_ACTION' or p['insufficient_data'] or
        p['confidence_level']=='LOW' or order.get('insufficient_data') or order.get('confidence_level')=='LOW' or
        not order.get('approval_allowed') or order.get('kpi_excluded') or order.get('root_cause_code') in ('CASH_DRAWER_SHORT','NONE','IN_TRANSIT') or
        order.get('merchant_id')!=p['merchant_id'] or order.get('order_id')!=p['order_id'] or
        order.get('action_type')!=p['action_type'] or order.get('action_amount_vnd')!=p['amount_vnd'] or
        order.get('impacts_books')!=bool(p['impacts_books'])): return None
    evidence=[e for e in order.get('evidence',[]) if e.get('source_found') is True]
    if not evidence or any(e.get('merchant_id')!=p['merchant_id'] or e.get('order_id')!=p['order_id'] for e in evidence): return None
    if sorted({e['evidence_ref'] for e in evidence})!=sorted(set(refs)) or len(evidence)!=len(refs): return None
    # order_view has already restricted evidence to explicit source IDs, dates, amounts, numeric facts.
    keys='merchant_id order_id source_table record_id evidence_ref source_found source_record_count facts source_values source_lines'.split()
    result={k:order.get(k) for k in PACK_FIELDS}; result.update(proposal_id=p['proposal_id'],proposal_version=p['proposal_version'],status=p['status'],amount_vnd=p['amount_vnd'],approval_levels=levels,impacts_books=bool(p['impacts_books']))
    result['evidence']=[{k:e.get(k) for k in keys} for e in evidence]
    return result
