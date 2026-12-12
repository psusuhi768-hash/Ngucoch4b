import pandas as pd
import pytest
from core.evaluate import evaluate_order, load_evaluation_inputs
from core.evidence import build_evidence

@pytest.fixture(scope='module')
def data():
    return load_evaluation_inputs()


def test_evidence_enrichment(data):
    r = evaluate_order('MCH-011','ORD-01255',data)
    keys = [(e['source_table'],e['record_id']) for e in r['evidence']]
    assert len(keys)==len(set(keys))
    assert all(e['source_found'] for e in r['evidence'])
    banks=[e for e in r['evidence'] if e['source_table']=='bank_statement']
    assert banks and all('booking_date' in e['source_values'] and isinstance(e['source_values']['amount_vnd'],int) for e in banks)
    assert any(e['source_table']=='settlements' for e in r['evidence'])
    assert r['queue_group']=='G3' and r['default_owner']=='merchant_finance'
    assert r['approval_levels']==2


def test_allowlist_and_cross_merchant():
    rows=pd.DataFrame([{'merchant_id':'M1','payment_id':'P1','amount_vnd':100,'completed_at':'2026-09-01','buyer_name':'Raw Buyer','description':'Raw note','account_no':'012345'}, {'merchant_id':'M2','payment_id':'P2','amount_vnd':900}])
    out=build_evidence([{'source_table':'payments','record_id':'P1','facts':{'buyer_name':'Raw Buyer','amount_vnd':100}}, {'source_table':'payments','record_id':'P2'}],{'payments':rows},'M1','O1')
    assert out[0]['source_found'] and out[0]['source_values']['amount_vnd']==100
    assert 'Raw' not in str(out) and '012345' not in str(out)
    assert not out[1]['source_found'] and 'source_values' not in out[1]


def test_missing_source_blocks_action(data):
    altered=dict(data)
    altered['journal']=data['journal'].iloc[:0]
    # Reconciliation result still cites original journal IDs, but source rows are gone.
    r=evaluate_order('MCH-011','ORD-01255',altered)
    assert r['insufficient_data'] and r['confidence_level']=='LOW'
    assert not r['approval_allowed'] and r['action_type'] is None and r['open_exposure_vnd'] is None
    assert r['missing_or_ambiguous_evidence']


def test_cash_not_actionable(data):
    r=evaluate_order('MCH-001','ORD-01335',data)
    assert r['kpi_excluded'] and r['queue_group']=='INTERNAL_CASH_ALERT'
    assert not r['approval_allowed'] and not r['third_party_export_allowed'] and not r['claim_allowed']
    assert r['open_exposure_vnd']==10000 # technical CSV anchor only
    assert r['default_owner']=='store_ops'


def test_overlap_is_non_additive(data):
    altered=dict(data)
    extra=data['cash'].iloc[[0]].copy()
    extra['merchant_id']='MCH-001'; extra['allocated_order_id']='ORD-01219'
    altered['cash']=pd.concat([data['cash'],extra],ignore_index=True)
    r=evaluate_order('MCH-001','ORD-01219',altered)
    assert len(r['secondary_signals'])==2
    assert r['exposure_aggregation']=='UNRESOLVED'
    assert r['open_exposure_vnd'] is None and not r['approval_allowed']
    assert all(s['open_exposure_vnd'] is None for s in r['secondary_signals'])
    assert r['queue_group']=='MANUAL_REVIEW_LOW_CONFIDENCE'
