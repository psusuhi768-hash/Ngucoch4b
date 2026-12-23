import pytest
from core.evaluate import load_evaluation_inputs, evaluate_order

@pytest.fixture(scope='module')
def data():
    return load_evaluation_inputs()

@pytest.mark.parametrize('merchant,order,code,exposure,amount,levels', [
    ('MCH-018','ORD-00047','COD_NOT_REMITTED',418460,418460,1),
    ('MCH-011','ORD-00373','DUPLICATE_CAPTURE',-922807,931000,2),
    ('MCH-018','ORD-02186','IN_TRANSIT',0,None,0),
    ('MCH-011','ORD-01255','STALE_FEE_SCHEDULE',0,2940,2),
])
def test_demo(data,merchant,order,code,exposure,amount,levels):
    r=evaluate_order(merchant,order,data)
    assert r['root_cause_code']==code
    assert r['open_exposure_vnd']==exposure
    assert r['action_amount_vnd']==amount
    assert r['approval_levels']==levels
    assert r['approval_allowed']==(levels>0)
    assert r['evidence']


def test_wrong_merchant(data):
    with pytest.raises(ValueError,match='Order not found'):
        evaluate_order('MCH-011','ORD-00047',data)


def test_missing_bank_confirmation(data):
    altered=dict(data)
    altered['bank']=data['bank'][data['bank']['statement_line_id']!='BNK-000512']
    r=evaluate_order('MCH-011','ORD-00373',altered)
    assert r['status']=='NEEDS_REVIEW'
    assert r['open_exposure_vnd'] is None
    assert not r['approval_allowed']


@pytest.mark.parametrize('merchant,order,code,exposure,amount,levels', [
    ('MCH-001','ORD-01335','CASH_DRAWER_SHORT',10000,10000,0),
    ('MCH-001','ORD-01219','CHARGEBACK',339000,339000,2),
    ('MCH-017','ORD-00035','FEE_NOT_ACCRUED',0,4409,2),
    ('MCH-002','ORD-00114','COMMISSION_NOT_ACCRUED',0,7995,2),
    ('MCH-022','ORD-00115','SETTLEMENT_LATE',457000,457000,1),
])
def test_additional_rules(data,merchant,order,code,exposure,amount,levels):
    r=evaluate_order(merchant,order,data)
    assert r['root_cause_code']==code
    assert r['open_exposure_vnd']==exposure
    assert r['action_amount_vnd']==amount
    assert r['approval_levels']==levels
    assert r['approval_allowed']==(levels>0)
    assert len(r['findings'])==1
    if code=='CASH_DRAWER_SHORT':
        assert not r['claim_allowed']
        assert r['action_type']=='INTERNAL_CASH_REVIEW'


def test_transfer_candidate_not_confirmed(data):
    r=evaluate_order('MCH-036','ORD-00186',data)
    assert r['root_cause_code']=='TRANSFER_UNMATCHED'
    assert r['open_exposure_vnd'] is None
    assert r['insufficient_data']
    assert not r['approval_allowed']
    assert r['confidence_level']=='LOW'


def test_chargeback_overlapping_cash_blocks_approval(data):
    altered=dict(data)
    extra=data['cash'].iloc[[0]].copy()
    extra['merchant_id']='MCH-001'
    extra['allocated_order_id']='ORD-01219'
    import pandas as pd
    altered['cash']=pd.concat([data['cash'],extra],ignore_index=True)
    r=evaluate_order('MCH-001','ORD-01219',altered)
    assert r['insufficient_data']
    assert r['open_exposure_vnd'] is None
    assert not r['approval_allowed']


def test_batch_merchant_scope(data):
    from core.evaluate import evaluate_merchant
    altered=dict(data)
    altered['orders']=data['orders'][data['orders']['order_id'].isin(['ORD-01255','ORD-00047','ORD-02186'])]
    rows=evaluate_merchant('MCH-018',altered)
    assert {r['order_id'] for r in rows}=={'ORD-00047','ORD-02186'}
    assert all(r['merchant_id']=='MCH-018' for r in rows)


@pytest.mark.parametrize('merchant,order,code,exposure,amount,levels', [
    ('MCH-027','ORD-00176','CANCEL_NOT_REFUNDED',-86451,88000,1),
    ('MCH-037','ORD-00018','REFUND_NOT_SYNCED',0,236000,2),
    ('MCH-017','ORD-00060','PARTIAL_PAYMENT',41000,41000,1),
])
def test_customer_and_book_rules(data,merchant,order,code,exposure,amount,levels):
    r=evaluate_order(merchant,order,data)
    assert (r['root_cause_code'],r['open_exposure_vnd'],r['action_amount_vnd'],r['approval_levels'])==(code,exposure,amount,levels)
    assert r['approval_allowed']


def test_mapping_conflict_remains_unapproved(data):
    r=evaluate_order('MCH-015','ORD-00219',data)
    assert r['root_cause_code']=='ORDER_MAPPING_ERROR'
    assert r['open_exposure_vnd'] is None
    assert not r['approval_allowed']


@pytest.mark.parametrize('merchant,order,code,exposure,amount,levels', [
    ('MCH-040','ORD-00014','PROVIDER_HOLD',29640,29640,1),
    ('MCH-029','ORD-00036','PLATFORM_SUBSIDY_MISSING',0,40000,2),
    ('MCH-003','ORD-00270','PAYOUT_NETTING',15000,15000,1),
    ('MCH-032','ORD-00016','SHIPPING_OMITTED',25000,25000,1),
])
def test_remaining_rules(data,merchant,order,code,exposure,amount,levels):
    r=evaluate_order(merchant,order,data)
    assert (r['root_cause_code'],r['open_exposure_vnd'],r['action_amount_vnd'],r['approval_levels'])==(code,exposure,amount,levels)
    if code=='PROVIDER_HOLD':
        assert r['expected_payout_date'] is None
        assert r['internal_grace_deadline']


def test_false_success_requires_review(data):
    r=evaluate_order('MCH-018','ORD-00085',data)
    assert r['root_cause_code']=='FALSE_PAYMENT_SUCCESS'
    assert r['open_exposure_vnd'] is None
    assert not r['approval_allowed']
