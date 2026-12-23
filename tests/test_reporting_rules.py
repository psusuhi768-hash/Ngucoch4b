import pandas as pd
from core.reporting_rules import business_ageing, queue_rows, queue_group, cash_views
from core.evaluate import load_evaluation_inputs, evaluate_order
import pytest

@pytest.fixture(scope='module')
def data():
    return load_evaluation_inputs()

def test_ageing():
    assert business_ageing('2026-09-15','2026-12-02') == 56
    assert business_ageing('2026-09-01','2026-09-03') == 1
    assert business_ageing('2026-12-03','2026-12-02') == 0
    assert business_ageing('2026-12-04','2026-12-06') == 0

def test_demo_ageing(data):
    assert evaluate_order('MCH-018','ORD-00047',data)['overdue_days']==56

def test_priority():
    def row(code, oid, age=0, amount=0, merchant='M', **kw):
        return dict(root_cause_code=code, order_id=oid, overdue_days=age, action_amount_vnd=amount, merchant_id=merchant, **kw)
    rows=[row('FEE_OVERCHARGE','5',90,90),row('IN_TRANSIT','6'),row('CASH_DRAWER_SHORT','7'),row('NONE','8'),row('COD_NOT_REMITTED','3',3,2),row('COD_NOT_REMITTED','2',3,2),row('DUPLICATE_CAPTURE','1'),row('COD_NOT_REMITTED','4',2,99),row('COD_NOT_REMITTED','9',100,100,insufficient_data=True),row('DUPLICATE_CAPTURE','0',merchant='OTHER')]
    assert [r['order_id'] for r in queue_rows(rows,'M')]==['1','2','3','4','5','6']
    assert queue_group(rows[-2])=='MANUAL_REVIEW_LOW_CONFIDENCE'

def test_cash_full_dataset(data):
    views=[cash_views(data['cash'],m) for m in data['cash']['merchant_id'].unique()]
    alerts=[a for v in views for a in v['alerts']]
    anchors=[a for v in views for a in v['csv_anchors']]
    assert len(alerts)==len(anchors)==15
    assert sum(a['shortage_vnd'] for a in alerts)==1022000
    assert all(a['kpi_excluded'] and not a['claim_allowed'] and not a['third_party_export_allowed'] for a in alerts)
    assert {a['finding_id'] for a in alerts}=={a['parent_finding_id'] for a in anchors}
    assert all(a['kpi_excluded'] for a in anchors)
    a=next(a for a in anchors if a['merchant_id']=='MCH-016')
    assert (a['order_id'],a['allocated_amount_vnd'])==('ORD-00922',80000)

def test_unallocated_shortage():
    rows=pd.DataFrame([dict(merchant_id='M',business_date='2026-10-01',shortage_vnd=20,cash_status='INSUFFICIENT_DATA',allocated_order_id=None)])
    v=cash_views(rows,'M')
    assert len(v['alerts'])==1 and v['alerts'][0]['manual_review_export']
    assert v['csv_anchors']==[]
    assert cash_views(rows,'OTHER')=={'alerts':[],'csv_anchors':[]}
