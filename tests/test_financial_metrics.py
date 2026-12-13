from datetime import date
import json
import pandas as pd
import pytest
from core.financial_metrics import financial_metrics, _speed, _median, _money
from core.evaluate import load_evaluation_inputs

@pytest.fixture(scope='module')
def data(): return load_evaluation_inputs()

@pytest.mark.parametrize('merchant', ['MCH-018','MCH-011'])
def test_real_metrics_and_channel_rollup(data, merchant):
    s, ch = financial_metrics(merchant,data)
    assert s['gross_successful_collection_vnd'] == sum(c['gross_successful_collection_vnd'] or 0 for c in ch.values())
    assert s['actual_payment_fee_vnd'] == sum(c['actual_payment_fee_vnd'] or 0 for c in ch.values())
    assert s['total_deductions_vnd'] >= s['actual_payment_fee_vnd'] >= 0
    assert 0 < s['fee_evidence_payment_count'] <= s['gross_collection_payment_count']
    assert s['median_settlement_business_days'] >= 0
    assert s['settlement_speed_sample_count'] == sum(c['settlement_speed_sample_count'] for c in ch.values())
    assert all('period_adjustment_vnd' not in c for c in ch.values())
    json.dumps(s,allow_nan=False)


def test_cash_not_payout_or_fee(data):
    m='MCH-018'; copy={k:v.copy() for k,v in data.items()}
    # isolate cash payments, no settlement or refund records
    copy['payments']=copy['payments'].loc[copy['payments']['method_code'].eq('CASH')]
    for key in ['lines','settlements','bank','refunds','chargebacks']:
        copy[key]=copy[key].iloc[:0]
    s,_=financial_metrics(m,copy)
    assert s['gross_successful_collection_vnd']>0
    assert s['actual_payment_fee_vnd']==0 and s['effective_fee_pct']==0
    assert s['median_settlement_business_days'] is None and s['settlement_speed_sample_count']==0


def test_no_bank_confirmation_no_settlement_fee(data):
    copy={**data,'bank':data['bank'].iloc[:0], 'payments':data['payments'].loc[~data['payments']['method_code'].eq('CASH')]}
    s,_=financial_metrics('MCH-011',copy)
    assert s['gross_successful_collection_vnd']>0
    assert s['actual_payment_fee_vnd'] is None and s['total_deductions_vnd'] is None
    assert s['effective_fee_pct'] is None and s['median_settlement_business_days'] is None


def test_duplicate_bank_ref_invalidates_batch(data):
    m='MCH-011'; base,_=financial_metrics(m,data)
    # duplicate every merchant bank entry, including statement line ids
    bank=data['bank']; copy={**data,'bank':pd.concat([bank,bank.loc[bank['merchant_id'].eq(m)]],ignore_index=True)}
    s,_=financial_metrics(m,copy)
    assert s['settlement_speed_sample_count']==0
    assert (s['actual_payment_fee_vnd'] or 0)<base['actual_payment_fee_vnd']


def test_business_days_and_median():
    assert _speed(date(2026,9,1),date(2026,9,3))==1
    assert _speed(date(2026,9,4),date(2026,9,7))==1
    assert _speed(date(2026,9,7),date(2026,9,4)) is None
    assert _median([3,0,1,2])==1.5 and _median([]) is None
    assert _money('10.5') is None and _money('10')==10


def test_cross_merchant_payment_does_not_change_metrics(data):
    m='MCH-011'; base,_=financial_metrics(m,data)
    payments=data['payments'].copy(); payments.loc[payments['merchant_id'].ne(m),'amount_vnd']=999999999
    s,_=financial_metrics(m,{**data,'payments':payments})
    assert s==base


def test_demo_duplicate_capture_gross_not_net(data):
    m='MCH-011'; p=data['payments']; selected=p.loc[(p['merchant_id']==m)&(p['provider_order_ref'].isin(data['orders'].loc[data['orders']['order_id'].eq('ORD-00373'),'channel_order_ref']))]
    assert len(selected)==2
    s,_=financial_metrics(m,{**data,'payments':selected})
    assert s['gross_successful_collection_vnd']==1862000
    assert s['actual_payment_fee_vnd']==16386
