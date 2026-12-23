"""Phase 11.2: synthetic contradictory projections must not authorize proposals."""
from copy import deepcopy
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from database.seed import seed_demo_data
from database.connection import get_connection
from api.governance import setup, register, proposal_evidence_refs
from api.read_api import APIError, fail

MID, OID = 'MCH-018','ORD-TEST'
URL = '/api/v1/merchants/'+MID+'/proposals'

@pytest.fixture
def row():
    return dict(merchant_id=MID,order_id=OID,status='OVERDUE',root_cause_code='COD_NOT_REMITTED',
                action_type='CLAIM',action_amount_vnd=418460,approval_allowed=True,insufficient_data=False,
                kpi_excluded=False,confidence_level='HIGH',impacts_books=False,is_customer_money=False,
                default_owner='carrier_ops',open_exposure_vnd=418460,
                evidence=[dict(merchant_id=MID,order_id=OID,source_found=True,source_table='sales_orders',record_id=OID,evidence_ref='sales_orders:'+OID)])

@pytest.fixture
def env(tmp_path,row):
    db=tmp_path/'state.sqlite'; seed_demo_data(db); setup(db)
    app=FastAPI()
    @app.exception_handler(APIError)
    async def error(request,exc): return JSONResponse(status_code=exc.status,content={'error':{'code':exc.code}})
    def actor(request:Request): return {'user_id':'USR-001'}
    def scoped(merchant_id:str): return merchant_id
    def detail(mid,oid): return deepcopy(row)
    register(app,db,actor,scoped,detail,fail,'/api/v1/merchants')
    with TestClient(app) as c: yield c,db,row

@pytest.mark.parametrize('change', [dict(status='IN_TRANSIT'),dict(status='MATCHED'),dict(status='NEEDS_REVIEW'),dict(status='OPERATIONAL_ALERT'),dict(root_cause_code='CASH_DRAWER_SHORT'),dict(approval_allowed=1),dict(insufficient_data=None),dict(kpi_excluded=True),dict(action_amount_vnd=True)])
def test_inconsistent_projection_blocked(row,change):
    assert proposal_evidence_refs(row,MID,OID)==['sales_orders:'+OID]
    row.update(change)
    assert proposal_evidence_refs(row,MID,OID) is None

@pytest.mark.parametrize('change', [dict(merchant_id='MCH-011'),dict(order_id='OTHER'),dict(evidence_ref='payments:FAKE'),dict(source_found='true')])
def test_verified_evidence_mismatch(row,change):
    row['evidence'][0].update(change)
    assert proposal_evidence_refs(row,MID,OID) is None

def test_create_and_revise_fail_closed(env):
    c,db,row=env
    row['status']='IN_TRANSIT'
    r=c.post(URL,json={'order_id':OID}); assert r.status_code==409 and r.json()['error']['code']=='INSUFFICIENT_EVIDENCE'
    conn=get_connection(db)
    try: assert conn.execute('SELECT count(*) FROM proposals').fetchone()[0]==0
    finally: conn.close()
    row['status']='OVERDUE'; r=c.post(URL,json={'order_id':OID}); assert r.status_code==201,r.text
    pid=r.json()['proposal_id']
    row['evidence'][0]['merchant_id']='MCH-011'
    r=c.post(URL+'/'+pid+'/revise',json={'expected_version':1,'reason':'Rechecked source evidence'}); assert r.status_code==409,r.text
    assert c.get(URL+'/'+pid).json()['proposal_version']==1

def test_export_rechecks_projection(env):
    c,db,row=env
    p=c.post(URL,json={'order_id':OID}).json(); path=URL+'/'+p['proposal_id']
    assert c.post(path+'/submit',json={'expected_version':1}).status_code==200
    r=c.post(path+'/approvals',json={'expected_version':1,'approval_level':1})
    assert r.status_code==200 and r.json()['can_export_evidence'],r.text
    row['status']='IN_TRANSIT'
    assert c.get(path).json()['can_export_evidence'] is False
    assert c.post(path+'/evidence-pack',json={'expected_version':1}).status_code==409
