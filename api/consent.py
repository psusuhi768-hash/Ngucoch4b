"""Alpha consent/RM gate. Synthetic local identities, no lending or financial writes."""
import json
import os
import sqlite3
import secrets
from datetime import datetime, timezone, timedelta
from pathlib import Path
from contextlib import contextmanager
from typing import Literal
from fastapi import Depends, Request
from pydantic import StrictBool
from database.connection import APP_DB_PATH, get_connection
from api.governance import StrictBody, now, uid, setup as setup_governance

PURPOSE='REVENUE_DIAGNOSTICS'
SCOPES={'VERIFIED_REVENUE','CHANNEL_DIAGNOSTICS'}
TERMS_VERSION='v1.0-2026-12'

# Candidate policy: changing the provider, model, endpoint or data purpose
# requires a new version and fresh consent. Disabled until PO/security review.
AI_PURPOSE='AI_ASSISTED_INVESTIGATION'
AI_SCOPE='EXTERNAL_AI_PROCESSING'
AI_TERMS_VERSION='external-ai-v1-2026-12-20'
AI_PROVIDER='TokenHarbor'
AI_MODEL='claude-fable-5.2'
AI_BASE_URL='https://tokenharbor.ai/v1/chat/completions'

def ai_policy_enabled():
    # Deliberately separate from the frontend's ENABLE_LIVE_LLM flag.
    return os.getenv('NICHE_EXTERNAL_AI_CONSENT_ENABLED','false') == 'true'

NOTICE='Verified-revenue eligibility is not a loan approval'
RM_USER='USR-RM-001'
from api.governance import CLOSURE_REASONS
REASONS=CLOSURE_REASONS|{'Evidence needs verification','Incorrect proposed action','Additional review required','Rechecked source evidence','Consent withdrawn by Owner'}

class Grant(StrictBody):
    opt_in: StrictBool
    consent_purpose: Literal['REVENUE_DIAGNOSTICS']
    consent_text_version: str
    data_scope: list[Literal['VERIFIED_REVENUE','CHANNEL_DIAGNOSTICS']]
    expiry: str

class ExternalAITarget(StrictBody):
    # Exact version-bound recipient: no client-selected provider, URL or model.
    provider: Literal['TokenHarbor']
    model: Literal['claude-fable-5.2']
    base_url: Literal['https://tokenharbor.ai/v1/chat/completions']

class ExternalAIGrant(ExternalAITarget):
    opt_in: StrictBool
    consent_purpose: Literal['AI_ASSISTED_INVESTIGATION']
    consent_text_version: str
    data_scope: list[Literal['EXTERNAL_AI_PROCESSING']]
    expiry: str

class ExternalAIAuthorize(ExternalAITarget):
    order_id: str

class Withdraw(StrictBody):
    reason: str|None=None


def setup(db_path=APP_DB_PATH):
    setup_governance(db_path)
    c=get_connection(db_path)
    try:
        with c:
            c.execute('CREATE TABLE IF NOT EXISTS rm_assignments(user_id TEXT NOT NULL REFERENCES users(user_id), merchant_id TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)), PRIMARY KEY(user_id,merchant_id))')
            c.execute('CREATE TABLE IF NOT EXISTS rm_audit_context(audit_id TEXT PRIMARY KEY REFERENCES audit_logs(audit_id), rm_user_id TEXT NOT NULL REFERENCES users(user_id), consent_id TEXT NOT NULL REFERENCES merchant_consents(consent_id), data_scope TEXT NOT NULL)')
            for op in ('UPDATE','DELETE'):
                c.execute(f"CREATE TRIGGER IF NOT EXISTS rm_audit_no_{op.lower()} BEFORE {op} ON rm_audit_context BEGIN SELECT RAISE(ABORT,'Immutable RM audit context'); END")
            c.execute("INSERT OR IGNORE INTO users(user_id,username,display_name) VALUES (?,?,?)",(RM_USER,'rm_alpha','Demo VPBank RM'))
            for mid in ('MCH-018','MCH-011'):
                c.execute('INSERT OR IGNORE INTO rm_assignments(user_id,merchant_id) VALUES (?,?)',(RM_USER,mid))
    finally: c.close()


def rm_assigned(c,user_id):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='rm_assignments'").fetchone(): return []
    return [r[0] for r in c.execute('SELECT merchant_id FROM rm_assignments WHERE user_id=? AND is_active=1 ORDER BY merchant_id',(user_id,))]


def scopes(row):
    try:
        s=json.loads(row['data_scope'])
        return s if isinstance(s,list) and s and all(isinstance(x,str) and x in SCOPES for x in s) else []
    except (TypeError,ValueError): return []


def active(row, at):
    try:
        expiry=datetime.fromisoformat(row['expiry']); granted=datetime.fromisoformat(row['timestamp'])
        return row['status']=='GRANTED' and row['consent_purpose']==PURPOSE and row['consent_text_version']==TERMS_VERSION and granted.tzinfo is not None and expiry.tzinfo is not None and granted<=at<expiry and bool(scopes(row))
    except (ValueError,TypeError): return False


def view(row):
    r=dict(row); r['data_scope']=scopes(row); return r


def ai_scopes(row):
    try:
        value=json.loads(row['data_scope'])
        return [AI_SCOPE] if value == [AI_SCOPE] else []
    except (TypeError,ValueError):
        return []


def ai_active(row,at):
    try:
        expiry=datetime.fromisoformat(row['expiry'])
        granted=datetime.fromisoformat(row['timestamp'])
        return (
            row['status']=='GRANTED' and row['role']=='OWNER'
            and row['consent_purpose']==AI_PURPOSE
            and row['consent_text_version']==AI_TERMS_VERSION
            and granted.tzinfo is not None and expiry.tzinfo is not None
            and granted<=at<expiry and ai_scopes(row)==[AI_SCOPE]
        )
    except (TypeError,ValueError,OverflowError):
        return False


def ai_view(row):
    result=dict(row)
    result['data_scope']=ai_scopes(row)
    # These fields describe the immutable policy version, not user-entered data.
    if row['consent_text_version']==AI_TERMS_VERSION:
        result.update(provider=AI_PROVIDER,model=AI_MODEL,base_url=AI_BASE_URL)
    return result


def register(app,db_path,actor,scoped,snapshot,clean,fail,base,summary_keys,merchant_only,detail):
    path=base+'/{merchant_id}/consents'
    @contextmanager
    def tx():
        c=get_connection(db_path)
        try:
            c.execute('BEGIN IMMEDIATE'); yield c; c.commit()
        except sqlite3.IntegrityError:
            c.rollback(); fail(409,'INVALID_STATE','Consent or audit constraint rejected request')
        except sqlite3.OperationalError:
            c.rollback(); fail(503,'SERVICE_UNAVAILABLE','Consent database unavailable')
        except BaseException:
            c.rollback(); raise
        finally: c.close()
    def membership(c,mid,a,owner=False):
        r=c.execute('SELECT m.role FROM merchant_memberships m JOIN users u ON u.user_id=m.user_id WHERE m.user_id=? AND m.merchant_id=? AND m.is_active=1 AND u.is_active=1',(a['user_id'],mid)).fetchone()
        if not r or (owner and r['role']!='OWNER'): fail(403,'FORBIDDEN','Access denied')
        return r['role']
    def audit(c,mid,actor_id,role,event,cid,old,new,reason=None,order_id=None):
        aid=uid('AUD')
        c.execute('INSERT INTO audit_logs(audit_id,merchant_id,actor_id,actor_role,event_type,entity_type,entity_id,old_status,new_status,linked_source_ids,reason,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(aid,mid,actor_id,role,event,'CONSENT',cid,old,new,json.dumps([cid,order_id] if order_id is not None else [cid]),reason,now()))
        return aid
    @app.get(path)
    def list_consents(mid=Depends(scoped),a=Depends(actor)):
        with tx() as c:
            membership(c,mid,a,True)
            return [view(r) for r in c.execute('SELECT * FROM merchant_consents WHERE merchant_id=? AND consent_purpose=? ORDER BY timestamp,consent_id',(mid,PURPOSE))]
    @app.post(path,status_code=201)
    def grant(body:Grant,mid=Depends(scoped),a=Depends(actor)):
        with tx() as c:
            membership(c,mid,a,True)
            at=datetime.now(timezone.utc)
            try: expiry=datetime.fromisoformat(body.expiry)
            except ValueError: fail(422,'VALIDATION_ERROR','Invalid consent expiry')
            if not body.opt_in or body.consent_text_version!=TERMS_VERSION or not body.data_scope or len(set(body.data_scope))!=len(body.data_scope) or expiry.tzinfo is None or expiry<=at:
                fail(422,'VALIDATION_ERROR','Invalid consent terms, scope or expiry')
            if any(active(r,at) and set(scopes(r))&set(body.data_scope) for r in c.execute('SELECT * FROM merchant_consents WHERE merchant_id=?',(mid,))): fail(409,'INVALID_STATE','Overlapping active consent')
            cid=uid('CST')
            c.execute('INSERT INTO merchant_consents(consent_id,merchant_id,consented_by,role,timestamp,consent_purpose,consent_text_version,data_scope,expiry) VALUES (?,?,?,?,?,?,?,?,?)',(cid,mid,a['user_id'],'OWNER',at.isoformat(),PURPOSE,TERMS_VERSION,json.dumps(body.data_scope),expiry.astimezone(timezone.utc).isoformat()))
            audit(c,mid,a['user_id'],'OWNER','CONSENT_GRANTED',cid,None,'GRANTED')
            return view(c.execute('SELECT * FROM merchant_consents WHERE consent_id=?',(cid,)).fetchone())
    @app.post(path+'/{consent_id}/withdraw')
    def withdraw(consent_id:str,body:Withdraw,mid=Depends(scoped),a=Depends(actor)):
        with tx() as c:
            membership(c,mid,a,True)
            r=c.execute('SELECT * FROM merchant_consents WHERE consent_id=? AND merchant_id=? AND consent_purpose=?',(consent_id,mid,PURPOSE)).fetchone()
            if not r: fail(404,'NOT_FOUND','Resource not found')
            if r['status']!='GRANTED': fail(409,'INVALID_STATE','Consent already withdrawn')
            if body.reason not in (None,'Consent withdrawn by Owner'): fail(422,'VALIDATION_ERROR','Select a supported withdrawal reason')
            c.execute("UPDATE merchant_consents SET status='WITHDRAWN',withdrawn_by=?,withdrawn_at=? WHERE consent_id=?",(a['user_id'],now(),consent_id))
            audit(c,mid,a['user_id'],'OWNER','CONSENT_WITHDRAWN',consent_id,'GRANTED','WITHDRAWN','Consent withdrawn by Owner')
            return view(c.execute('SELECT * FROM merchant_consents WHERE consent_id=?',(consent_id,)).fetchone())
    # A separate collection avoids mixing RM diagnostics with external processing.
    # All operations are merchant-scoped; authorization never sends data to a provider.
    ai_path=base+'/{merchant_id}/external-ai-consents'

    def ai_rows(c,mid):
        return c.execute(
            'SELECT * FROM merchant_consents WHERE merchant_id=? AND consent_purpose=? ORDER BY timestamp,consent_id',
            (mid,AI_PURPOSE),
        ).fetchall()

    def ai_grantor_active(c,row):
        return c.execute(
            "SELECT 1 FROM merchant_memberships m JOIN users u ON u.user_id=m.user_id "
            "WHERE m.merchant_id=? AND m.user_id=? AND m.role='OWNER' AND m.is_active=1 AND u.is_active=1",
            (row['merchant_id'],row['consented_by']),
        ).fetchone() is not None

    def ai_current(c,mid,at):
        return next((r for r in reversed(ai_rows(c,mid)) if ai_active(r,at) and ai_grantor_active(c,r)),None)

    def require_ai_policy():
        if not ai_policy_enabled():
            fail(403,'EXTERNAL_AI_DISABLED','External AI policy is not enabled')

    def check_ai(c,mid,a):
        membership(c,mid,a,True)
        require_ai_policy()
        row=ai_current(c,mid,datetime.now(timezone.utc))
        if row is None:
            fail(403,'CONSENT_REQUIRED','Active external AI processing consent required')
        return row

    @app.get(ai_path)
    def list_external_ai_consents(mid=Depends(scoped),a=Depends(actor)):
        with tx() as c:
            membership(c,mid,a,True)
            return [ai_view(r) for r in ai_rows(c,mid)]

    @app.post(ai_path,status_code=201)
    def grant_external_ai_consent(body:ExternalAIGrant,mid=Depends(scoped),a=Depends(actor)):
        with tx() as c:
            membership(c,mid,a,True)
            require_ai_policy()
            at=datetime.now(timezone.utc)
            try:
                expiry=datetime.fromisoformat(body.expiry)
                valid_expiry=expiry.tzinfo is not None and expiry>at
                normalized_expiry=expiry.astimezone(timezone.utc).isoformat() if valid_expiry else None
            except (TypeError,ValueError,OverflowError):
                valid_expiry=False
            if (not body.opt_in or body.consent_text_version!=AI_TERMS_VERSION
                or body.data_scope!=[AI_SCOPE] or not valid_expiry):
                fail(422,'VALIDATION_ERROR','Invalid external AI consent terms, scope or expiry')
            if ai_current(c,mid,at) is not None:
                fail(409,'INVALID_STATE','Overlapping active external AI consent')
            cid=uid('CST')
            c.execute(
                'INSERT INTO merchant_consents(consent_id,merchant_id,consented_by,role,timestamp,consent_purpose,consent_text_version,data_scope,expiry) VALUES (?,?,?,?,?,?,?,?,?)',
                (cid,mid,a['user_id'],'OWNER',at.isoformat(),AI_PURPOSE,AI_TERMS_VERSION,json.dumps([AI_SCOPE]),normalized_expiry),
            )
            audit(c,mid,a['user_id'],'OWNER','EXTERNAL_AI_CONSENT_GRANTED',cid,None,'GRANTED')
            return ai_view(c.execute('SELECT * FROM merchant_consents WHERE consent_id=?',(cid,)).fetchone())

    @app.post(ai_path+'/authorize')
    def authorize_external_ai_processing(body:ExternalAIAuthorize,mid=Depends(scoped),a=Depends(actor)):
        # Check before accessing an order, then check again immediately before
        # recording authorization. The audit entry is not evidence of LLM use.
        with tx() as c:
            check_ai(c,mid,a)
        if not body.order_id or len(body.order_id)>128:
            fail(422,'VALIDATION_ERROR','Invalid order id')
        order=detail(mid,body.order_id)
        if order.get('merchant_id')!=mid or order.get('order_id')!=body.order_id:
            fail(403,'FORBIDDEN','Access denied')
        with tx() as c:
            r=check_ai(c,mid,a)
            aid=audit(c,mid,a['user_id'],'OWNER','EXTERNAL_AI_PROCESSING_AUTHORIZED',r['consent_id'],None,None,order_id=body.order_id)
            return dict(
                authorized=True,merchant_id=mid,order_id=body.order_id,
                consent_id=r['consent_id'],authorization_id=aid,
                consent_purpose=AI_PURPOSE,consent_text_version=AI_TERMS_VERSION,
                data_scope=[AI_SCOPE],expiry=r['expiry'],
                provider=AI_PROVIDER,model=AI_MODEL,base_url=AI_BASE_URL,
            )

    @app.post(ai_path+'/{consent_id}/withdraw')
    def withdraw_external_ai_consent(consent_id:str,body:Withdraw,mid=Depends(scoped),a=Depends(actor)):
        # Withdrawal remains available while the external AI policy is disabled.
        with tx() as c:
            membership(c,mid,a,True)
            r=c.execute(
                'SELECT * FROM merchant_consents WHERE consent_id=? AND merchant_id=? AND consent_purpose=?',
                (consent_id,mid,AI_PURPOSE),
            ).fetchone()
            if not r: fail(404,'NOT_FOUND','Resource not found')
            if r['status']!='GRANTED': fail(409,'INVALID_STATE','Consent already withdrawn')
            if body.reason not in (None,'Consent withdrawn by Owner'):
                fail(422,'VALIDATION_ERROR','Select a supported withdrawal reason')
            c.execute(
                "UPDATE merchant_consents SET status='WITHDRAWN',withdrawn_by=?,withdrawn_at=? WHERE consent_id=?",
                (a['user_id'],now(),consent_id),
            )
            audit(c,mid,a['user_id'],'OWNER','EXTERNAL_AI_CONSENT_WITHDRAWN',consent_id,'GRANTED','WITHDRAWN')
            return ai_view(c.execute('SELECT * FROM merchant_consents WHERE consent_id=?',(consent_id,)).fetchone())

    @app.get('/api/v1/rm/merchants/{merchant_id}/diagnostics')
    def diagnostics(merchant_id:str,request:Request,scope:Literal['VERIFIED_REVENUE','CHANNEL_DIAGNOSTICS'],a=Depends(actor)):
        # Check permission before reading snapshot and again before releasing/auditing it.
        def check(c):
            if a['memberships'] or merchant_id not in rm_assigned(c,a['user_id']) or not c.execute('SELECT 1 FROM users WHERE user_id=? AND is_active=1',(a['user_id'],)).fetchone() or any(v!=merchant_id for v in request.query_params.getlist('merchant_id')):
                fail(403,'FORBIDDEN','Access denied')
            at=datetime.now(timezone.utc)
            r=next((r for r in c.execute('SELECT * FROM merchant_consents WHERE merchant_id=? ORDER BY timestamp DESC,consent_id',(merchant_id,)) if active(r,at) and scope in scopes(r)),None)
            if not r: fail(403,'CONSENT_REQUIRED','Data sharing consent not granted')
            return r
        with tx() as c: check(c)
        report=snapshot(merchant_id)[1]
        # Explicit aggregate-only whitelist. No order-level evidence, buyer or proposal data.
        keys=('merchant_id','as_of_date','total_orders','matched_orders','match_rate_denominator','match_rate_pct','expected_revenue_vnd','actual_received_vnd','expected_known_order_count','actual_known_order_count','positive_exposure_vnd','negative_exposure_vnd','net_exposure_vnd','exposure_unknown_order_count','amount_basis')
        summary=clean({k:report['summary'].get(k) for k in keys}) if scope=='VERIFIED_REVENUE' else None
        channels=clean([{k:r.get(k) for k in [*filter(lambda k:k not in merchant_only,summary_keys),'channel']} for r in report['channels']]) if scope=='CHANNEL_DIAGNOSTICS' else []
        with tx() as c:
            r=check(c)
            aid=audit(c,merchant_id,None,'SYSTEM','RM_DATA_ACCESSED',r['consent_id'],None,None)
            c.execute('INSERT INTO rm_audit_context VALUES (?,?,?,?)',(aid,a['user_id'],r['consent_id'],scope))
        return dict(merchant_id=merchant_id,as_of_date=report['summary']['as_of_date'],scope=scope,summary=summary,channels=channels,financing_eligible=False,disclaimer=NOTICE)
    @app.get(base+'/{merchant_id}/audit')
    def list_audit(mid=Depends(scoped),a=Depends(actor)):
        with tx() as c:
            membership(c,mid,a)
            rows=c.execute('''SELECT l.*, x.approver_1_id,x.approver_2_id,x.rule_version, r.rm_user_id,r.consent_id FROM audit_logs l LEFT JOIN approval_audit_context x ON x.audit_id=l.audit_id LEFT JOIN rm_audit_context r ON r.audit_id=l.audit_id WHERE l.merchant_id=? ORDER BY l.created_at,l.audit_id''',(mid,)).fetchall()
            out=[]
            for row in rows:
                r=dict(row); rm=r.pop('rm_user_id')
                if rm: r.update(actor_id=rm,actor_role='RM')
                try: ids=json.loads(r['linked_source_ids'])
                except (ValueError,TypeError): ids=[]
                # Audit produced by this app contains generated IDs and reviewed reasons only.
                r['linked_source_ids']=[x for x in ids if isinstance(x,str) and len(x)<=200 and all(ch.isascii() and (ch.isalnum() or ch in ':_./-') for ch in x)] if isinstance(ids,list) else []
                if r['reason'] not in REASONS: r['reason']=None
                r.update(finding_id=None,action_id=r['proposal_id'],decision_id=r['audit_id'],prompt_version=None,model_version=None)
                # Investigation metadata is server-owned and linked only to the original proposal version.
                iid=r['entity_id'] if r['entity_type']=='INVESTIGATION' else None
                if r['proposal_id'] and r['proposal_version']==1:
                    link=c.execute('SELECT investigation_id FROM proposal_investigations WHERE merchant_id=? AND proposal_id=?',(mid,r['proposal_id'])).fetchone()
                    if link: iid=link['investigation_id']
                if iid:
                    inv=c.execute('SELECT payload_json FROM investigations WHERE merchant_id=? AND investigation_id=?',(mid,iid)).fetchone()
                    if inv:
                        data=json.loads(inv['payload_json'])
                        r.update(investigation_id=iid,prompt_version=data['prompt_version'],model_version=data['model_version'])
                if r['entity_type']=='CONSENT': r['consent_id']=r['entity_id']
                out.append(r)
            return out


def add_rm_session(path):
    path=Path(path)
    if not path.exists(): raise RuntimeError('Run api.demo_sessions first')
    sessions=json.loads(path.read_text(encoding='utf-8'))
    at=datetime.now(timezone.utc)
    for row in sessions.values():
        if row.get('user_id')==RM_USER and datetime.fromisoformat(row['expires_at'])>at: return
    sessions={k:v for k,v in sessions.items() if v.get('user_id')!=RM_USER}
    sessions[secrets.token_urlsafe(32)]={'user_id':RM_USER,'expires_at':(at+timedelta(days=7)).isoformat()}
    tmp=path.with_name(path.name+'.tmp'); tmp.write_text(json.dumps(sessions,indent=2),encoding='utf-8'); tmp.replace(path)

if __name__=='__main__':
    from api.read_api import SESSION_PATH
    setup(); add_rm_session(SESSION_PATH)
    print('Consent and RM demo setup ready. Existing merchant tokens retained. Keep session file private.')
