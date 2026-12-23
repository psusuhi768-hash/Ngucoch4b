import json
from datetime import datetime,timedelta,timezone
import pytest
from fastapi.testclient import TestClient
from database.seed import seed_demo_data
from database.connection import get_connection
from api.governance import setup
from api.read_api import create_app

M='/api/v1/merchants/'
@pytest.fixture(scope='module')
def env(tmp_path_factory):
    d=tmp_path_factory.mktemp('governance'); db=d/'state.sqlite'; p=d/'sessions.json'
    seed_demo_data(db); setup(db)
    expiry=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    p.write_text(json.dumps({str(i)*43:{'user_id':f'USR-{i:03d}','expires_at':expiry} for i in range(1,7)}))
    return TestClient(create_app(db,p),raise_server_exceptions=False),db

def h(i): return {'Authorization':'Bearer '+str(i)*43}
def create(c,mid,oid,i): return c.post(M+mid+'/proposals',headers=h(i),json={'order_id':oid})
def event(c,mid,pid,event,i,**body): return c.post(M+mid+'/proposals/'+pid+'/'+event,headers=h(i),json={'expected_version':1,**body})

def test_l2_identity_and_audit(env):
    c,db=env; mid='MCH-011'; r=create(c,mid,'ORD-01255',4); assert r.status_code==201,r.text
    p=r.json(); pid=p['proposal_id']; assert p['amount_vnd']==2940 and p['approval_levels']==2
    assert create(c,mid,'ORD-01255',4).status_code==409
    assert event(c,mid,pid,'submit',4).json()['status']=='PENDING_L1'
    assert event(c,mid,pid,'approvals',5,approval_level=2).status_code==409
    assert event(c,mid,pid,'approvals',5,approval_level=1).json()['status']=='PENDING_L2'
    assert event(c,mid,pid,'approvals',5,approval_level=2).status_code==409
    conn=get_connection(db)
    with conn: conn.execute("UPDATE demo_verified_identities SET identity_id='DEMO-IDENTITY-USR-005' WHERE user_id='USR-006'")
    conn.close()
    assert event(c,mid,pid,'approvals',6,approval_level=2).status_code==409
    conn=get_connection(db)
    with conn: conn.execute("UPDATE demo_verified_identities SET identity_id='DEMO-IDENTITY-USR-006' WHERE user_id='USR-006'")
    conn.close()
    r=event(c,mid,pid,'approvals',6,approval_level=2); assert r.status_code==200,r.text
    assert r.json()['status']=='APPROVED' and not r.json()['can_record_execution']
    conn=get_connection(db)
    assert conn.execute('SELECT count(*) FROM audit_logs WHERE proposal_id=?',(pid,)).fetchone()[0]==4
    x=conn.execute('SELECT c.* FROM approval_audit_context c JOIN audit_logs a USING(audit_id) WHERE a.proposal_id=? AND a.event_type=?',(pid,'PROPOSAL_APPROVED_L2')).fetchone()
    assert x['approver_1_identity_id']!=x['approver_2_identity_id']; conn.close()

def test_l1_only_and_scope(env):
    c,_=env; mid='MCH-018'; r=create(c,mid,'ORD-00047',1); assert r.status_code==201,r.text
    pid=r.json()['proposal_id']; assert r.json()['approval_levels']==1
    assert event(c,mid,pid,'submit',4).status_code==403
    assert c.get(M+'MCH-011/proposals/'+pid,headers=h(4)).status_code==404
    assert event(c,mid,pid,'submit',1).json()['status']=='PENDING_L1'
    assert event(c,mid,pid,'approvals',1,approval_level=1).json()['status']=='APPROVED'

def test_in_transit_block(env):
    c,_=env; assert create(c,'MCH-018','ORD-02186',1).status_code==409

def test_client_cannot_inject_amount(env):
    c,_=env; r=c.post(M+'MCH-011/proposals',headers=h(4),json={'order_id':'ORD-00373','amount_vnd':1}); assert r.status_code==422

def test_duplicate_capture_l2(env):
    c,_=env; r=create(c,'MCH-011','ORD-00373',4); assert r.status_code==201,r.text
    assert r.json()['amount_vnd']==931000 and r.json()['approval_levels']==2

def test_no_execution(env):
    c,_=env; assert c.post(M+'MCH-018/execute-refund',headers=h(1),json={}).status_code==404

def test_version_conflict(env):
    c,_=env; p=next(x for x in c.get(M+'MCH-011/proposals',headers=h(4)).json() if x['order_id']=='ORD-00373')
    r=c.post(M+'MCH-011/proposals/'+p['proposal_id']+'/submit',headers=h(4),json={'expected_version':99})
    assert r.status_code==409 and r.json()['error']['code']=='VERSION_CONFLICT'

def test_audit_failure_rolls_back(env):
    c,db=env; mid='MCH-011'; p=next(x for x in c.get(M+mid+'/proposals',headers=h(4)).json() if x['order_id']=='ORD-00373'); pid=p['proposal_id']
    conn=get_connection(db)
    with conn: conn.execute("CREATE TRIGGER test_audit_failure BEFORE INSERT ON audit_logs BEGIN SELECT RAISE(ABORT,'test rollback'); END")
    conn.close()
    try:
        assert event(c,mid,pid,'submit',4).status_code==409
        assert c.get(M+mid+'/proposals/'+pid,headers=h(4)).json()['status']=='PROPOSED'
    finally:
        conn=get_connection(db)
        with conn: conn.execute('DROP TRIGGER test_audit_failure')
        conn.close()

def test_unenrolled_identity_denied(env):
    c,db=env; conn=get_connection(db)
    with conn: conn.execute("DELETE FROM demo_verified_identities WHERE user_id='USR-003'")
    conn.close()
    try: assert c.get(M+'MCH-018/proposals',headers=h(3)).status_code==403
    finally:
        conn=get_connection(db)
        with conn: conn.execute("INSERT INTO demo_verified_identities VALUES ('USR-003','DEMO-IDENTITY-USR-003')")
        conn.close()
