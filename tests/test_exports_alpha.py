import csv
import io
import json
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from database.seed import seed_demo_data
from database.connection import get_connection
from api.consent import setup, RM_USER
from api.read_api import create_app
from api.exports import _cell

M='/api/v1/merchants/'
def h(i): return {'Authorization':'Bearer '+str(i)*43}
@pytest.fixture(scope='module')
def env(tmp_path_factory):
    d=tmp_path_factory.mktemp('exports'); db=d/'state.sqlite'; p=d/'sessions.json'
    seed_demo_data(db); setup(db)
    conn=get_connection(db)
    with conn: conn.execute("INSERT INTO merchant_memberships(user_id,merchant_id,role) VALUES ('USR-001','MCH-016','ACCOUNTANT')")
    conn.close()
    expiry=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    p.write_text(json.dumps({str(i)*43:{'user_id':f'USR-{i:03d}' if i<7 else RM_USER,'expires_at':expiry} for i in range(1,8)}))
    return TestClient(create_app(db,p),raise_server_exceptions=False),db

def test_pack_requires_l2_and_scope(env):
    c,db=env; base=M+'MCH-011'; r=c.post(base+'/proposals',headers=h(4),json={'order_id':'ORD-01255'}); assert r.status_code==201,r.text
    p=r.json(); path=base+'/proposals/'+p['proposal_id']; body={'expected_version':1,'format':'json'}
    assert not p['can_export_evidence']
    assert c.post(path+'/evidence-pack',headers=h(1),json=body).status_code==403
    assert c.post(path+'/submit',headers=h(4),json={'expected_version':1}).status_code==200
    assert c.post(path+'/approvals',headers=h(4),json={'expected_version':1,'approval_level':1}).json()['status']=='PENDING_L2'
    assert c.post(path+'/evidence-pack',headers=h(4),json=body).status_code==409
    r=c.post(path+'/approvals',headers=h(5),json={'expected_version':1,'approval_level':2}); assert r.json()['can_export_evidence'],r.text
    assert c.post(path+'/evidence-pack',headers=h(4),json={**body,'expected_version':2}).status_code==409
    r=c.post(path+'/evidence-pack',headers=h(4),json=body); assert r.status_code==200,r.text
    b=r.json(); assert b['amount_vnd']==2940 and b['open_exposure_vnd']==0 and b['approval_levels']==2
    assert all(e['merchant_id']=='MCH-011' and e['order_id']=='ORD-01255' and e['source_found'] for e in b['evidence'])
    assert not any(k in r.text for k in ['buyer_display','buyer_name','customer_name','description','phone','payer_name'])
    r=c.post(path+'/evidence-pack',headers=h(4),json={**body,'format':'csv'}); assert r.status_code==200,r.text
    lines=list(csv.DictReader(io.StringIO(r.content.decode('utf-8-sig')))); assert len(lines)==len(b['evidence']); assert all(x['amount_vnd']=='2940' for x in lines)
    conn=get_connection(db)
    try: assert conn.execute("SELECT count(*) FROM audit_logs WHERE proposal_id=? AND event_type='EXPORT_EVIDENCE_PACK'",(p['proposal_id'],)).fetchone()[0]==2
    finally: conn.close()

def test_orders_cash_anchor_and_audit_idempotent(env):
    c,db=env; base=M+'MCH-016'
    assert c.post(base+'/exports/orders',headers=h(4),json={}).status_code==403
    assert c.post(base+'/exports/orders',headers=h(7),json={}).status_code==403
    for _ in range(2):
        r=c.post(base+'/exports/orders',headers=h(1),json={}); assert r.status_code==200,r.text
        rows=list(csv.DictReader(io.StringIO(r.content.decode('utf-8-sig')))); assert rows and len({x['order_id'] for x in rows})==len(rows)
        assert all(x['merchant_id']=='MCH-016' for x in rows)
        cash=[x for x in rows if x['allocation_scope']=='DAY_LEVEL_ALLOCATED_TO_ANCHOR']; assert cash
        assert all(x['kpi_excluded']=='1' and x['root_cause_code']=='CASH_DRAWER_SHORT' and x['action_type']=='' for x in cash)
        assert any(x['order_id']=='ORD-00922' and x['allocated_amount_vnd']=='80000' for x in cash)
        assert 'buyer_display' not in r.text
    conn=get_connection(db)
    try:
        assert conn.execute("SELECT count(*) FROM audit_logs WHERE merchant_id='MCH-016' AND event_type='CASH_ANCHOR_ALLOCATED'").fetchone()[0]==len(cash)
        assert conn.execute("SELECT count(*) FROM audit_logs WHERE merchant_id='MCH-016' AND event_type='EXPORT_ORDERS'").fetchone()[0]==2
    finally: conn.close()

def test_export_failure_does_not_release_data(env):
    c,db=env; conn=get_connection(db)
    with conn: conn.execute("CREATE TRIGGER test_export_fail BEFORE INSERT ON audit_logs WHEN NEW.event_type='EXPORT_ORDERS' BEGIN SELECT RAISE(ABORT,'test rollback'); END")
    conn.close()
    try:
        r=c.post(M+'MCH-011/exports/orders',headers=h(4),json={}); assert r.status_code==409 and 'error' in r.json() and 'order_id' not in r.text
    finally:
        conn=get_connection(db)
        with conn: conn.execute('DROP TRIGGER test_export_fail')
        conn.close()

def test_csv_formula_guard():
    assert _cell('=1+1')=="'=1+1" and _cell(' +SUM(1)')=="' +SUM(1)" and _cell(-922807)==-922807 and _cell(None)==''

def test_pack_blocks_unverified_and_wrong_scope():
    from api.exports import pack_data
    p=dict(status='APPROVED',action_type='CLAIM',insufficient_data=0,confidence_level='HIGH',merchant_id='MCH-X',order_id='ORD-X',amount_vnd=10,impacts_books=0,proposal_id='PRP-X',proposal_version=1)
    o=dict(insufficient_data=False,confidence_level='HIGH',approval_allowed=True,kpi_excluded=False,root_cause_code='COD_NOT_REMITTED',merchant_id='MCH-X',order_id='ORD-X',action_type='CLAIM',action_amount_vnd=10,impacts_books=False,evidence=[dict(merchant_id='MCH-X',order_id='ORD-X',source_found=True,evidence_ref='sales_orders:ORD-X')])
    refs=['sales_orders:ORD-X']
    assert pack_data(p,o,refs,1) is not None
    for modified in (dict(o,kpi_excluded=True),dict(o,root_cause_code='IN_TRANSIT'),dict(o,evidence=[dict(o['evidence'][0],source_found=False)]),dict(o,evidence=[dict(o['evidence'][0],merchant_id='MCH-Y')])):
        assert pack_data(p,modified,refs,1) is None

def test_cash_projection_rejects_wrong_amount():
    from api.exports import order_rows
    r={'merchant_id':'MCH-X','order_id':'ORD-X','root_cause_code':'CASH_DRAWER_SHORT'}
    a=dict(merchant_id='MCH-X',order_id='ORD-X',root_cause_code='CASH_DRAWER_SHORT',kpi_excluded=True,allocated_amount_vnd=10,open_exposure_vnd=10,parent_finding_id='CASH/MCH-X/2026-10-03')
    alert=dict(finding_id=a['parent_finding_id'],merchant_id='MCH-X',allocated_order_id='ORD-X',shortage_vnd=11)
    with pytest.raises(ValueError): order_rows('MCH-X',[r],dict(cash_csv_anchors=[a],cash_alerts=[alert]))
    alert['shortage_vnd']=10
    assert order_rows('MCH-X',[r],dict(cash_csv_anchors=[a],cash_alerts=[alert]))[0]['open_exposure_vnd']==10
