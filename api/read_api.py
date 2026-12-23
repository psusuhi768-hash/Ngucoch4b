"""Local MVP read API. No proposal/consent/RM writes in this module."""
import json
import os
import secrets
import re
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from numbers import Integral, Real
import math
import logging
from fastapi import FastAPI, Depends, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from database.connection import APP_DB_PATH, get_connection
from core import data_loader
from core.evaluate import load_evaluation_inputs, evaluate_merchant
from core.analyze import analyze_merchant
from core.evidence import SOURCES, FACTS, _value
from api.privacy import load_buyer_displays

BASE = '/api/v1/merchants'
SESSION_PATH = Path(__file__).resolve().parents[1] / '.env.niche_sessions.json'
ROLES = {'OWNER','ACCOUNTANT'}
ACTIONS = {'PREPARE_CARRIER_CLAIM':'CLAIM','PREPARE_PROVIDER_CLAIM':'CLAIM',
           'PROPOSE_REFUND':'REFUND','PROPOSE_BOOK_CORRECTION':'JOURNAL_CORRECTION',
           'REVIEW_CHARGEBACK':'PREPARE_DISPUTE_EVIDENCE',
           **{x:x for x in ('CLAIM','REFUND','JOURNAL_CORRECTION','PREPARE_DISPUTE_EVIDENCE','REVIEW_CUSTOMER_RECEIVABLE','REVIEW_PROVIDER_HOLD','HOLD_AND_VERIFY','INTERNAL_CASH_REVIEW','NO_ACTION_WAIT')}}
ORDER_KEYS = '''merchant_id order_id channel as_of_date status expected_payout_date grace_deadline root_cause_code default_owner review_reason confidence_reason ageing_bucket customer_paid_vnd contractual_fee_vnd expected_net_vnd actual_received_vnd difference_vnd open_exposure_vnd customer_money_due_vnd action_amount_vnd overdue_days approval_levels is_exception confidence_level insufficient_data is_customer_money impacts_books approval_allowed claim_allowed kpi_excluded priority exposure_aggregation queue_group'''.split()
SUMMARY_KEYS = '''merchant_id as_of_date total_orders matched_orders match_rate_denominator exception_count unresolved_count manual_review_count in_transit_count cash_excluded_order_count expected_known_order_count actual_known_order_count in_transit_known_order_count exposure_known_order_count exposure_unknown_order_count customer_money_known_order_count cash_alert_count settlement_speed_sample_count match_rate_pct effective_fee_pct median_settlement_business_days expected_revenue_vnd actual_received_vnd in_transit_vnd positive_exposure_vnd negative_exposure_vnd net_exposure_vnd open_exposure_vnd customer_money_due_vnd total_deductions_vnd gross_successful_collection_vnd actual_payment_fee_vnd refund_vnd chargeback_vnd period_adjustment_vnd non_sales_credits_vnd owner_topup_vnd personal_transfer_vnd bank_interest_vnd bank_fee_signed_vnd unidentified_credit_vnd cash_shortage_vnd root_cause_counts ageing_buckets amount_basis unresolved_count_basis gross_collection_payment_count fee_evidence_payment_count fee_metric_basis'''.split()
MERCHANT_ONLY = set('cash_alert_count cash_shortage_vnd period_adjustment_vnd non_sales_credits_vnd owner_topup_vnd personal_transfer_vnd bank_interest_vnd bank_fee_signed_vnd unidentified_credit_vnd'.split())
ID_PATTERN = re.compile(r'^[A-Za-z0-9_:/.-]{1,128}$')
TOKEN_PATTERN = re.compile(r'^[A-Za-z0-9_-]{32,128}$')
SECURITY_LOG = logging.getLogger('niche.security')

def safe_id(x):
    return x if isinstance(x,str) and ID_PATTERN.fullmatch(x) else None

class APIError(Exception):
    def __init__(self,status,code,message):
        self.status,self.code,self.message=status,code,message

def fail(status,code,message):
    raise APIError(status,code,message)

def clean(x):
    if x is None or isinstance(x,(str,bool)): return x
    if isinstance(x,Integral): return int(x)
    if isinstance(x,Real): return float(x) if math.isfinite(x) else None
    if isinstance(x,dict): return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)): return [clean(v) for v in x]
    if hasattr(x,'isoformat'): return x.isoformat()
    return None

def evidence_view(e):
    table=e.get('source_table'); rid=safe_id(e.get('record_id'))
    if not rid or table not in {*SOURCES,'cash_drawer_daily'}: return None
    fields=SOURCES[table][2] if table in SOURCES else ('business_date','expected_cash_vnd','counted_cash_vnd','variance_vnd')
    def allowed(values,keys):
        return {k:_value(k,v) for k,v in (values or {}).items() if k in keys}
    return dict(source_table=table,record_id=rid,evidence_ref=table+':'+rid,
                facts=allowed(e.get('facts'),FACTS),source_found=bool(e.get('source_found',False)),
                source_record_count=int(e.get('source_record_count',0)),
                source_values=allowed(e['source_values'],fields) if e.get('source_values') else None,
                source_lines=[allowed(v,fields) for v in e.get('source_lines',[])])

def order_view(row,data,anchor_ids,buyer_displays=None):
    r={k:row.get(k) for k in ORDER_KEYS}
    code=r['root_cause_code']; action=ACTIONS.get(row.get('action_type'))
    if code=='IN_TRANSIT' and not r['insufficient_data']: action='NO_ACTION_WAIT'; r['approval_levels']=0
    if code=='NONE' and not r['insufficient_data']: r['approval_levels']=0
    r['kpi_excluded']=bool(r['kpi_excluded'] or r['order_id'] in anchor_ids)
    if r['insufficient_data'] or r['confidence_level']=='LOW' or r['kpi_excluded'] or code in ('NONE','IN_TRANSIT') or action is None:
        r['approval_allowed']=False; r['claim_allowed']=False
    if r['insufficient_data']: action=None
    r['action_type']=action
    r['third_party_export_allowed']=False # no export service yet
    r['buyer_display']=(buyer_displays or {}).get(r['order_id']) # masked UI-only projection
    r['chargeback_response_deadline']=None
    r['finding_id']=None # stable persisted finding IDs not yet implemented
    ev=[evidence_view(e) for e in row.get('evidence',[])]; r['evidence']=[e for e in ev if e is not None]
    # Scope describes the authorized order context, not proof of source existence.
    for e in r['evidence']:
        e.update(merchant_id=r['merchant_id'],order_id=r['order_id'])
    refs=[e['evidence_ref'] for e in r['evidence'] if e['source_found']]
    r['findings']=[dict(finding_id=None,root_cause_code=f.get('root_cause_code'),open_exposure_vnd=f.get('open_exposure_vnd'),action_amount_vnd=f.get('action_amount_vnd'),action_type=ACTIONS.get(f.get('action_type')) if r['approval_allowed'] else None,approval_allowed=bool(r['approval_allowed']),evidence_refs=refs) for f in row.get('findings',[])]
    r['secondary_signals']=[dict(signal_type=s.get('signal_type'),record_ids=[x for x in s.get('record_ids',[]) if safe_id(x)],open_exposure_vnd=None,approval_allowed=False) for s in row.get('secondary_signals',[])]
    r['missing_or_ambiguous_evidence']=[x for x in row.get('missing_or_ambiguous_evidence',[]) if safe_id(x)]
    # Use only unambiguous source codes, no descriptions or payer names.
    p=data['payments']; p=p[p['order_id'].eq(r['order_id']) & p['merchant_id'].eq(r['merchant_id'])]
    for field,col in [('payment_method','method_code'),('provider','provider_code')]:
        values={v for v in p[col].dropna().tolist() if safe_id(v)}
        r[field]=next(iter(values)) if len(values)==1 else None
    return clean(r)

def create_app(db_path=APP_DB_PATH, session_path=SESSION_PATH, loader=load_evaluation_inputs, merchants_loader=data_loader.load_merchants, buyer_loader=None):
    app=FastAPI(title='NICHE Read API',version='2.0',docs_url=None,redoc_url=None,openapi_url=None)
    lock=RLock(); cache={}; source=None
    # Do not join real buyer records onto a custom/injected dataset.
    display_loader=buyer_loader if buyer_loader is not None else (load_buyer_displays if loader is load_evaluation_inputs else lambda mid: {})
    def error_response(status,code,message):
        return JSONResponse(status_code=status,content={'error':{'code':code,'message':message,'request_id':secrets.token_hex(12)}},headers={'Cache-Control':'no-store'})
    @app.exception_handler(APIError)
    async def api_error(request,exc): return error_response(exc.status,exc.code,exc.message)
    @app.exception_handler(RequestValidationError)
    async def validation(request,exc): return error_response(422,'VALIDATION_ERROR','Invalid request')
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request,exc): return error_response(exc.status_code,'NOT_FOUND' if exc.status_code==404 else 'INVALID_REQUEST','Request not available')
    @app.exception_handler(Exception)
    async def unexpected(request,exc): return error_response(500,'INTERNAL_ERROR','Internal server error')
    @app.middleware('http')
    async def no_cache(request,call_next):
        try:
            response=await call_next(request)
        except Exception:
            response=error_response(500,'INTERNAL_ERROR','Internal server error')
            SECURITY_LOG.error('Unhandled API error; request_id=%s',json.loads(response.body)['error']['request_id'])
        response.headers['Cache-Control']='no-store'
        return response
    def actor(request:Request):
        headers=request.headers.getlist('Authorization')
        if len(headers)!=1 or not headers[0].startswith('Bearer '): fail(401,'UNAUTHENTICATED','Valid session required')
        token=headers[0][7:]
        if not TOKEN_PATTERN.fullmatch(token): fail(401,'UNAUTHENTICATED','Valid session required')
        try:
            sessions=json.loads(Path(session_path).read_text(encoding='utf-8'))
            if not isinstance(sessions,dict): raise ValueError()
            session=next((s for k,s in sessions.items() if TOKEN_PATTERN.fullmatch(k) and secrets.compare_digest(k,token)),None)
            if not isinstance(session,dict) or not safe_id(session.get('user_id')): raise ValueError()
            expiry=datetime.fromisoformat(session['expires_at'])
            if expiry.tzinfo is None or expiry<=datetime.now(timezone.utc): raise ValueError()
        except (OSError,ValueError,TypeError,KeyError,OverflowError): fail(401,'UNAUTHENTICATED','Valid session required')
        conn=get_connection(db_path)
        try:
            user=conn.execute('SELECT user_id,display_name FROM users WHERE user_id=? AND is_active=1',(session['user_id'],)).fetchone()
            if user is None: fail(401,'UNAUTHENTICATED','Valid session required')
            memberships={r['merchant_id']:r['role'] for r in conn.execute('SELECT merchant_id,role FROM merchant_memberships WHERE user_id=? AND is_active=1',(user['user_id'],)) if r['role'] in ROLES}
            from api.consent import rm_assigned
            assigned=rm_assigned(conn,user['user_id'])
        finally: conn.close()
        return dict(user_id=user['user_id'],display_name=user['display_name'],memberships=memberships,rm_merchants=assigned,expires_at=session['expires_at'])
    def scoped(merchant_id:str, request:Request, a=Depends(actor)):
        if merchant_id not in a['memberships']: fail(403,'FORBIDDEN','Access denied')
        # Reject conflicting attempts to override the path scope.
        if any(v!=merchant_id for v in request.query_params.getlist('merchant_id')): fail(403,'FORBIDDEN','Access denied')
        return merchant_id
    def names(a):
        return [dict(merchant_id=r['merchant_id'],merchant_name=r['trade_name'],role=a['memberships'][r['merchant_id']]) for r in merchants_loader().to_dict('records') if r['merchant_id'] in a['memberships']]
    def snapshot(mid):
        nonlocal source
        with lock:
            if mid not in cache:
                if source is None: source=loader()
                # Internal immutable dataset load; only scoped frames enter merchant evaluation.
                data={k:v[v['merchant_id'].eq(mid)].copy() for k,v in source.items()}
                if data['orders'].empty: fail(404,'NOT_FOUND','Resource not found')
                rows=evaluate_merchant(mid,data); report=analyze_merchant(mid,data,rows)
                anchors={a['order_id'] for a in report['cash_csv_anchors']}
                displays=display_loader(mid)
                view=[order_view(r,data,anchors,displays) for r in rows]
                cache[mid]=(view,report)
            return cache[mid]
    @app.get('/health')
    def health(): return {'status':'ok','contract_version':'2.0'}
    @app.get('/api/v1/me')
    def me(a=Depends(actor)):
        roles=set(a['memberships'].values()); return dict(user_id=a['user_id'],display_name=a['display_name'],role='RM' if a['rm_merchants'] and not roles else next(iter(roles)) if len(roles)==1 else None,merchants=names(a),expires_at=a['expires_at'])
    @app.get(BASE)
    def merchants(a=Depends(actor)): return names(a)
    @app.get(BASE+'/{merchant_id}/summary')
    def summary(mid=Depends(scoped)):
        report=snapshot(mid)[1]['summary']; return clean({k:report.get(k) for k in SUMMARY_KEYS})
    @app.get(BASE+'/{merchant_id}/channels')
    def channels(mid=Depends(scoped)):
        return clean([{k:r.get(k) for k in [*filter(lambda k:k not in MERCHANT_ONLY,SUMMARY_KEYS),'channel']} for r in snapshot(mid)[1]['channels']])
    @app.get(BASE+'/{merchant_id}/channel-recommendations')
    def recommendations(mid=Depends(scoped)):
        from core.channel_recommendations import channel_recommendations
        rows, report = snapshot(mid)
        return clean(channel_recommendations(mid, report, rows))
    def filter_rows(rows,channel,root_cause_code):
        return [r for r in rows if (channel is None or r['channel']==channel) and (root_cause_code is None or r['root_cause_code']==root_cause_code)]
    @app.get(BASE+'/{merchant_id}/orders')
    def orders(channel:str|None=None,root_cause_code:str|None=None,mid=Depends(scoped)):
        return filter_rows(sorted(snapshot(mid)[0],key=lambda r:r['order_id']),channel,root_cause_code)
    def queue(mid,groups,channel,root):
        rows=[r for r in snapshot(mid)[0] if r['queue_group'] in groups and not r['kpi_excluded']]
        return filter_rows(sorted(rows,key=lambda r:(r['queue_group'],-(r['overdue_days'] or 0),-abs(r['action_amount_vnd'] or 0),r['order_id'])),channel,root)
    @app.get(BASE+'/{merchant_id}/exceptions')
    def exceptions(channel:str|None=None,root_cause_code:str|None=None,mid=Depends(scoped)): return queue(mid,{'G1','G2','G3'},channel,root_cause_code)
    @app.get(BASE+'/{merchant_id}/watchlist')
    def watchlist(channel:str|None=None,root_cause_code:str|None=None,mid=Depends(scoped)): return queue(mid,{'G4'},channel,root_cause_code)
    @app.get(BASE+'/{merchant_id}/manual-review')
    def review(channel:str|None=None,root_cause_code:str|None=None,mid=Depends(scoped)): return sorted(queue(mid,{'MANUAL_REVIEW_LOW_CONFIDENCE'},channel,root_cause_code),key=lambda r:r['order_id'])
    def detail(mid,oid):
        r=next((r for r in snapshot(mid)[0] if r['order_id']==oid),None)
        if r is None: fail(404,'NOT_FOUND','Resource not found')
        return r
    @app.get(BASE+'/{merchant_id}/orders/{order_id}')
    def order(order_id:str,mid=Depends(scoped)): return detail(mid,order_id)
    @app.get(BASE+'/{merchant_id}/orders/{order_id}/evidence')
    def evidence(order_id:str,mid=Depends(scoped)): return detail(mid,order_id)['evidence']
    @app.get(BASE+'/{merchant_id}/cash-alerts')
    def cash(mid=Depends(scoped)): return clean(snapshot(mid)[1]['cash_alerts'])
    from api.governance import register
    register(app,db_path,actor,scoped,detail,fail,BASE,snapshot)
    from api.consent import register as register_consent
    register_consent(app,db_path,actor,scoped,snapshot,clean,fail,BASE,SUMMARY_KEYS,MERCHANT_ONLY,detail)
    from api.investigations import register as register_investigations
    register_investigations(app,db_path,actor,scoped,detail,fail,BASE)
    return app

app=create_app()
