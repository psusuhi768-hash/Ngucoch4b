"""Evidence-based financial metrics for the fixed sandbox snapshot (RULE-22).
Amounts are integer VND. Ratios use Decimal, converted to JSON numbers only
at the presentation boundary. No contractual fees substituted for actual fees.
"""
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
import pandas as pd
from core.forecast import AS_OF_DATE, is_business_day, add_business_days, select_contract
from core.reconcile import reconcile_all_bank_batches, check_settlement_batch

DEDUCTION_TYPES = {'payment_fee', 'commission', 'withholding', 'shipping_fee', 'penalty'}


def _ref(v):
    return '' if pd.isna(v) else str(v).strip()


def _day(v):
    if not _ref(v):
        return None
    try:
        t = pd.Timestamp(v)
        if pd.isna(t):
            return None
        return (t.tz_localize('Asia/Ho_Chi_Minh') if t.tzinfo is None else t.tz_convert('Asia/Ho_Chi_Minh')).date()
    except (ValueError, TypeError, OverflowError):
        return None


def _money(v):
    if pd.isna(v) or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v))
        return int(d) if d.is_finite() and d == d.to_integral_value() else None
    except (ValueError, ArithmeticError):
        return None


def _base_day(order, payment, contracts):
    if payment['method_code'] == 'CASH':
        return None
    try:
        contract, assumption = select_contract(order, payment, contracts)
        if assumption:
            return None
        value = order['order_time'] if payment['method_code'] == 'COD' else (
            payment['completed_at'] if _ref(payment['completed_at']) else payment['initiated_at'])
        t = pd.Timestamp(value)
        t = t.tz_localize('Asia/Ho_Chi_Minh') if t.tzinfo is None else t.tz_convert('Asia/Ho_Chi_Minh')
        d = t.date()
        return add_business_days(d, 1) if not is_business_day(d) or t.hour >= int(contract['cutoff_hour']) else d
    except (ValueError, TypeError, KeyError, OverflowError):
        return None


def _median(days):
    if not days:
        return None
    d = sorted(days); n = len(d)
    return d[n//2] if n % 2 else float(Decimal(d[n//2-1]+d[n//2])/2)


def _speed(base, paid):
    if base is None or paid is None or paid < base:
        return None
    return sum(is_business_day(base+timedelta(days=i)) for i in range(1,(paid-base).days+1))


def financial_metrics(merchant_id, data):
    """Full snapshot. Return merchant + channel metrics; caller authorizes scope.

    Fee/deduction numerator is the observed confirmed settlement-line subtotal.
    Denominator includes uniquely linked successful captures and COD collections,
    not OMS payable or net payout. Coverage fields accompany observed rate.
    Speed samples are unique capture-to-sale-batch pairs, not weighted by money.
    """
    scoped = {k: data[k].loc[data[k]['merchant_id'].eq(merchant_id)].copy()
              for k in ('orders','payments','contracts','settlements','lines','bank','refunds','chargebacks')}
    orders, payments, contracts, settlements, lines, bank, refunds, chargebacks = (
        scoped[k] for k in ('orders','payments','contracts','settlements','lines','bank','refunds','chargebacks'))
    orders_by_ref = defaultdict(list)
    for _, o in orders.iterrows():
        orders_by_ref[(o['channel_code'], _ref(o['channel_order_ref']))].append(o)
    by_txn = defaultdict(list); by_pid = defaultdict(list); linked = {}
    pid_counts = Counter(payments['payment_id'])
    gross = defaultdict(list); sales_batches = defaultdict(set)
    for _, p in payments.iterrows():
        txn = (p['provider_code'], _ref(p['provider_txn_id']))
        if txn[1]: by_txn[txn].append(p)
        by_pid[p['payment_id']].append(p)
        if p['status'] != 'success' and not (p['method_code']=='COD' and p['status']=='collected_by_carrier'):
            continue
        d = _day(p['completed_at'] if _ref(p['completed_at']) else p['initiated_at'])
        if d is not None and d > AS_OF_DATE: continue
        matches = orders_by_ref[(p['channel_code'], _ref(p['provider_order_ref']))]
        amount = _money(p['amount_vnd'])
        if d is None or not _ref(p['provider_order_ref']) or len(matches)!=1 or pid_counts[p['payment_id']]!=1 or amount is None or amount < 0:
            continue
        linked[p['payment_id']] = (p, matches[0]); gross[p['channel_code']].append((p['payment_id'],amount))
    # Do not count a duplicated provider capture even if different payment IDs.
    bad = {p['payment_id'] for candidates in by_txn.values() if len(candidates)!=1 for p in candidates}
    linked = {k:v for k,v in linked.items() if k not in bad}
    gross = {k:[(pid,a) for pid,a in v if pid in linked] for k,v in gross.items()}
    bank = bank.loc[bank['booking_date'].map(lambda x: (_day(x) or AS_OF_DATE+timedelta(days=1))<=AS_OF_DATE)]
    # Validate bank uniqueness across all merchant batches, not just per order.
    checks = reconcile_all_bank_batches(settlements,bank)
    ok_ids = set(checks.loc[checks['bank_status'].eq('BANK_AMOUNT_MATCHED'),'settlement_id']) if not checks.empty else set()
    ref_counts = Counter(_ref(v) for v in settlements['bank_reference'] if _ref(v))
    batch_counts = Counter(settlements['settlement_id']); line_counts = Counter(lines['line_id'])
    confirmed = {}
    for _, s in settlements.iterrows():
        sid=s['settlement_id']; paid=_day(s['paid_out_at']); ref=_ref(s['bank_reference'])
        if (sid not in ok_ids or batch_counts[sid]!=1 or (ref and ref_counts[ref]!=1)
                or s['status']!='paid' or paid is None or paid>AS_OF_DATE): continue
        sl=lines.loc[lines['settlement_id'].eq(sid)]
        if (sl.empty or not sl['provider_code'].eq(s['provider_code']).all()
                or any(line_counts[lid]!=1 for lid in sl['line_id'])
                or any(_money(a) is None for a in sl['amount_vnd'])
                or not check_settlement_batch(s,sl)['is_matched']): continue
        confirmed[sid]=paid
    amounts=defaultdict(Counter); fee_pids=defaultdict(set); sale_pids=defaultdict(set)
    adjustments=[]
    for _, l in lines.iterrows():
        sid=l['settlement_id']; typ=l['line_type']; ref=_ref(l['channel_order_ref']); txn=_ref(l['provider_txn_id'])
        if sid not in confirmed: continue
        amount=_money(l['amount_vnd'])
        if typ=='adjustment' and not ref and not txn:
            adjustments.append(amount); continue
        # Reference + transaction must point to the same capture. A missing
        # transaction is usable only with one exact provider/order reference.
        if txn:
            candidates=by_txn[(l['provider_code'],txn)]
        elif ref:
            candidates=[p for p,o in linked.values() if p['provider_code']==l['provider_code'] and _ref(o['channel_order_ref'])==ref]
        else: continue
        if len(candidates)!=1: continue
        pid=candidates[0]['payment_id']
        if pid not in linked: continue
        p,o=linked[pid]; ch=o['channel_code']
        if ref and ref!=_ref(o['channel_order_ref']): continue
        if typ=='sale':
            sale_pids[ch].add(pid); sales_batches[pid].add(sid)
        if typ in DEDUCTION_TYPES:
            amounts[ch][typ]+=abs(amount)
            if typ=='payment_fee': fee_pids[ch].add(pid)
    # Cash receipts with explicit zero recorded fee are known zero; cash
    # drawer shortage is not a fee or settlement-speed sample.
    for pid,(p,o) in linked.items():
        if p['method_code']=='CASH' and _money(p['fee_vnd'])==0:
            sale_pids[o['channel_code']].add(pid)
    speed=defaultdict(list)
    for pid,sids in sales_batches.items():
        if len(sids)!=1: continue
        p,o=linked[pid]
        days=_speed(_base_day(o,p,contracts),confirmed[next(iter(sids))])
        if days is not None: speed[o['channel_code']].append(days)
    # Completed customer refunds: source refund records, not summed again
    # from payout lines. Chargebacks: bank debit evidence, once per line.
    refund_amounts=defaultdict(list)
    rcounts=Counter(refunds['refund_id'])
    for _,r in refunds.iterrows():
        d=_day(r['completed_at']); pid=r['payment_id']; a=_money(r['amount_vnd'])
        if r['status']!='completed' or d is None or d>AS_OF_DATE or rcounts[r['refund_id']]!=1 or pid not in linked or a is None or a<0: continue
        p,o=linked[pid]
        if r['order_id']==o['order_id']: refund_amounts[o['channel_code']].append(a)
    cb_amounts=defaultdict(list); cbcounts=Counter(chargebacks['statement_line_id'])
    for _,r in chargebacks.iterrows():
        d=_day(r['booking_date']); pid=r['payment_id']; a=_money(r['chargeback_amount_vnd'])
        if r['match_status']!='MATCHED' or d is None or d>AS_OF_DATE or cbcounts[r['statement_line_id']]!=1 or pid not in linked or a is None: continue
        p,o=linked[pid]
        if r['order_id']==o['order_id']: cb_amounts[o['channel_code']].append(abs(a))
    channels=sorted(set(orders['channel_code']))
    def aggregate(chs):
        g=[v for ch in chs for _,v in gross.get(ch,[])]; n=len(g)
        fee_known=sum(len(sale_pids[ch]|fee_pids[ch]) for ch in chs)
        fee=sum(amounts[ch]['payment_fee'] for ch in chs) if fee_known else None
        deduct=sum(sum(amounts[ch].values()) for ch in chs) if fee_known or any(amounts[ch] for ch in chs) else None
        gross_vnd=sum(g) if n else None
        days=[d for ch in chs for d in speed[ch]]
        rate=(float((Decimal(fee)*100/Decimal(gross_vnd)).quantize(Decimal('0.0001'),rounding=ROUND_HALF_UP))
              if fee is not None and gross_vnd else None)
        return dict(total_deductions_vnd=deduct,actual_payment_fee_vnd=fee,
                    gross_successful_collection_vnd=gross_vnd,effective_fee_pct=rate,
                    median_settlement_business_days=_median(days),settlement_speed_sample_count=len(days),
                    gross_collection_payment_count=n,fee_evidence_payment_count=fee_known,
                    fee_metric_basis='CONFIRMED_SETTLEMENT_SUBTOTAL_OVER_KNOWN_GROSS',
                    refund_vnd=sum(a for ch in chs for a in refund_amounts[ch]),
                    chargeback_vnd=sum(a for ch in chs for a in cb_amounts[ch]))
    merchant=aggregate(channels)
    merchant['period_adjustment_vnd']=sum(adjustments) if confirmed else None
    return merchant,{ch:aggregate([ch]) for ch in channels}
