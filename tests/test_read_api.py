import json
from datetime import datetime,timedelta,timezone
import pytest
from fastapi.testclient import TestClient
from database.seed import seed_demo_data
from database.connection import get_connection
from api.read_api import create_app

T18='A'*43; T11='B'*43; EXPIRED='C'*43
M='/api/v1/merchants/'
@pytest.fixture(scope='module')
def env(tmp_path_factory):
    d=tmp_path_factory.mktemp('read_api'); db=d/'state.sqlite'; path=d/'sessions.json'
    seed_demo_data(db)
    now=datetime.now(timezone.utc)
    path.write_text(json.dumps({T18:{'user_id':'USR-001','expires_at':(now+timedelta(days=1)).isoformat()},T11:{'user_id':'USR-004','expires_at':(now+timedelta(days=1)).isoformat()},EXPIRED:{'user_id':'USR-001','expires_at':(now-timedelta(days=1)).isoformat()}}))
    return TestClient(create_app(db,path),raise_server_exceptions=False),db

def h(token=T18): return {'Authorization':'Bearer '+token}

def test_health(env): assert env[0].get('/health').json()['contract_version']=='2.0'
@pytest.mark.parametrize('headers',[{},h('bad'),h(EXPIRED),{'X-User-ID':'USR-001'}])
def test_auth_required(env,headers):
    r=env[0].get(M+'MCH-018/summary',headers=headers)
    assert r.status_code==401 and r.json()['error']['code']=='UNAUTHENTICATED'
@pytest.mark.parametrize('suffix',['summary','channels','orders','exceptions','watchlist','manual-review','cash-alerts','orders/ORD-00373','orders/ORD-00373/evidence'])
def test_cross_scope(env,suffix):
    r=env[0].get(M+'MCH-011/'+suffix,headers=h())
    assert r.status_code==403 and r.json()['error']['code']=='FORBIDDEN'

def test_tampered_scope(env): assert env[0].get(M+'MCH-018/summary?merchant_id=MCH-011',headers=h()).status_code==403

def test_me_and_memberships(env):
    r=env[0].get('/api/v1/me',headers=h()).json(); assert r['user_id']=='USR-001'
    assert {m['merchant_id'] for m in r['merchants']}=={'MCH-018'}
    assert env[0].get(M.rstrip('/'),headers=h(T11)).json()[0]['merchant_id']=='MCH-011'

def test_demo_018(env):
    c=env[0]; p=M+'MCH-018'; r=c.get(p+'/summary',headers=h()); assert r.status_code==200,r.text
    assert r.json()['total_orders']==59 and r.json()['positive_exposure_vnd']==1590890
    a=c.get(p+'/orders/ORD-00047',headers=h()).json(); assert a['action_type']=='CLAIM' and a['open_exposure_vnd']==418460 and a['overdue_days']==56
    b=c.get(p+'/orders/ORD-02186',headers=h()).json(); assert b['action_type']=='NO_ACTION_WAIT' and b['approval_allowed'] is False and b['approval_levels']==0
    assert c.get(p+'/orders/ORD-00373',headers=h()).status_code==404
    assert all(x['merchant_id']=='MCH-018' for x in c.get(p+'/channels',headers=h()).json())
    assert all(x['queue_group']=='G4' for x in c.get(p+'/watchlist',headers=h()).json())

def test_demo_011(env):
    c=env[0]; p=M+'MCH-011'; r=c.get(p+'/summary',headers=h(T11)); assert r.status_code==200,r.text
    assert r.json()['total_orders']==59 and r.json()['negative_exposure_vnd']==-1720047
    a=c.get(p+'/orders/ORD-00373',headers=h(T11)).json(); assert a['action_type']=='REFUND' and a['action_amount_vnd']==931000 and a['approval_levels']==2
    b=c.get(p+'/orders/ORD-01255',headers=h(T11)).json(); assert b['action_type']=='JOURNAL_CORRECTION' and b['action_amount_vnd']==2940 and b['approval_levels']==2
    assert b['buyer_display'] is None or set(b['buyer_display'])=={'name','phone','city'}
    ev=c.get(p+'/orders/ORD-01255/evidence',headers=h(T11)).json(); assert ev and all(e['evidence_ref']==e['source_table']+':'+e['record_id'] for e in ev)
    assert not any(k in json.dumps(ev) for k in ['customer_name','payer_name','description','customer_phone'])
    assert c.get(p+'/orders',headers=h()).status_code==403

def test_revoked_membership(env):
    c,db=env; conn=get_connection(db)
    with conn: conn.execute("UPDATE merchant_memberships SET is_active=0 WHERE user_id='USR-001'")
    conn.close()
    try: assert c.get(M+'MCH-018/summary',headers=h()).status_code==403
    finally:
        conn=get_connection(db)
        with conn: conn.execute("UPDATE merchant_memberships SET is_active=1 WHERE user_id='USR-001'")
        conn.close()

def test_no_write_or_execution(env):
    assert env[0].post(M+'MCH-018/execute-refund',headers=h(),json={}).status_code==404
