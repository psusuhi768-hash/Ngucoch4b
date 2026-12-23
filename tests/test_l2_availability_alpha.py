"""Synthetic router and SQLite tests for US-06; not browser or full HTTP auth UAT."""
from copy import deepcopy
from datetime import datetime, timezone
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from database.seed import seed_demo_data
from database.connection import get_connection
from api.governance import setup, register
from api.read_api import APIError, fail

MID, OID = 'MCH-018', 'ORD-L2-TEST'
URL = '/api/v1/merchants/' + MID + '/proposals'

@pytest.fixture
def env(tmp_path):
    db = tmp_path / 'state.sqlite'
    seed_demo_data(db)
    setup(db)
    row = dict(merchant_id=MID, order_id=OID, status='BOOK_MISMATCH',
               root_cause_code='STALE_FEE_SCHEDULE', action_type='JOURNAL_CORRECTION',
               action_amount_vnd=2940, approval_allowed=True, insufficient_data=False,
               kpi_excluded=False, confidence_level='HIGH', impacts_books=True,
               is_customer_money=False, default_owner='merchant_finance', open_exposure_vnd=0,
               evidence=[dict(merchant_id=MID, order_id=OID, source_found=True,
                              source_table='gl_journal', record_id='JNL-TEST',
                              evidence_ref='gl_journal:JNL-TEST')])
    app = FastAPI()
    @app.exception_handler(APIError)
    async def error(request, exc):
        return JSONResponse(status_code=exc.status, content={'error': {'code': exc.code}})
    # Inject actor identity for router tests; real session authentication is tested separately.
    def actor(request: Request):
        return {'user_id': request.headers['x-test-user']}
    def scoped(merchant_id: str):
        return merchant_id
    def detail(mid, oid):
        return deepcopy(row)
    register(app, db, actor, scoped, detail, fail, '/api/v1/merchants')
    with TestClient(app) as client:
        yield client, db

def h(user):
    return {'x-test-user': user}

def post(c, path, user, body, status=200):
    r = c.post(path, headers=h(user), json=body)
    assert r.status_code == status, r.text
    return r.json()

def view(c, path, user='USR-001'):
    r = c.get(path, headers=h(user))
    assert r.status_code == 200, r.text
    return r.json()

def fields(p, count, display):
    assert p['eligible_l2_checker_count'] == count
    assert p['l2_checker_available'] is (None if count is None else count > 0)
    assert p['display_status'] == display
    assert 'identity_id' not in p
    assert all('identity_id' not in a for a in p['approvals'])

def mutate(db, sql, params=()):
    c = get_connection(db)
    try:
        with c:
            c.execute(sql, params)
    finally:
        c.close()

def pending(c, maker='USR-001', reviewer='USR-002', revise=False):
    p = post(c, URL, maker, {'order_id': OID}, 201)
    path = URL + '/' + p['proposal_id']
    fields(p, None, 'PROPOSED')
    if revise:
        p = post(c, path+'/revise', maker, {'expected_version':1,'reason':'Rechecked source evidence'})
    version = p['proposal_version']
    fields(post(c, path+'/submit', maker, {'expected_version':version}), None, 'PENDING_L1')
    p = post(c, path+'/approvals', reviewer, {'expected_version':version,'approval_level':1})
    assert p['status']=='PENDING_L2'
    return path, version, p

def test_availability_is_not_current_actor_permission(env):
    c,_=env; path,_,p=pending(c)
    fields(p,1,'PENDING_L2')
    for user, allowed in [('USR-001',False),('USR-002',False),('USR-003',True)]:
        r=view(c,path,user); fields(r,1,'PENDING_L2'); assert r['can_approve_l2'] is allowed
    listing=view(c,URL)
    fields(listing[0],1,'PENDING_L2')

def test_no_checker_blocks_write_and_exports(env):
    c,db=env; path,v,_=pending(c)
    mutate(db,"UPDATE demo_verified_identities SET identity_id='DEMO-IDENTITY-USR-002' WHERE user_id='USR-003'")
    p=view(c,path); fields(p,0,'PENDING_SECOND_APPROVER'); assert p['status']=='PENDING_L2'
    assert not p['can_approve_l2'] and not p['can_export_evidence'] and not p['can_record_execution']
    post(c,path+'/approvals','USR-003',{'expected_version':v,'approval_level':2},409)
    post(c,path+'/evidence-pack','USR-002',{'expected_version':v,'format':'json'},409)
    post(c,path+'/manual-execution','USR-002',{'expected_version':v,'external_ref':'EXT-'+'a'*32,'executed_at':datetime.now(timezone.utc).isoformat()},409)
    assert view(c,path)['status']=='PENDING_L2'

def test_restored_checker_can_approve(env):
    c,db=env; path,v,_=pending(c)
    mutate(db,"UPDATE merchant_memberships SET is_active=0 WHERE user_id='USR-003' AND merchant_id='MCH-018'")
    fields(view(c,path),0,'PENDING_SECOND_APPROVER')
    mutate(db,"UPDATE merchant_memberships SET is_active=1 WHERE user_id='USR-003' AND merchant_id='MCH-018'")
    fields(view(c,path),1,'PENDING_L2')
    p=post(c,path+'/approvals','USR-003',{'expected_version':v,'approval_level':2})
    fields(p,None,'APPROVED')

@pytest.mark.parametrize('sql',[
    "UPDATE users SET is_active=0 WHERE user_id='USR-003'",
    "UPDATE merchant_memberships SET role='ACCOUNTANT' WHERE user_id='USR-003' AND merchant_id='MCH-018'",
    "DELETE FROM demo_verified_identities WHERE user_id='USR-003'",
    "UPDATE demo_verified_identities SET identity_id='' WHERE user_id='USR-003'",
])
def test_ineligible_owner_excluded(env,sql):
    c,db=env; path,_,_=pending(c)
    mutate(db,sql)
    fields(view(c,path),0,'PENDING_SECOND_APPROVER')

def test_deduplicate_identity_and_exclude_other_merchants(env):
    c,db=env; path,_,_=pending(c)
    mutate(db,"INSERT INTO users(user_id,username,display_name) VALUES ('USR-007','alias','Alias owner')")
    mutate(db,"INSERT INTO merchant_memberships(user_id,merchant_id,role) VALUES ('USR-007','MCH-018','OWNER')")
    mutate(db,"INSERT INTO demo_verified_identities VALUES ('USR-007','DEMO-IDENTITY-USR-003')")
    fields(view(c,path),1,'PENDING_L2')
    mutate(db,"UPDATE demo_verified_identities SET identity_id='DEMO-IDENTITY-USR-007' WHERE user_id='USR-007'")
    fields(view(c,path),2,'PENDING_L2')

def test_manual_author_cannot_be_checker(env):
    c,db=env; path,v,p=pending(c,maker='USR-003',reviewer='USR-002',revise=True)
    assert v==2
    fields(p,0,'PENDING_SECOND_APPROVER')
    post(c,path+'/approvals','USR-003',{'expected_version':v,'approval_level':2},409)

def test_return_for_revision_resets_availability(env):
    c,_=env; path,v,_=pending(c)
    p=post(c,path+'/return-for-revision','USR-003',{'expected_version':v,'reason':'Additional review required'})
    fields(p,None,'PROPOSED')
    assert p['proposal_version']==v+1 and p['approvals']==[]
