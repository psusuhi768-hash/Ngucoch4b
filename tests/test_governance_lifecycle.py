from test_governance_alpha import env,h,create,M
from database.connection import get_connection

def call(c,mid,pid,action,i,version=1,**kwargs):
    return c.post(M+mid+'/proposals/'+pid+'/'+action,headers=h(i),json={'expected_version':version,**kwargs})

def test_return_revision_and_independent_approvals(env):
    c,db=env; mid='MCH-011'; p=create(c,mid,'ORD-01255',4).json(); pid=p['proposal_id']
    assert call(c,mid,pid,'submit',4).status_code==200
    assert call(c,mid,pid,'approvals',4,approval_level=1).json()['status']=='PENDING_L2'
    assert call(c,mid,pid,'return-for-revision',4,reason='Additional review required').status_code==409
    r=call(c,mid,pid,'return-for-revision',5,reason='Additional review required'); assert r.status_code==200,r.text
    assert r.json()['proposal_version']==2 and r.json()['approvals']==[]
    assert call(c,mid,pid,'submit',4).status_code==409
    r=call(c,mid,pid,'revise',4,2,reason='Rechecked source evidence'); assert r.status_code==200,r.text
    assert r.json()['proposal_version']==3 and r.json()['amount_vnd']==2940
    assert call(c,mid,pid,'submit',4,3).status_code==200
    assert call(c,mid,pid,'approvals',4,3,approval_level=1).status_code==409
    assert call(c,mid,pid,'approvals',5,3,approval_level=1).json()['status']=='PENDING_L2'
    assert call(c,mid,pid,'approvals',6,3,approval_level=2).json()['status']=='APPROVED'
    conn=get_connection(db)
    try:
        assert conn.execute('SELECT count(*) FROM proposal_approvals WHERE proposal_id=?',(pid,)).fetchone()[0]==3
        assert conn.execute("SELECT reason FROM audit_logs WHERE proposal_id=? AND event_type='PROPOSAL_RETURNED'",(pid,)).fetchone()[0]=='Additional review required'
    finally: conn.close()

def test_reject_reason_and_scope(env):
    c,_=env; mid='MCH-018'; p=create(c,mid,'ORD-00047',1).json(); pid=p['proposal_id']
    assert call(c,mid,pid,'submit',1).status_code==200
    assert call(c,mid,pid,'reject',1,reason='').status_code==422
    assert call(c,mid,pid,'reject',4,reason='Incorrect proposed action').status_code==403
    r=call(c,mid,pid,'reject',2,reason='Incorrect proposed action'); assert r.status_code==200,r.text
    assert r.json()['status']=='REJECTED'
    assert call(c,mid,pid,'approvals',2,approval_level=1).status_code==409
