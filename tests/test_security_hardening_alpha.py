"""Phase 11.1 security regressions using synthetic secrets and demo data."""
import json
import logging
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from database.seed import seed_demo_data
from api.read_api import create_app, evidence_view
from core.evidence import _value
TOKEN='A'*43
PATH='/api/v1/merchants/MCH-011/orders/ORD-01255'
@pytest.fixture
def env(tmp_path):
    db=tmp_path/'state.sqlite'; sessions=tmp_path/'sessions.json'
    seed_demo_data(db)
    expiry=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
    sessions.write_text(json.dumps({TOKEN:{'user_id':'USR-004','expires_at':expiry}}))
    return db,sessions

def auth(): return {'Authorization':'Bearer '+TOKEN}

@pytest.mark.parametrize('content', ['[]','null','{"'+TOKEN+'": []}','{"'+TOKEN+'": {"user_id": []}}','invalid-json'])
def test_malformed_session_fails_closed(env,content):
    db,p=env; p.write_text(content)
    with TestClient(create_app(db,p)) as c:
        r=c.get('/api/v1/me',headers=auth())
        assert r.status_code==401 and r.json()['error']['code']=='UNAUTHENTICATED'
        assert r.headers['cache-control']=='no-store'

def test_duplicate_authorization_rejected(env):
    db,p=env
    with TestClient(create_app(db,p)) as c:
        assert c.get('/api/v1/me',headers=[('Authorization','Bearer '+TOKEN),('Authorization','Bearer '+TOKEN)]).status_code==401

def test_unexpected_error_sanitized(env,caplog):
    db,p=env; marker='SYNTHETIC_PRIVATE_EXCEPTION_VALUE'
    def broken(): raise RuntimeError(marker)
    with TestClient(create_app(db,p,merchants_loader=broken),raise_server_exceptions=True) as c:
        with caplog.at_level(logging.ERROR,logger='niche.security'):
            r=c.get('/api/v1/me',headers=auth())
    assert r.status_code==500 and r.json()['error']['code']=='INTERNAL_ERROR'
    assert marker not in r.text and marker not in caplog.text
    assert TOKEN not in r.text and TOKEN not in caplog.text
    assert r.json()['error']['request_id'] in caplog.text
    assert r.headers['cache-control']=='no-store'

def test_typed_projection_rejects_bad_values():
    assert _value('amount_vnd',True) is None
    assert _value('amount_vnd','123-456') is None
    assert _value('amount_vnd','9'*5000) is None
    assert _value('amount_vnd',['123','456']) is None
    assert _value('allocation_only','false') is None
    assert _value('allocation_only',False) is False
    assert _value('booking_date',1234) is None
    assert _value('account_code','SYNTHETIC_PRIVATE_ACCOUNT') is None
    assert _value('account_code','131')=='131'
    assert _value('amount_vnd','-11025')==-11025

def test_evidence_projection_drops_raw_memo_and_unknown_code():
    e={'source_table':'gl_journal','record_id':'JNL-TEST','source_found':True,'source_record_count':2,
       'source_lines':[{'account_code':'131','debit_vnd':100,'memo':'SYNTHETIC PRIVATE TEXT'},
                       {'account_code':'SYNTHETIC PRIVATE CODE','credit_vnd':100}]}
    out=evidence_view(e)
    assert out['source_lines'][0]['account_code']=='131'
    assert out['source_lines'][1]['account_code'] is None
    assert 'SYNTHETIC' not in json.dumps(out)

def test_demo_gl_account_codes(env):
    db,p=env
    with TestClient(create_app(db,p)) as c:
        r=c.get(PATH,headers=auth()); assert r.status_code==200,r.text
        o=r.json(); ev=c.get(PATH+'/evidence',headers=auth()).json()
        gl=next(e for e in ev if e['source_table']=='gl_journal' and e['record_id']=='JNL-01255')
        assert gl['merchant_id']=='MCH-011' and gl['order_id']=='ORD-01255'
        assert all(line['account_code'] for line in gl['source_lines'])
        assert all('memo' not in line for line in gl['source_lines'])
        assert o['action_amount_vnd']==2940 and o['approval_levels']==2
        assert o['evidence']==ev
