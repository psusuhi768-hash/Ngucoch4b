"""Second evaluation slice: conservative evidence-based findings; unresolved cases stay under review.
Fixed sandbox snapshot, not a live or final API contract.
"""
from datetime import date

import pandas as pd

from core import data_loader as dl
from core.reporting_rules import business_ageing, queue_group
from core.evidence import build_evidence
from core.cash_review import direct_cash_review
from core.forecast import AS_OF_DATE, forecast_order, calculate_expected_net, select_contract, calculate_expected_payout_date, calculate_grace_deadline
from core.reconcile import (
    match_payments, reconcile_refund, reconcile_cod, reconcile_bank_order,
    reconcile_accounting, reconcile_chargebacks, reconcile_cash_drawer,
    classify_bank_entries, reconcile_direct_transfers,
)


def load_evaluation_inputs():
    """Load once per run; source DB is read-only."""
    data = {
        'orders': dl.load_orders(), 'payments': dl.load_payments(),
        'contracts': dl.load_contracts(), 'refunds': dl.load_refunds(),
        'cod': dl.load_cod_shipments(), 'settlements': dl.load_settlements(),
        'lines': dl.load_settlement_lines(), 'bank': dl.load_bank_statement(),
    }
    conn = dl.get_connection()
    try:
        data['orders'] = data['orders'].merge(pd.read_sql_query(
            'SELECT merchant_id, order_id, promise_deliver_by, oms_payment_status, oms_settlement_status, oms_paid_amount_vnd FROM sales_orders', conn),
            on=['merchant_id','order_id'], validate='one_to_one')
        for key, table in [('books', 'ar_subledger'), ('journal', 'gl_journal'),
                           ('drawers', 'cash_drawer_daily')]:
            data[key] = pd.read_sql_query(f'SELECT * FROM {table}', conn)
    finally:
        conn.close()
    data['accounting'] = reconcile_accounting(
        data['orders'], data['books'], data['journal'], data['lines'], data['settlements'])
    data['chargebacks'] = reconcile_chargebacks(data['bank'], data['orders'], data['payments'])
    data['cash'] = reconcile_cash_drawer(data['orders'], data['payments'], data['drawers'])
    data['transfers'] = reconcile_direct_transfers(data['payments'],
        classify_bank_entries(data['bank'], data['settlements']))
    return data


def _rows(frame, merchant, order_id, order_column='order_id'):
    return frame[(frame['merchant_id'] == merchant) & (frame[order_column] == order_id)]


def _number(value):
    value = pd.to_numeric(value, errors='coerce')
    return None if pd.isna(value) else int(value)


def _evaluate_primary(merchant_id, order_id, data):
    """Evaluate one scoped order; caller must still enforce authenticated membership."""
    orders = data['orders'][data['orders']['merchant_id'] == merchant_id]
    selected = orders[orders['order_id'] == order_id]
    if len(selected) != 1:
        raise ValueError('Order not found or ambiguous')
    order = selected.iloc[0]
    scoped = {key: frame[frame['merchant_id'] == merchant_id]
              for key, frame in data.items() if key != 'orders'}
    payments = scoped['payments']
    refund = reconcile_refund(order, payments, scoped['refunds'])
    bank = reconcile_bank_order(order, payments, scoped['settlements'], scoped['lines'], scoped['bank'])
    related = match_payments(order, payments)
    result = {
        'order_id': order_id, 'merchant_id': merchant_id,
        'channel': str(order['channel_code']),
        'as_of_date': AS_OF_DATE.isoformat(), 'root_cause_code': None,
        'status': 'NEEDS_REVIEW', 'confidence_level': 'LOW',
        'insufficient_data': True, 'is_exception': None, 'priority_group': 'NEEDS_REVIEW', 'findings': [], 'claim_allowed': False,
        'is_customer_money': bool(refund['customer_money_due_vnd']),
        'open_exposure_vnd': None, 'customer_money_due_vnd': refund['customer_money_due_vnd'],
        'customer_paid_vnd': refund['captured_amount_vnd'],
        'actual_received_vnd': bank['bank_confirmed_net_vnd'],
        'expected_net_vnd': None, 'contractual_fee_vnd': None,
        'difference_vnd': None, 'expected_payout_date': None, 'grace_deadline': None,
        'overdue_days': None, 'priority': 'HIGH' if refund['customer_money_due_vnd'] else 'MEDIUM',
        'impacts_books': False, 'action_amount_vnd': None, 'approval_levels': None,
        'action_type': None, 'approval_allowed': False,
        'review_reason': 'Rule not yet implemented or evidence incomplete', 'evidence': [],
    }
    def evidence(table, ids, facts=None):
        for record_id in ids:
            result['evidence'].append({'source_table': table, 'record_id': str(record_id),
                                       'facts': facts or {}})
    evidence('sales_orders', [order_id], {'customer_payable_vnd': refund['customer_payable_vnd']})
    evidence('payments', related['payment_id'])
    evidence('refunds', refund['completed_refund_ids'])
    evidence('settlement_lines', bank['settlement_line_ids'])
    evidence('settlements', bank['settlement_ids'])
    evidence('bank_statement', bank['bank_statement_line_ids'])
    try:
        forecast = forecast_order(order_id, orders, payments, scoped['contracts'])
    except ValueError:
        result['review_reason'] = 'Missing or ambiguous contract or transaction time'
        return result
    expected = forecast['contractual_net_vnd']
    actual = bank['bank_confirmed_net_vnd']
    result.update(expected_net_vnd=expected,
                  contractual_fee_vnd=forecast.get('processing_fee_vnd') if expected is not None else None,
                  expected_payout_date=forecast['expected_payout_date'],
                  grace_deadline=forecast['grace_deadline'])
    if forecast['contract_id']:
        evidence('merchant_provider_contracts', [forecast['contract_id']])
    if expected is not None and actual is not None:
        result['difference_vnd'] = expected - actual
    def finding(code, status, exposure, action, amount=None, books=False, priority='HIGH'):
        result.update(root_cause_code=code, status=status, open_exposure_vnd=exposure,
                      is_exception=code not in ('IN_TRANSIT', 'NONE'), confidence_level='HIGH',
                      insufficient_data=False, review_reason=None, action_type=action,
                      action_amount_vnd=amount, impacts_books=books, priority=priority,
                      approval_allowed=action is not None,
                      approval_levels=(2 if books or abs(amount or 0)>1_000_000 else 1) if action else 0)
        result['priority_group'] = ('CUSTOMER_MONEY' if code in ('DUPLICATE_CAPTURE','CANCEL_NOT_REFUNDED') else
                                    'IN_TRANSIT' if code=='IN_TRANSIT' else 'MATCHED' if code=='NONE' else
                                    'ACCOUNTING_DISCREPANCY' if status=='BOOK_MISMATCH' else 'MONEY_AT_RISK')
        result['claim_allowed'] = action in ('PREPARE_CARRIER_CLAIM', 'PREPARE_PROVIDER_CLAIM')
        result['findings'] = [{'root_cause_code': code, 'open_exposure_vnd': exposure,
                               'action_amount_vnd': amount, 'action_type': action}]
        return result
    # Do not conclude a finding when settlement keys conflict.
    if bank.get('settlement_link_conflict'):
        result['review_reason'] = 'Conflicting settlement transaction or order references'
        return result
    # Do not conclude a single-cause finding where known overlapping evidence exists.
    cb = _rows(scoped['chargebacks'], merchant_id, order_id)
    cash = _rows(scoped['cash'], merchant_id, order_id, 'allocated_order_id')
    local_oms = payments[payments['order_id']==order_id]
    conflicting = pd.concat([related[related['order_id'].ne(order_id)],
                    local_oms[local_oms['provider_order_ref'].fillna('').str.strip()!=str(order['channel_order_ref']).strip()]])
    if not conflicting.empty or related['payment_id'].duplicated().any():
        result['review_reason'] = 'Conflicting payment linkage'
        if not conflicting.empty:
            evidence('payments', conflicting['payment_id'].unique())
            result.update(root_cause_code='ORDER_MAPPING_ERROR', is_exception=True)
            result['findings'] = [{'root_cause_code':'ORDER_MAPPING_ERROR','open_exposure_vnd':None,
                                   'action_type':None,'action_amount_vnd':None}]
        return result
    books = _rows(scoped['books'], merchant_id, order_id)
    book = books.iloc[0] if len(books) == 1 else None
    full_capture = (refund['capture_count'] == 1 and refund['capture_difference_vnd'] == 0
                    and refund['refunded_amount_vnd'] == 0 and order['fulfillment_status'] == 'delivered')
    if not cb.empty or not cash.empty:
        # Only allocate one independent money difference when the base receipt is confirmed.
        if not cb.empty and cash.empty and full_capture and expected is not None and actual == expected:
            if (cb['match_status'].eq('MATCHED').all() and cb['statement_line_id'].is_unique
                    and book is not None and _number(book['bank_booked_vnd']) == actual):
                amount = int(cb['chargeback_amount_vnd'].sum())
                evidence('bank_statement', cb['statement_line_id'], {'chargeback_amount_vnd': amount})
                result.update(actual_received_vnd=actual-amount, difference_vnd=amount)
                return finding('CHARGEBACK', 'MONEY_AT_RISK', amount, 'REVIEW_CHARGEBACK', amount, True)
        if cb.empty and len(cash) == 1 and full_capture and related['method_code'].eq('CASH').all():
            row = cash.iloc[0]
            amount = _number(row['shortage_vnd'])
            if (row['cash_status'] == 'CASH_DRAWER_SHORT' and amount is not None and amount > 0
                    and book is not None and _number(book['cash_booked_vnd']) == refund['customer_payable_vnd']):
                evidence('cash_drawer_daily', [f"{merchant_id}/{row['business_date']}"],
                         {'shortage_vnd': amount, 'allocation_only': True})
                evidence('payments', row['payment_ids'])
                evidence('ar_subledger', [order_id], {'cash_booked_vnd': refund['customer_payable_vnd']})
                return finding('CASH_DRAWER_SHORT', 'OPERATIONAL_ALERT', amount, 'INTERNAL_CASH_REVIEW', amount)
        result['review_reason'] = 'Overlapping or incomplete chargeback/cash evidence'
        return result
    # Direct CASH has no provider payout. Match against daily drawer AND order books.
    # Preserve the existing operational shortage anchor and overlap precedence above.
    cash_only = not related.empty and related['method_code'].eq('CASH').all()
    def cash_review():
        reason, refs, verified_cash = direct_cash_review(
            order, related, refund, forecast, bank, scoped, AS_OF_DATE)
        for table, ids in refs:
            evidence(table, ids)
        result.update(expected_payout_date=None, grace_deadline=None)
        if reason is not None:
            result['review_reason'] = reason
            return result
        result.update(actual_received_vnd=verified_cash, difference_vnd=0,
                      confidence_reason='CASH: merchant/day drawer balanced; order payment, AR and GL reconcile')
        return finding('NONE', 'MATCHED', 0, None, priority='NONE')
    if cash_only and full_capture and not bank['has_settlement']:
        return cash_review()
    if expected is None:
        # Partial captures are not treated as successful full captures by forecast.
        partial = related[related['status']=='partial']
        if (len(related)==len(partial)==1 and book is not None and refund['refunded_amount_vnd']==0
                and order['fulfillment_status']=='delivered' and actual is not None
                and int(order['discount_platform_vnd'])==0):
            pay = partial.iloc[0]; paid = _number(pay['amount_vnd']); payable = refund['customer_payable_vnd']
            if (paid is not None and 0 < paid < payable and _number(pay['fee_vnd'])==0
                    and actual==paid and bank['sale_vnd']==paid and bank['refund_vnd']==0
                    and _number(book['bank_booked_vnd'])==actual and _number(book['open_ar_vnd'])==payable-paid):
                evidence('payments', [pay['payment_id']], {'partial_capture_vnd': paid})
                evidence('ar_subledger', [order_id], {'open_ar_vnd': payable-paid})
                result.update(customer_paid_vnd=paid, difference_vnd=payable-paid)
                return finding('PARTIAL_PAYMENT', 'MONEY_AT_RISK', payable-paid, 'REVIEW_CUSTOMER_RECEIVABLE', payable-paid)
        held = related[related['status']=='held']
        if (len(held)==len(related)==1 and not bank['has_settlement'] and book is not None
                and order['fulfillment_status']=='delivered' and _number(book['bank_booked_vnd'])==0):
            pay = held.iloc[0]
            try:
                contract, assumption = select_contract(order, pay, scoped['contracts'])
                estimate = calculate_expected_net(order, contract)['expected_net_vnd']
                hypothetical = pay.copy(); hypothetical['status']='success'
                internal_date = calculate_expected_payout_date(order, hypothetical, contract)
                deadline = calculate_grace_deadline(internal_date)
            except ValueError:
                return result
            if (deadline and AS_OF_DATE>date.fromisoformat(deadline) and estimate>0
                    and _number(pay['amount_vnd'])==refund['customer_payable_vnd']
                    and _number(book['open_ar_vnd'])==estimate and assumption is None):
                evidence('payments',[pay['payment_id']],{'status':'held'})
                evidence('merchant_provider_contracts',[contract['contract_id']])
                evidence('ar_subledger',[order_id],{'open_ar_vnd':estimate})
                result.update(internal_payout_estimate_date=internal_date, internal_grace_deadline=deadline,
                              exposure_basis='INTERNAL_HOLD_ESTIMATE', overdue_days=business_ageing(deadline, AS_OF_DATE))
                return finding('PROVIDER_HOLD','OVERDUE',estimate,'REVIEW_PROVIDER_HOLD',estimate)
        if (len(related)>0 and related['status'].eq('failed').all() and not bank['has_settlement']
                and order.get('oms_payment_status')=='paid' and order['fulfillment_status']=='delivered'
                and book is not None and _number(book['bank_booked_vnd'])==refund['customer_payable_vnd']
                and refund['customer_payable_vnd']>0):
            evidence('payments', related['payment_id'], {'status':'failed'})
            evidence('ar_subledger',[order_id],{'bank_booked_vnd':_number(book['bank_booked_vnd'])})
            result.update(root_cause_code='FALSE_PAYMENT_SUCCESS', is_exception=True,
                          review_reason='Failed provider payment conflicts with OMS and books; verify bank receipt before action')
            result['findings']=[{'root_cause_code':'FALSE_PAYMENT_SUCCESS','open_exposure_vnd':None,'action_type':None,'action_amount_vnd':None}]
            return result
        transfers = _rows(scoped['transfers'], merchant_id, order_id) if 'transfers' in scoped else pd.DataFrame()
        if (len(transfers) == 1 and transfers.iloc[0]['transfer_status'] == 'UNIQUE_CANDIDATE'
                and refund['capture_count'] == 0 and not bank['has_settlement']):
            row = transfers.iloc[0]
            evidence('bank_statement', [row['suggested_bank_id']], {'candidate_amount_vnd': int(row['suggested_amount_vnd'])})
            evidence('payments', [row['payment_id']])
            result.update(root_cause_code='TRANSFER_UNMATCHED', is_exception=True,
                          confidence_level='MEDIUM', review_reason='Candidate only; confirm attribution before approval')
            result['findings'] = [{'root_cause_code': 'TRANSFER_UNMATCHED', 'open_exposure_vnd': None,
                                   'action_type': None, 'action_amount_vnd': None}]
        return cash_review() if cash_only and not bank['has_settlement'] and result['root_cause_code'] is None else result
    if (order['fulfillment_status']=='cancelled' and refund['capture_count']==1
            and refund['capture_difference_vnd']==0 and refund['refunded_amount_vnd']==0
            and actual==expected and expected>0 and bank['refund_vnd']==0):
        # Customer refund liability is gross; retained payout is net.
        return finding('CANCEL_NOT_REFUNDED', 'CUSTOMER_MONEY', -actual,
                       'PROPOSE_REFUND', refund['customer_money_due_vnd'])
    if (order['fulfillment_status']=='returned' and refund['capture_count']==1
            and refund['capture_difference_vnd']==0 and refund['refunded_amount_vnd']==refund['customer_payable_vnd']
            and actual is not None and actual==expected-refund['refunded_amount_vnd']
            and bank['refund_vnd']==refund['refunded_amount_vnd'] and book is not None
            and _number(book['bank_booked_vnd'])==expected
            and (_number(book['revenue_511_vnd']) or 0)>0
            and int(order['discount_platform_vnd'])==0):
        evidence('ar_subledger', [order_id], {'bank_booked_vnd': expected,
                    'revenue_511_vnd': _number(book['revenue_511_vnd'])})
        return finding('REFUND_NOT_SYNCED', 'BOOK_MISMATCH', 0, 'PROPOSE_BOOK_CORRECTION',
                       refund['refunded_amount_vnd'], True, 'MEDIUM')
    if refund['customer_money_due_vnd'] > 0:
        # Require two full captures and verified excess net; do not mistake arbitrary overpayment for duplicate.
        captures = related[related['status'] == 'success']
        if (order['fulfillment_status'] == 'delivered' and len(captures) == 2
                and captures['amount_vnd'].eq(refund['customer_payable_vnd']).all()
                and refund['refunded_amount_vnd'] == 0 and actual is not None and actual > expected):
            # If the confirmed bank receipt is not fully recorded in books, resolving the
            # duplicate also requires accounting reconciliation. Fail closed if unknown.
            booked_bank = _number(book['bank_booked_vnd']) if book is not None else None
            impacts_books = booked_bank != actual
            if book is not None:
                evidence('ar_subledger', [order_id], {'bank_booked_vnd': booked_bank})
            return finding('DUPLICATE_CAPTURE', 'DUPLICATE_CAPTURE', expected-actual,
                           'PROPOSE_REFUND', refund['customer_money_due_vnd'], impacts_books)
        return cash_review() if cash_only and not bank['has_settlement'] else result
    cod = reconcile_cod(order_id, orders, payments, scoped['contracts'], scoped['cod'])
    if cod is not None and bank['bank_order_status'] == 'NO_SETTLEMENT':
        evidence('cod_shipments', cod['shipment_ids'], {'pending_net_vnd': cod['pending_net_vnd']})
        if (order['fulfillment_status'] == 'delivered' and refund['capture_count'] == 1
                and refund['capture_difference_vnd'] == 0 and refund['refunded_amount_vnd'] == 0
                and cod['pending_net_vnd'] == expected and expected > 0):
            if cod['cod_status'] == 'COD_OVERDUE':
                result['actual_received_vnd'] = 0
                result['difference_vnd'] = expected
                result['overdue_days'] = business_ageing(forecast['grace_deadline'], AS_OF_DATE)
                return finding('COD_NOT_REMITTED', 'OVERDUE', expected, 'PREPARE_CARRIER_CLAIM', expected)
            if cod['cod_status'] == 'IN_TRANSIT':
                result['overdue_days'] = 0
                return finding('IN_TRANSIT', 'IN_TRANSIT', 0, None, priority='NONE')
    # Stale fee: require actual receipt, correct actual fee, matching open AR and prior contract evidence.
    accounting = _rows(scoped['accounting'], merchant_id, order_id)
    books = _rows(scoped['books'], merchant_id, order_id)
    if (actual == expected and refund['capture_count'] == 1 and refund['capture_difference_vnd'] == 0
            and refund['refunded_amount_vnd'] == 0 and order['fulfillment_status'] == 'delivered'
            and len(accounting) == len(books) == 1):
        acc = accounting.iloc[0]
        fees = acc['fee_differences']
        fee = fees.get('payment_fee', {})
        delta = fee.get('difference_vnd')
        current = scoped['contracts'][scoped['contracts']['contract_id'] == forecast['contract_id']]
        if (acc['accounting_status'] == 'DISCREPANCY' and delta is not None and delta > 0
                and len(fees) == 4 and all(v['difference_vnd']==0 for k,v in fees.items() if k!='payment_fee')
                and fee['actual_vnd'] == forecast['processing_fee_vnd'] == bank['payment_fee_vnd']
                and _number(books.iloc[0]['open_ar_vnd']) == delta
                and _number(books.iloc[0]['bank_booked_vnd']) == actual
                and acc['journal_ids'] and len(current)==1):
            current = current.iloc[0]
            prior = scoped['contracts'][(scoped['contracts']['provider_code']==current['provider_code'])
                    & (scoped['contracts']['method_code']==current['method_code'])
                    & (scoped['contracts']['rail_code']==current['rail_code'])
                    & (scoped['contracts']['effective_to'].fillna('')!='')
                    & (scoped['contracts']['effective_to']<current['effective_from'])]
            if not prior.empty:
                prior = prior[prior['effective_to']==prior['effective_to'].max()]
                if len(prior)==1 and calculate_expected_net(order, prior.iloc[0])['processing_fee_vnd']==fee['booked_vnd']:
                    evidence('merchant_provider_contracts', [prior.iloc[0]['contract_id']])
                    evidence('ar_subledger', [order_id], {'fee_booked_vnd':fee['booked_vnd'], 'open_ar_vnd':delta})
                    evidence('gl_journal', acc['journal_ids'])
                    return finding('STALE_FEE_SCHEDULE', 'BOOK_MISMATCH', 0, 'PROPOSE_BOOK_CORRECTION', delta, True, 'MEDIUM')
    # Generic timing, only for fully captured delivered non-cash/non-COD orders.
    if (full_capture and expected > 0 and not bank['has_settlement'] and cod is None
            and not related['method_code'].isin(['CASH', 'TRANSFER', 'COD']).any()
            and forecast['grace_deadline']):
        overdue = business_ageing(forecast['grace_deadline'], AS_OF_DATE)
        result['overdue_days'] = max(0, overdue)
        if AS_OF_DATE <= date.fromisoformat(forecast['grace_deadline']):
            return finding('IN_TRANSIT', 'IN_TRANSIT', 0, None, priority='NONE')
        # Absence of payout alone is not enough if books claim receipt.
        if book is not None and _number(book['bank_booked_vnd']) == 0:
            return finding('SETTLEMENT_LATE', 'OVERDUE', expected, 'PREPARE_PROVIDER_CLAIM', expected)
    if full_capture and actual is not None and book is not None and len(accounting) == 1:
        acc = accounting.iloc[0]
        fees = acc['fee_differences']
        if len(fees) == 4 and acc['accounting_status'] in ('MATCHED', 'DISCREPANCY'):
            contract_fees = {'payment_fee': forecast['processing_fee_vnd'],
                             'commission': forecast['commission_vnd'],
                             'withholding': forecast['withholding_vnd'],
                             'shipping_fee': int(order['shipping_merchant_vnd'])}
            correct_fees = all(fees[k]['actual_vnd'] == v for k,v in contract_fees.items())
            diffs = [k for k,v in fees.items() if v['difference_vnd'] != 0]
            if (_number(book['bank_booked_vnd']) == actual and acc['journal_ids']
                    and actual == expected and correct_fees):
                ar = _number(book['open_ar_vnd'])
                liability = _number(book['liability_3387_vnd'])
                evidence('ar_subledger', [order_id], {'open_ar_vnd': ar, 'liability_3387_vnd': liability})
                evidence('gl_journal', acc['journal_ids'])
                subsidy = int(order['discount_platform_vnd'])
                if (not diffs and subsidy>0 and ar==0 and liability==subsidy
                        and bank['platform_subsidy_vnd']==subsidy
                        and _number(book['invoice_ar_vnd'])==int(order['seller_basis_vnd'])):
                    return finding('PLATFORM_SUBSIDY_MISSING','BOOK_MISMATCH',0,'PROPOSE_BOOK_CORRECTION',subsidy,True,'MEDIUM')
                if not diffs and ar == 0 and liability == 0:
                    return finding('NONE', 'MATCHED', 0, None, priority='NONE')
                mapping = {'payment_fee':'FEE_NOT_ACCRUED', 'commission':'COMMISSION_NOT_ACCRUED',
                           'withholding':'WITHHOLDING_NOT_ACCRUED'}
                if len(diffs) == 1 and diffs[0] in mapping:
                    key = diffs[0]; fee = fees[key]; amount = fee['difference_vnd']
                    if fee['booked_vnd'] == 0 and amount > 0 and ar == amount and liability == 0:
                        return finding(mapping[key], 'BOOK_MISMATCH', 0, 'PROPOSE_BOOK_CORRECTION', amount, True, 'MEDIUM')
            if (correct_fees and not diffs and _number(book['bank_booked_vnd'])==actual
                    and bank['refund_vnd']==0 and bank['adjustment_vnd']==0):
                penalty=bank['penalty_vnd']
                delivered=pd.to_datetime(order.get('delivered_at'),errors='coerce',utc=True)
                promised=pd.to_datetime(order.get('promise_deliver_by'),errors='coerce',utc=True)
                if (penalty>0 and expected-actual==penalty and pd.notna(delivered)
                        and pd.notna(promised) and delivered<=promised):
                    evidence('sales_orders',[order_id],{'delivered_at':str(delivered),'promise_deliver_by':str(promised)})
                    return finding('PAYOUT_NETTING','MONEY_AT_RISK',penalty,'PREPARE_PROVIDER_CLAIM',penalty)
                shipping=int(order['shipping_customer_vnd'])
                if (shipping>0 and int(order['discount_platform_vnd'])==0 and bank['penalty_vnd']==0
                        and expected-actual==shipping and bank['sale_vnd']==refund['customer_payable_vnd']-shipping):
                    return finding('SHIPPING_OMITTED','MONEY_AT_RISK',shipping,'PREPARE_PROVIDER_CLAIM',shipping)
            fee_excess = fees['payment_fee']['actual_vnd'] - contract_fees['payment_fee']
            if (fee_excess > 0 and expected-actual == fee_excess and not diffs
                    and all(fees[k]['actual_vnd']==v for k,v in contract_fees.items() if k!='payment_fee')
                    and _number(book['bank_booked_vnd']) == actual and bank['penalty_vnd']==0
                    and bank['refund_vnd']==0 and bank['adjustment_vnd']==0):
                return finding('FEE_OVERCHARGE', 'MONEY_AT_RISK', fee_excess, 'PREPARE_PROVIDER_CLAIM', fee_excess)
    return cash_review() if cash_only and not bank['has_settlement'] else result


def evaluate_merchant(merchant_id, data):
    """Internal batch evaluation; no authentication implied."""
    orders = data['orders'][data['orders']['merchant_id'] == merchant_id]
    return [evaluate_order(merchant_id, oid, data) for oid in orders['order_id']]


def evaluate_all(data):
    """Offline use only; never expose this function directly to merchant callers."""
    return [r for merchant in data['orders']['merchant_id'].unique()
            for r in evaluate_merchant(merchant, data)]


# BA 1.2: conservative evidence review boundary.
def evaluate_order(merchant_id, order_id, data):
    r = _evaluate_primary(merchant_id, order_id, data)
    code = r['root_cause_code']
    signals = []
    for key, col, kind, expected in (
        ('chargebacks','order_id','CHARGEBACK_PRESENT','CHARGEBACK'),
        ('cash','allocated_order_id','CASH_ALLOCATION_PRESENT','CASH_DRAWER_SHORT'),
    ):
        rows = _rows(data[key], merchant_id, order_id, col)
        if not rows.empty and code != expected:
            ids = rows['statement_line_id'].astype(str).tolist() if key == 'chargebacks' else [f'{merchant_id}/{d}' for d in rows['business_date']]
            signals.append(dict(signal_type=kind, record_ids=sorted(set(ids)), open_exposure_vnd=None, approval_allowed=False))
    if r['customer_money_due_vnd'] and code not in ('DUPLICATE_CAPTURE','CANCEL_NOT_REFUNDED'):
        signals.append(dict(signal_type='CUSTOMER_MONEY_REVIEW',record_ids=[order_id],open_exposure_vnd=None,approval_allowed=False))
    r['secondary_signals'] = signals
    r['evidence'] = build_evidence(r['evidence'], data, merchant_id, order_id)
    missing = [f"{e['source_table']}:{e['record_id']}" for e in r['evidence'] if not e['source_found']]
    r['missing_or_ambiguous_evidence'] = missing
    if missing or signals:
        reason = 'Missing/ambiguous evidence or overlapping money signals'
        if (r.get('review_reason') or '').startswith('CASH:'):
            reason = r['review_reason'] + '; ' + reason
        elif (r.get('confidence_reason') or '').startswith('CASH:'):
            # Never retain a positive cash conclusion if source verification fails.
            r.update(root_cause_code=None, findings=[], is_exception=None,
                     actual_received_vnd=None, difference_vnd=None, priority_group='NEEDS_REVIEW')
            code = None
        r.update(insufficient_data=True,status='NEEDS_REVIEW',review_reason=reason)
    if r['insufficient_data']:
        r.update(confidence_level='LOW',open_exposure_vnd=None,approval_allowed=False,approval_levels=None,claim_allowed=False,action_type=None,action_amount_vnd=None)
        for f in r['findings']:
            f.update(open_exposure_vnd=None,action_type=None,action_amount_vnd=None,approval_allowed=False)
    # Cash order finding is a technical allocation, not an actionable proposal.
    r['kpi_excluded'] = code == 'CASH_DRAWER_SHORT'
    if r['kpi_excluded']:
        r.update(approval_allowed=False,approval_levels=None if r['insufficient_data'] else 0,claim_allowed=False,third_party_export_allowed=False)
        for f in r['findings']:
            f['approval_allowed'] = False
    r['queue_group'] = queue_group(r)
    owners = {'COD_NOT_REMITTED':'carrier_ops','TRANSFER_UNMATCHED':'bank_recon','CASH_DRAWER_SHORT':'store_ops','PAYOUT_NETTING':'marketplace_ops',
              **dict.fromkeys(('FEE_NOT_ACCRUED','STALE_FEE_SCHEDULE','REFUND_NOT_SYNCED','PARTIAL_PAYMENT','PLATFORM_SUBSIDY_MISSING','COMMISSION_NOT_ACCRUED','CANCEL_NOT_REFUNDED','WITHHOLDING_NOT_ACCRUED'),'merchant_finance')}
    r['default_owner'] = owners.get(code,'payment_ops') if code not in (None,'NONE','IN_TRANSIT') else None
    age = r['overdue_days']
    r['ageing_bucket'] = None if age is None else 'NOT_OVERDUE' if age == 0 else '1-7' if age <= 7 else '8-30' if age <= 30 else '31+'
    r['confidence_reason'] = r['review_reason'] if r['insufficient_data'] else (r.get('confidence_reason') or 'Primary rule conditions satisfied; linked source evidence')
    r['exposure_aggregation'] = 'UNRESOLVED' if r['open_exposure_vnd'] is None else 'PRIMARY_ONLY'
    return r
