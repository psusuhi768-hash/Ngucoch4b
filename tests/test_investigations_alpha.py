import json
import sqlite3
from datetime import datetime,timedelta,timezone
import pytest
from fastapi.testclient import TestClient
from database.seed import seed_demo_data
from database.connection import get_connection
from api.consent import setup
from api.read_api import create_app
from api.investigations import derive,refs_for

BASE='/api/v1/merchants/'
def h(i): return {'Authorization':'Bearer '+str(i)*43}
def path(mid,oid): return BASE+mid+'/orders/'+oid+'/investigations'

@pytest.fixture(scope='module')
def env(tmp_path_factory):
    d=tmp_path_factory.mktemp('investigations'); db=d/'state.sqlite'; session=d/'sessions.json'
    seed_demo_data(db); setup(db)
    expiry=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    users={1:'USR-001',2:'USR-002',4:'USR-004',5:'USR-005',7:'USR-RM-001'}
    session.write_text(json.dumps({str(i)*43:{'user_id':u,'expires_at':expiry} for i,u in users.items()}))
    with TestClient(create_app(db,session),raise_server_exceptions=False) as c: yield c,db

@pytest.mark.parametrize('mid,oid,i,action,amount,exposure,allowed',[
    ('MCH-018','ORD-00047',1,'CLAIM',418460,418460,True),
    ('MCH-011','ORD-00373',4,'REFUND',931000,-922807,True),
    ('MCH-018','ORD-02186',1,'NO_ACTION_WAIT',None,0,False),
    ('MCH-011','ORD-01255',4,'JOURNAL_CORRECTION',2940,0,True),
])
def test_demo_records(env,mid,oid,i,action,amount,exposure,allowed):
    c,db=env; url=path(mid,oid)
    r=c.post(url,headers=h(i),json={'action_type':action,'action_amount_vnd':amount}); assert r.status_code==201,r.text
    inv=r.json(); assert inv['action_type']==action and inv['action_amount_vnd']==amount
    assert inv['open_exposure_vnd']==exposure and inv['approval_allowed'] is allowed
    assert inv['validation_status']=='FALLBACK' and inv['model_version']=='NONE'
    assert inv['cited_ids']; assert 'buyer_display' not in inv and 'prompt' not in inv
    assert c.get(url+'/'+inv['investigation_id'],headers=h(i)).json()==inv
    assert inv in c.get(url,headers=h(i)).json()
    assert c.get(url+'/'+inv['investigation_id'],headers=h(7)).status_code==403
    conn=get_connection(db)
    try: assert conn.execute('SELECT count(*) FROM audit_logs WHERE entity_id=? AND event_type=?',(inv['investigation_id'],'INVESTIGATION_RECORDED')).fetchone()[0]==1
    finally: conn.close()

def test_forgery_and_pii_rejected(env):
    c,db=env; url=path('MCH-018','ORD-00047'); conn=get_connection(db)
    try:
        before=conn.execute('SELECT count(*) FROM investigations').fetchone()[0]
        for body in [{'action_amount_vnd':1},{'action_amount_vnd':True},{'action_type':'REFUND'}, {'cited_ids':['payments:fake']}, {'summary':'SYNTHETIC PII 0901234567'},{'prompt_version':'fake'},{'validation_status':'VALIDATED'}, {'merchant_id':'MCH-011'}]:
            r=c.post(url,headers=h(1),json=body); assert r.status_code==422,r.text; assert '0901234567' not in r.text
        assert conn.execute('SELECT count(*) FROM investigations').fetchone()[0]==before
    finally: conn.close()

def test_scope_and_rbac(env):
    c,_=env; url=path('MCH-018','ORD-00047')
    for i in (4,7):
        assert c.get(url,headers=h(i)).status_code==403
        assert c.post(url,headers=h(i),json={}).status_code==403
    assert c.post(url,json={}).status_code==401
    assert c.post(path('MCH-018','ORD-00373'),headers=h(1),json={}).status_code==404
    r=c.post(url,headers=h(2),json={}); assert r.status_code==201,r.text
    assert c.get(path('MCH-018','ORD-02186')+'/'+r.json()['investigation_id'],headers=h(1)).status_code==404

def test_missing_citations_no_draft(env):
    c,_=env; url=path('MCH-018','ORD-00047')
    r=c.post(url,headers=h(1),json={'cited_ids':[]}); assert r.status_code==201,r.text
    inv=r.json(); assert inv['approval_allowed'] is False and 'VERIFIED_EVIDENCE_REQUIRED' in inv['missing_information']
    r=c.post(BASE+'MCH-018/proposals',headers=h(1),json={'order_id':'ORD-00047','investigation_id':inv['investigation_id']}); assert r.status_code==409,r.text

def test_partial_citations_require_review(env):
    c,_=env; url=path('MCH-018','ORD-00047')
    all_refs=c.post(url,headers=h(1),json={}).json()['cited_ids']
    r=c.post(url,headers=h(1),json={'cited_ids':all_refs[:1]}); assert r.status_code==201,r.text
    assert r.json()['approval_allowed'] is False and 'FULL_EVIDENCE_REQUIRED' in r.json()['missing_information']

def test_link_and_audit(env):
    c,_=env; url=path('MCH-011','ORD-01255')
    inv=c.post(url,headers=h(4),json={}).json(); iid=inv['investigation_id']
    assert c.post(BASE+'MCH-011/proposals',headers=h(4),json={'order_id':'ORD-00373','investigation_id':iid}).status_code==404
    r=c.post(BASE+'MCH-011/proposals',headers=h(4),json={'order_id':'ORD-01255','investigation_id':iid}); assert r.status_code==201,r.text
    p=r.json(); assert p['investigation_id']==iid and p['status']=='PROPOSED' and p['approval_levels']==2
    audit=c.get(BASE+'MCH-011/audit',headers=h(5)); assert audit.status_code==200,audit.text
    events=[x for x in audit.json() if x.get('investigation_id')==iid]
    assert {x['event_type'] for x in events}=={'INVESTIGATION_RECORDED','PROPOSAL_CREATED'}
    assert all(x['model_version']=='NONE' for x in events)
    r=c.post(BASE+'MCH-011/proposals/'+p['proposal_id']+'/revise',headers=h(4),json={'expected_version':1,'reason':'Rechecked source evidence'})
    assert r.status_code==200,r.text; assert r.json()['proposal_version']==2 and r.json()['investigation_id'] is None

def test_atomic_rollback_and_immutable(env):
    c,db=env; url=path('MCH-018','ORD-00047'); conn=get_connection(db)
    try:
        with conn:
            before=conn.execute('SELECT count(*) FROM investigations').fetchone()[0]
            conn.execute("CREATE TRIGGER test_investigation_audit_fail BEFORE INSERT ON audit_logs BEGIN SELECT RAISE(ABORT,'test rollback'); END")
        try: assert c.post(url,headers=h(1),json={}).status_code==409
        finally:
            with conn: conn.execute('DROP TRIGGER test_investigation_audit_fail')
        assert conn.execute('SELECT count(*) FROM investigations').fetchone()[0]==before
        for query in ('UPDATE investigations SET payload_json=\'{}\'', 'DELETE FROM investigations', 'INSERT OR REPLACE INTO investigations SELECT * FROM investigations'):
            with pytest.raises(sqlite3.IntegrityError),conn: conn.execute(query)
    finally: conn.close()

def test_inconsistent_status_fail_closed():
    row={'merchant_id':'MCH-018','order_id':'ORD-X','status':'IN_TRANSIT','root_cause_code':'COD_NOT_REMITTED','action_type':'CLAIM','action_amount_vnd':1,'confidence_level':'HIGH','approval_allowed':True,'insufficient_data':False,'evidence':[{'merchant_id':'MCH-018','order_id':'ORD-X','source_found':True,'source_table':'payments','record_id':'P','evidence_ref':'payments:P'},{'merchant_id':'MCH-011','order_id':'ORD-X','source_found':True,'source_table':'payments','record_id':'Q','evidence_ref':'payments:Q'}]}
    assert refs_for(row)==['payments:P']
    assert derive(row,refs_for(row))['approval_allowed'] is False
