"""Build a merchant-scoped evidence projection. Not a complete PII service."""
from numbers import Integral, Real
import math
import re
from pandas.api.types import is_scalar
import pandas as pd

SOURCES = {
    'sales_orders': ('orders','order_id',('order_time','customer_payable_vnd')),
    'payments': ('payments','payment_id',('initiated_at','completed_at','amount_vnd','fee_vnd','net_vnd')),
    'refunds': ('refunds','refund_id',('requested_at','completed_at','amount_vnd')),
    'settlement_lines': ('lines','line_id',('amount_vnd',)),
    'settlements': ('settlements','settlement_id',('settlement_date','paid_out_at','net_vnd')),
    'bank_statement': ('bank','statement_line_id',('booking_date','value_date','amount_vnd')),
    'merchant_provider_contracts': ('contracts','contract_id',('effective_from','effective_to','percent_bps','fixed_fee_vnd','sla_business_days','cutoff_hour')),
    'cod_shipments': ('cod','shipment_id',('delivered_at','remitted_at','cod_amount_vnd','carrier_fee_vnd')),
    'ar_subledger': ('books','order_id',('updated_at','open_ar_vnd','bank_booked_vnd','cash_booked_vnd','fee_booked_vnd')),
    'gl_journal': ('journal','journal_id',('posted_at','line_no','account_code','debit_vnd','credit_vnd')),
}
FACTS = {'customer_payable_vnd','chargeback_amount_vnd','shortage_vnd','allocation_only','cash_booked_vnd','partial_capture_vnd','open_ar_vnd','bank_booked_vnd','candidate_amount_vnd','pending_net_vnd','revenue_511_vnd','fee_booked_vnd','liability_3387_vnd','delivered_at','promise_deliver_by'}


def _value(field, value):
    if not is_scalar(value) or value is None or pd.isna(value) or value == '':
        return None
    if field == 'account_code':
        # Codes present in the BTC demo chart; unknown values are not guessed.
        return value if isinstance(value,str) and value in {'111','112','131','511','641','642','6422','811','3331','3387'} else None
    if field == 'allocation_only':
        return value if isinstance(value,bool) else None
    if field.endswith('_vnd') or field in {'percent_bps','sla_business_days','cutoff_hour','line_no'}:
        if isinstance(value, Integral) and not isinstance(value, bool):
            return int(value)
        if isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value) and value == int(value):
            return int(value)
        if isinstance(value, str) and re.fullmatch(r'-?[0-9]{1,19}',value):
            return int(value)
        return None
    if isinstance(value,(bool,Real)):
        return None
    t = pd.to_datetime(value, errors='coerce')
    return None if pd.isna(t) else t.isoformat()


def build_evidence(evidence, data, merchant_id, order_id):
    """Deduplicate citations and attach only explicit dates/amounts, never free text."""
    unique = {}
    for e in evidence:
        key = (e['source_table'], str(e['record_id']))
        item = unique.setdefault(key, {'source_table':key[0], 'record_id':key[1], 'facts':{}})
        item['facts'].update({k:_value(k,v) for k,v in e.get('facts',{}).items() if k in FACTS})
    for (table,rid), item in unique.items():
        if table == 'cash_drawer_daily':
            prefix = merchant_id + '/'
            rows = data['drawers']
            rows = rows[(rows.merchant_id == merchant_id) & (rows.business_date == rid.removeprefix(prefix))] if rid.startswith(prefix) else rows.iloc[:0]
            fields = ('business_date','expected_cash_vnd','counted_cash_vnd','variance_vnd')
        elif table in SOURCES:
            name,col,fields = SOURCES[table]
            rows = data[name]
            rows = rows[(rows.merchant_id == merchant_id) & (rows[col].astype(str) == rid)]
            if table == 'gl_journal':
                rows = rows[rows.order_id == order_id]
        else:
            item.update(source_found=False, source_record_count=0)
            continue
        valid = len(rows)>0 and (table == 'gl_journal' or len(rows)==1)
        item.update(source_found=bool(valid), source_record_count=len(rows))
        if valid:
            values = [{f:_value(f,row[f]) for f in fields if f in row.index} for _,row in rows.iterrows()]
            if table == 'gl_journal':
                item['source_lines'] = values
            else:
                item['source_values'] = values[0]
    return list(unique.values())
