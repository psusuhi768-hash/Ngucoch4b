import pandas as pd
import pytest
from core.matching_rules import compare_vnd
from core.reconcile import (reconcile_bank_batch, reconcile_all_bank_batches,
                            reconcile_bank_order, match_settlement_lines,
                            classify_bank_entries)
from core import data_loader as dl


@pytest.fixture
def batch_and_bank():
    s = pd.Series(dict(settlement_id='STL-001', merchant_id='M1', provider_code='MOMO',
                       bank_account_no='1234', bank_reference='E2ESTL001', net_vnd=100))
    b = pd.DataFrame([dict(statement_line_id='B1', merchant_id='M1', account_no='1234',
        counterparty='MOMO', end_to_end_id='E2ESTL001', bank_ref='E2ESTL001',
        description='PAYOUT MOMO STL-001', amount_vnd=100)])
    return s,b


def test_narrative_whole_token_fallback(batch_and_bank):
    s,b=batch_and_bank
    b.loc[0,'end_to_end_id']=''
    r=reconcile_bank_batch(s,b)
    assert r['bank_match_method']=='NARRATIVE_TOKEN'
    assert r['bank_status']=='BANK_AMOUNT_MATCHED'
    assert classify_bank_entries(b,pd.DataFrame([s])).iloc[0]['bank_category']=='SETTLEMENT_PAYOUT'


@pytest.mark.parametrize('field,value', [('description','PAYOUT MOMO STL-0010'),
    ('description','PAYOUT MOMO STL-001 STL-002'), ('merchant_id','M2'),
    ('account_no','9999'), ('counterparty','VNPAY'), ('bank_ref','E2ESTL002'),
    ('end_to_end_id','E2ESTL002')])
def test_narrative_scope_and_conflict(batch_and_bank,field,value):
    s,b=batch_and_bank
    b.loc[0,'end_to_end_id']=''
    b.loc[0,field]=value
    assert reconcile_bank_batch(s,b)['bank_status']=='BANK_ENTRY_NOT_FOUND'


def test_exact_reference_over_narrative(batch_and_bank):
    s,b=batch_and_bank
    other=b.copy();other['statement_line_id']='B2';other['end_to_end_id']=''
    r=reconcile_bank_batch(s,pd.concat([b,other],ignore_index=True))
    assert r['bank_match_method']=='EXACT_END_TO_END_ID'
    assert r['bank_statement_line_ids']==['B1']


def test_duplicate_bank_reference_not_summed(batch_and_bank):
    s,b=batch_and_bank
    b.loc[0,'amount_vnd']=50
    other=b.copy();other['statement_line_id']='B2'
    r=reconcile_bank_batch(s,pd.concat([b,other],ignore_index=True))
    assert r['bank_status']=='BANK_REFERENCE_AMBIGUOUS'
    assert r['bank_amount_vnd'] is None


def test_shared_bank_reference_across_batches(batch_and_bank):
    s,b=batch_and_bank
    other=s.copy();other['settlement_id']='STL-002'
    r=reconcile_all_bank_batches(pd.DataFrame([s,other]),b)
    assert r['bank_status'].eq('BANK_REFERENCE_AMBIGUOUS').all()


@pytest.fixture(scope='module')
def actual_data():
    return (dl.load_orders(),dl.load_payments(),dl.load_settlements(),
            dl.load_settlement_lines(),dl.load_bank_statement())


def test_provider_scope_for_settlement_lines(actual_data):
    o,p,s,l,b=actual_data
    order=o[o.order_id.eq('ORD-01255')].iloc[0]
    original=match_settlement_lines(order,p,l)
    extra=original.iloc[[0]].copy();extra['provider_code']='OTHER';extra['line_id']='TEST-OTHER'
    combined=pd.concat([l,extra],ignore_index=True)
    assert match_settlement_lines(order,p,combined).line_id.tolist()==original.line_id.tolist()


def test_conflicting_order_ref_prevents_bank_confirmation(actual_data):
    o,p,s,l,b=actual_data
    order=o[o.order_id.eq('ORD-01255')].iloc[0]
    original=match_settlement_lines(order,p,l)
    changed=l.copy();changed.loc[changed.line_id.eq(original.iloc[0].line_id),'channel_order_ref']='WRONG-REF'
    r=reconcile_bank_order(order,p,s,changed,b)
    assert r['settlement_link_conflict']
    assert r['bank_order_status']=='REQUIRES_REVIEW'
    assert r['bank_confirmed_net_vnd'] is None


def test_bank_principal_tolerance_zero(batch_and_bank):
    s,b=batch_and_bank;b.loc[0,'amount_vnd']=99
    assert reconcile_bank_batch(s,b)['bank_status']=='BANK_AMOUNT_SHORT'


@pytest.mark.parametrize('component', ['principal','refund','cod','cash','shipping_fee'])
def test_no_money_tolerance(component):
    r=compare_vnd(1,2,component,verified_bases=[50,50],verified_bps=100)
    assert r['effective_difference_vnd']==1 and not r['rounding_candidate']


def test_fee_tolerance_requires_proof():
    r=compare_vnd(100,101,'payment_fee')
    assert r['rounding_candidate'] and not r['rounding_verified']
    assert r['effective_difference_vnd']==1
    r=compare_vnd(1,2,'payment_fee',verified_bases=[50,50],verified_bps=100)
    assert r['rounding_verified'] and r['effective_difference_vnd']==0 and r['raw_difference_vnd']==1
    wrong=compare_vnd(1,2,'payment_fee',verified_bases=[50,50],verified_bps=200)
    assert not wrong['rounding_verified'] and wrong['effective_difference_vnd']==1


def test_batch_limit_and_vat_floor():
    r=compare_vnd(5,10,'payment_fee','batch',verified_bases=[50]*10,verified_bps=100)
    assert r['raw_difference_vnd']==5 and r['rounding_verified']
    assert not compare_vnd(5,10,'payment_fee','order',verified_bases=[50]*10,verified_bps=100)['rounding_verified']
    assert not compare_vnd(5,11,'payment_fee','batch',verified_bases=[50]*10,verified_bps=100)['rounding_candidate']
    r=compare_vnd(1,0,'vat',verified_bases=[6,6],verified_bps=1000)
    assert r['rounding_verified'] and r['raw_difference_vnd']==-1
