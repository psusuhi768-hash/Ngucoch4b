import json
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from database.seed import seed_demo_data
from database.connection import get_connection
from api.consent import setup, RM_USER, TERMS_VERSION
from api.read_api import create_app
M='/api/v1/merchants/MCH-018'
R='/api/v1/rm/merchants/MCH-018/diagnostics'
def h(i): return {'Authorization':'Bearer '+str(i)*43}
def body(**kw):
    return dict(opt_in=True,consent_purpose='REVENUE_DIAGNOSTICS',consent_text_version=TERMS_VERSION,data_scope=['VERIFIED_REVENUE'],expiry=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()) | kw
@pytest.fixture
def env(tmp_path):
    db=tmp_path/'db.sqlite'; sessions=tmp_path/'sessions.json'; seed_demo_data(db); setup(db)
    expiry=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    sessions.write_text(json.dumps({str(i)*43:{'user_id':u,'expires_at':expiry} for i,u in [(1,'USR-001'),(2,'USR-002'),(4,'USR-004'),(7,RM_USER)]}))
    return TestClient(create_app(db,sessions),raise_server_exceptions=False),db

def test_rm_no_consent_and_isolation(env):
    c,_=env
    assert c.get('/api/v1/me',headers=h(7)).json()['role']=='RM'
    r=c.get(R,params={'scope':'VERIFIED_REVENUE'},headers=h(7)); assert r.status_code==403 and r.json()['error']['code']=='CONSENT_REQUIRED'
    assert c.get(M+'/summary',headers=h(7)).status_code==403
    assert c.get(R,params={'scope':'VERIFIED_REVENUE'},headers=h(2)).status_code==403
    assert c.get(R.replace('MCH-018','MCH-016'),params={'scope':'VERIFIED_REVENUE'},headers=h(7)).status_code==403

def test_owner_only_and_scope(env):
    c,_=env
    for i in (1,4,7): assert c.post(M+'/consents',headers=h(i),json=body()).status_code==403
    for b in (body(opt_in=False),body(opt_in='true'),body(data_scope=[]),body(consent_text_version='obsolete'),body(expiry='2020-01-01T00:00:00+00:00')):
        assert c.post(M+'/consents',headers=h(2),json=b).status_code==422
    r=c.post(M+'/consents',headers=h(2),json=body()); assert r.status_code==201,r.text
    assert c.post(M+'/consents',headers=h(2),json=body()).status_code==409
    assert c.get(R,params={'scope':'CHANNEL_DIAGNOSTICS'},headers=h(7)).status_code==403

def test_valid_read_and_withdraw_audit(env):
    c,db=env
    r=c.post(M+'/consents',headers=h(2),json=body()); assert r.status_code==201,r.text
    cid=r.json()['consent_id']
    r=c.get(R,params={'scope':'VERIFIED_REVENUE'},headers=h(7)); assert r.status_code==200,r.text
    data=r.json(); assert data['summary']['total_orders']==59 and data['channels']==[] and not data['financing_eligible']
    assert 'buyer_display' not in r.text and 'order_id' not in r.text
    assert c.post(M+'/consents/'+cid+'/withdraw',headers=h(1),json={}).status_code==403
    assert c.post(M+'/consents/'+cid+'/withdraw',headers=h(2),json={}).json()['status']=='WITHDRAWN'
    assert c.get(R,params={'scope':'VERIFIED_REVENUE'},headers=h(7)).status_code==403
    r=c.get(M+'/audit',headers=h(2)); assert r.status_code==200,r.text
    assert {x['event_type'] for x in r.json()}=={'CONSENT_GRANTED','RM_DATA_ACCESSED','CONSENT_WITHDRAWN'}
    a=next(x for x in r.json() if x['event_type']=='RM_DATA_ACCESSED'); assert a['actor_id']==RM_USER and a['actor_role']=='RM' and a['consent_id']==cid
    assert c.get(M+'/audit',headers=h(7)).status_code==403

def test_expired_and_revoked_assignment(env):
    c,db=env
    con=get_connection(db)
    with con:
        con.execute('INSERT INTO merchant_consents(consent_id,merchant_id,consented_by,role,timestamp,consent_purpose,consent_text_version,data_scope,expiry) VALUES (?,?,?,?,?,?,?,?,?)',('CST-expired','MCH-018','USR-002','OWNER','2020-01-01T00:00:00+00:00','REVENUE_DIAGNOSTICS',TERMS_VERSION,'["VERIFIED_REVENUE"]','2020-01-02T00:00:00+00:00'))
    con.close()
    assert c.get(R,params={'scope':'VERIFIED_REVENUE'},headers=h(7)).status_code==403
    assert c.post(M+'/consents',headers=h(2),json=body()).status_code==201
    con=get_connection(db)
    with con: con.execute("UPDATE rm_assignments SET is_active=0 WHERE user_id=? AND merchant_id='MCH-018'",(RM_USER,))
    con.close()
    assert c.get(R,params={'scope':'VERIFIED_REVENUE'},headers=h(7)).status_code==403

def test_transaction_rollback_and_audit_scope(env):
    c,db=env
    con=get_connection(db)
    with con: con.execute("CREATE TRIGGER fail_grant BEFORE INSERT ON audit_logs WHEN NEW.event_type='CONSENT_GRANTED' BEGIN SELECT RAISE(ABORT,'test rollback'); END")
    con.close()
    assert c.post(M+'/consents',headers=h(2),json=body()).status_code==409
    assert c.get(M+'/consents',headers=h(2)).json()==[]
    assert c.get(M+'/audit',headers=h(4)).status_code==403

def test_channel_scope_and_rm_audit_failure(env):
    c,db=env
    assert c.post(M+'/consents',headers=h(2),json=body(data_scope=['CHANNEL_DIAGNOSTICS'])).status_code==201
    assert c.get(R,params={'scope':'VERIFIED_REVENUE'},headers=h(7)).status_code==403
    r=c.get(R,params={'scope':'CHANNEL_DIAGNOSTICS'},headers=h(7)); assert r.status_code==200,r.text
    assert r.json()['summary'] is None and r.json()['channels']
    assert all(x['merchant_id']=='MCH-018' for x in r.json()['channels'])
    con=get_connection(db)
    with con: con.execute("CREATE TRIGGER fail_rm BEFORE INSERT ON rm_audit_context BEGIN SELECT RAISE(ABORT,'test rollback'); END")
    con.close()
    r=c.get(R,params={'scope':'CHANNEL_DIAGNOSTICS'},headers=h(7)); assert r.status_code==409 and 'channels' not in r.json()
    assert sum(x['event_type']=='RM_DATA_ACCESSED' for x in c.get(M+'/audit',headers=h(2)).json())==1
