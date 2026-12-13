from datetime import datetime, timezone
from uuid import uuid4
from test_governance_alpha import env,h,create,M
from database.connection import get_connection

def call(c,mid,pid,action,i,**kwargs):
    return c.post(M+mid+'/proposals/'+pid+'/'+action,headers=h(i),json={'expected_version':1,**kwargs})

def test_manual_record_owner_and_audit(env):
    c,db=env; mid='MCH-011'; r=create(c,mid,'ORD-01255',4); assert r.status_code==201,r.text
    pid=r.json()['proposal_id']; ref='EXT-'+uuid4().hex
    def record(i,reference=ref): return call(c,mid,pid,'manual-execution',i,external_ref=reference,executed_at=datetime.now(timezone.utc).isoformat())
    assert call(c,mid,pid,'confirm-owner',5).status_code==409
    assert call(c,mid,pid,'submit',4).status_code==200
    assert call(c,mid,pid,'approvals',4,approval_level=1).json()['status']=='PENDING_L2'
    assert record(5).status_code==409
    assert call(c,mid,pid,'approvals',6,approval_level=2).json()['status']=='APPROVED'
    assert call(c,mid,pid,'confirm-owner',6).status_code==403
    assert record(5).status_code==409
    r=call(c,mid,pid,'confirm-owner',5); assert r.status_code==200,r.text
    assert r.json()['owner_confirmed'] and r.json()['can_record_execution']
    assert record(5,'0901234567').status_code==422
    assert record(6).status_code==403
    r=record(5); assert r.status_code==200,r.text
    assert r.json()['status']=='EXECUTED' and r.json()['external_ref']==ref
    assert record(5).status_code==409
    conn=get_connection(db)
    try: assert conn.execute("SELECT count(*) FROM audit_logs WHERE proposal_id=? AND event_type IN ('DEFAULT_OWNER_CONFIRMED','MANUAL_EXECUTION_RECORDED')",(pid,)).fetchone()[0]==2
    finally: conn.close()

def test_manual_closure_requires_two_independent_reviewers(env):
    c,_=env; mid='MCH-011'; body={'order_id':'ORD-00373','intent':'MARK_NO_ACTION','reason':'Reviewed and no external action needed'}
    assert c.post(M+mid+'/proposals',headers=h(4),json={**body,'reason':''}).status_code==422
    r=c.post(M+mid+'/proposals',headers=h(4),json=body); assert r.status_code==201,r.text
    p=r.json(); pid=p['proposal_id']; assert p['amount_vnd']==931000 and p['approval_levels']==2
    assert call(c,mid,pid,'submit',4).status_code==200
    assert call(c,mid,pid,'approvals',4,approval_level=1).status_code==409
    assert call(c,mid,pid,'approvals',5,approval_level=1).json()['status']=='PENDING_L2'
    assert call(c,mid,pid,'approvals',5,approval_level=2).status_code==409
    assert call(c,mid,pid,'approvals',6,approval_level=2).json()['status']=='CLOSED_NO_ACTION'
    assert call(c,mid,pid,'confirm-owner',5).status_code==409

def test_in_transit_cannot_create_manual_closure(env):
    c,_=env
    assert c.post(M+'MCH-018/proposals',headers=h(1),json={'order_id':'ORD-02186','intent':'MARK_NO_ACTION','reason':'Reviewed and no external action needed'}).status_code==409
