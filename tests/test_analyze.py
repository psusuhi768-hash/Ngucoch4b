import json
import pytest
from core.analyze import summarize_orders, analyze_merchant
from core.evaluate import load_evaluation_inputs, evaluate_merchant


def row(oid, code='NONE', amount=0, **kw):
    r=dict(merchant_id='M',order_id=oid,channel='WEB',as_of_date='2026-12-02',
           root_cause_code=code,is_exception=code not in ('NONE','IN_TRANSIT'),
           insufficient_data=False,confidence_level='HIGH',open_exposure_vnd=amount,
           expected_net_vnd=100,actual_received_vnd=100,customer_money_due_vnd=0)
    r.update(kw)
    return r


def test_denominator_and_cash_exclusion():
    rows=[row('1'),row('2','IN_TRANSIT'),row('3','CASH_DRAWER_SHORT',20),
          row('4','COD_NOT_REMITTED',25),row('5',None,None,insufficient_data=True),row('6')]
    s=summarize_orders(rows,{'6'})
    assert (s['total_orders'],s['matched_orders'],s['match_rate_denominator'])==(6,1,2)
    assert s['match_rate_pct']==50 and s['cash_excluded_order_count']==2
    assert s['manual_review_count']==1 and s['exception_count']==1
    assert s['positive_exposure_vnd']==25 and s['exposure_unknown_order_count']==1


def test_signed_exposure_and_ageing():
    s=summarize_orders([row('1','COD_NOT_REMITTED',100,grace_deadline='2026-09-15'),
                        row('2','DUPLICATE_CAPTURE',-80),row('3','STALE_FEE_SCHEDULE',0)])
    assert (s['positive_exposure_vnd'],s['negative_exposure_vnd'],s['net_exposure_vnd'])==(100,-80,20)
    assert s['ageing_buckets']['31+']=={'order_count':1,'exposure_vnd':100}


def test_unknown_not_zero():
    s=summarize_orders([row('1',None,None,insufficient_data=True,actual_received_vnd=100,expected_net_vnd=None)])
    assert s['match_rate_pct'] is None and s['actual_received_vnd'] is None
    assert s['expected_revenue_vnd'] is None and s['net_exposure_vnd'] is None
    assert s['effective_fee_pct'] is None


def test_duplicate_scope_and_snapshot():
    for rows in ([row('1'),row('1')],[row('1'),row('2',merchant_id='OTHER')], [row('1',as_of_date='2026-12-03')]):
        with pytest.raises(ValueError): summarize_orders(rows)


def test_empty_denominator():
    s=summarize_orders([row('1','IN_TRANSIT')])
    assert s['match_rate_denominator']==0 and s['match_rate_pct'] is None
    assert s['in_transit_vnd']==100 and s['open_exposure_vnd']==0


@pytest.fixture(scope='module')
def data(): return load_evaluation_inputs()


@pytest.mark.parametrize('merchant', ['MCH-018','MCH-011'])
def test_merchant_view(data, merchant):
    rows=evaluate_merchant(merchant,data)
    v=analyze_merchant(merchant,data,rows)
    s=v['summary']; ch=v['channels']
    assert s['total_orders']==len(rows)==sum(c['total_orders'] for c in ch)
    assert s['match_rate_denominator']==sum(c['match_rate_denominator'] for c in ch)
    assert s['positive_exposure_vnd']==sum(c['positive_exposure_vnd'] or 0 for c in ch)
    assert s['negative_exposure_vnd']==sum(c['negative_exposure_vnd'] or 0 for c in ch)
    assert s['net_exposure_vnd']==s['positive_exposure_vnd']+s['negative_exposure_vnd']
    assert all(c['merchant_id']==merchant for c in ch)
    if merchant=='MCH-018':
        assert 'ORD-00047' in v['queue_order_ids'] and 'ORD-02186' in v['queue_order_ids']
        assert s['positive_exposure_vnd']>=418460
    else:
        assert 'ORD-00373' in v['queue_order_ids'] and 'ORD-01255' in v['queue_order_ids']
        assert s['negative_exposure_vnd']<=-922807
    assert s['non_sales_credits_vnd']==s['owner_topup_vnd']+s['bank_interest_vnd']
    json.dumps(v,allow_nan=False)


def test_incomplete_or_cross_merchant(data):
    with pytest.raises(ValueError,match='Incomplete'):
        analyze_merchant('MCH-018',data,[])
    with pytest.raises(ValueError,match='Incomplete'):
        analyze_merchant('MCH-018',data,[row('1',merchant_id='MCH-011')])
