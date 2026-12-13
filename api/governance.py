"""Alpha proposal approval slice. Local synthetic identities only; no execution routes."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import Depends
from pydantic import BaseModel, ConfigDict, StrictInt
from database.connection import get_connection, APP_DB_PATH
from database.seed import DEMO_USERS

SCHEMA = '''
CREATE TABLE IF NOT EXISTS demo_verified_identities (
 user_id TEXT PRIMARY KEY REFERENCES users(user_id), identity_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proposal_version_security (
 proposal_id TEXT NOT NULL, merchant_id TEXT NOT NULL, proposal_version INTEGER NOT NULL,
 creation_source TEXT NOT NULL CHECK(creation_source IN ('SYSTEM_GENERATED','MANUAL_CREATED')),
 author_identity_id TEXT, evidence_refs TEXT NOT NULL, default_owner TEXT,
 PRIMARY KEY(proposal_id,proposal_version),
 FOREIGN KEY(proposal_id,merchant_id) REFERENCES proposals(proposal_id,merchant_id)
);
CREATE TABLE IF NOT EXISTS approval_identity_history (
 approval_id TEXT PRIMARY KEY REFERENCES proposal_approvals(approval_id), identity_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approval_audit_context (
 audit_id TEXT PRIMARY KEY REFERENCES audit_logs(audit_id), actor_identity_id TEXT NOT NULL,
 approver_1_id TEXT, approver_2_id TEXT, approver_1_identity_id TEXT, approver_2_identity_id TEXT,
 rule_version TEXT NOT NULL
);
'''
HISTORY = ('proposal_version_security','approval_identity_history','approval_audit_context')
def setup(db_path=APP_DB_PATH):
    c=get_connection(db_path)
    try:
        with c:
            c.executescript(SCHEMA)
            for table in HISTORY:
                for op in ('UPDATE','DELETE'):
                    c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable history'); END")
            for u,*_ in DEMO_USERS:
                c.execute('INSERT OR IGNORE INTO demo_verified_identities VALUES (?,?)',(u,'DEMO-IDENTITY-'+u))
    finally: c.close()

class StrictBody(BaseModel):
    model_config=ConfigDict(extra='forbid')
class Create(StrictBody):
    order_id: str
    finding_id: str|None=None
    intent: str='RULE_ACTION'
    reason: str|None=None
    investigation_id: str|None=None
class Version(StrictBody):
    expected_version: StrictInt
class Approve(Version):
    approval_level: StrictInt

def now(): return datetime.now(timezone.utc).isoformat()
def uid(prefix): return prefix+'-'+uuid4().hex

def register(app, db_path, actor, scoped, detail, fail, base):
    path=base+'/{merchant_id}/proposals'
    @contextmanager
    def transaction(mid,a):
        c=get_connection(db_path)
        try:
            c.execute('BEGIN IMMEDIATE')
            m=c.execute('''SELECT m.role,i.identity_id FROM merchant_memberships m JOIN users u ON u.user_id=m.user_id
                          LEFT JOIN demo_verified_identities i ON i.user_id=u.user_id WHERE m.merchant_id=? AND m.user_id=? AND m.is_active=1 AND u.is_active=1''',(mid,a['user_id'])).fetchone()
            if not m: fail(403,'FORBIDDEN','Access denied')
            if not m['identity_id']: fail(403,'FORBIDDEN','Verified demo identity required')
            yield c,m['role'],m['identity_id']
            c.commit()
        except sqlite3.OperationalError as e:
            c.rollback(); fail(503,'SERVICE_UNAVAILABLE','Governance database unavailable')
        except sqlite3.IntegrityError:
            c.rollback(); fail(409,'INVALID_STATE','Governance constraint rejected request')
        except BaseException:
            c.rollback(); raise
        finally: c.close()
    def load(c,mid,pid):
        p=c.execute('SELECT * FROM proposals WHERE merchant_id=? AND proposal_id=?',(mid,pid)).fetchone()
        if not p: fail(404,'NOT_FOUND','Resource not found')
        s=c.execute('SELECT * FROM proposal_version_security WHERE merchant_id=? AND proposal_id=? AND proposal_version=?',(mid,pid,p['proposal_version'])).fetchone()
        if not s: fail(409,'INVALID_STATE','Proposal lacks version security metadata')
        return p,s
    def approvals(c,p):
        return c.execute('''SELECT a.*,i.identity_id FROM proposal_approvals a LEFT JOIN approval_identity_history i ON i.approval_id=a.approval_id WHERE a.proposal_id=? AND a.merchant_id=? AND a.proposal_version=? ORDER BY approval_level''',(p['proposal_id'],p['merchant_id'],p['proposal_version'])).fetchall()
    def levels(p): return 2 if abs(p['amount_vnd'])>1000000 or p['impacts_books'] or (p['action_type']=='MARK_NO_ACTION' and p['is_customer_money']) else 1
    def eligible(p,s,aa,a,role,identity,level):
        if p['insufficient_data'] or p['confidence_level']=='LOW' or p['status']!=f'PENDING_L{level}': return False
        if s['creation_source']=='MANUAL_CREATED' and (p['created_by']==a['user_id'] or s['author_identity_id']==identity): return False
        if level==2:
            return role=='OWNER' and len(aa)==1 and aa[0]['approval_level']==1 and aa[0]['identity_id'] is not None and aa[0]['approver_id']!=a['user_id'] and aa[0]['identity_id']!=identity
        return role in ('OWNER','ACCOUNTANT') and not aa
    def view(c,p,s,a,role,identity):
        aa=approvals(c,p); r=dict(p)
        for k in ('impacts_books','is_customer_money','insufficient_data'): r[k]=bool(r[k])
        r.update(finding_id=None,creation_source=s['creation_source'],default_owner=s['default_owner'],owner_confirmed=False,approval_levels=levels(p),linked_source_ids=json.loads(s['evidence_refs']),approvals=[{k:v for k,v in dict(x).items() if k not in ('identity_id','merchant_id')} for x in aa],can_approve_l1=eligible(p,s,aa,a,role,identity,1),can_approve_l2=eligible(p,s,aa,a,role,identity,2),can_export_evidence=False,can_record_execution=False)
        return r
    def audit(c,p,s,a,role,identity,event,old):
        aid=uid('AUD'); aa={x['approval_level']:x for x in approvals(c,p)}
        c.execute('''INSERT INTO audit_logs(audit_id,merchant_id,actor_id,actor_role,event_type,entity_type,entity_id,proposal_id,proposal_version,old_status,new_status,linked_source_ids,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',(aid,p['merchant_id'],a['user_id'],role,event,'PROPOSAL',p['proposal_id'],p['proposal_id'],p['proposal_version'],old,p['status'],s['evidence_refs'],now()))
        def val(n,k): return aa[n][k] if n in aa else None
        c.execute('INSERT INTO approval_audit_context VALUES (?,?,?,?,?,?,?)',(aid,identity,val(1,'approver_id'),val(2,'approver_id'),val(1,'identity_id'),val(2,'identity_id'),'BA-1.2'))
    @app.get(path)
    def list_proposals(mid=Depends(scoped),a=Depends(actor)):
        with transaction(mid,a) as (c,role,identity):
            ids=c.execute('SELECT proposal_id FROM proposals WHERE merchant_id=? ORDER BY created_at,proposal_id',(mid,)).fetchall()
            return [view(c,*load(c,mid,x[0]),a,role,identity) for x in ids]
    @app.get(path+'/{proposal_id}')
    def get_proposal(proposal_id:str,mid=Depends(scoped),a=Depends(actor)):
        with transaction(mid,a) as (c,role,identity): return view(c,*load(c,mid,proposal_id),a,role,identity)
    @app.post(path,status_code=201)
    def create(body:Create,mid=Depends(scoped),a=Depends(actor)):
        if body.intent!='RULE_ACTION' or body.reason is not None or body.investigation_id is not None or body.finding_id is not None:
            fail(422,'VALIDATION_ERROR','Only unedited system proposals supported in this alpha slice')
        r=detail(mid,body.order_id)
        if not r['approval_allowed'] or r['insufficient_data'] or r['confidence_level']=='LOW' or r['action_type'] not in ('CLAIM','REFUND','JOURNAL_CORRECTION','PREPARE_DISPUTE_EVIDENCE','REVIEW_CUSTOMER_RECEIVABLE','REVIEW_PROVIDER_HOLD','HOLD_AND_VERIFY'):
            fail(409,'INSUFFICIENT_EVIDENCE','Action not eligible for proposal')
        amount=r['action_amount_vnd']; books=r['impacts_books']; refs=sorted({e['evidence_ref'] for e in r['evidence'] if e['source_found']})
        if type(amount)!=int or type(books)!=bool or not refs: fail(409,'INSUFFICIENT_EVIDENCE','Incomplete action evidence')
        with transaction(mid,a) as (c,role,identity):
            if c.execute("SELECT 1 FROM proposals WHERE merchant_id=? AND order_id=? AND status NOT IN ('REJECTED','CLOSED_NO_ACTION')",(mid,body.order_id)).fetchone(): fail(409,'INVALID_STATE','Proposal already exists')
            pid=uid('PRP'); t=now()
            c.execute('''INSERT INTO proposals(proposal_id,merchant_id,order_id,action_type,title,explanation,amount_vnd,impacts_books,is_customer_money,confidence_level,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',(pid,mid,body.order_id,r['action_type'],r['root_cause_code'],'System-generated rule action',amount,int(books),int(bool(r['is_customer_money'])),r['confidence_level'],a['user_id'],t,t))
            c.execute('INSERT INTO proposal_version_security VALUES (?,?,?,?,?,?,?)',(pid,mid,1,'SYSTEM_GENERATED',None,json.dumps(refs),r['default_owner']))
            p,s=load(c,mid,pid); audit(c,p,s,a,role,identity,'PROPOSAL_CREATED',None); return view(c,p,s,a,role,identity)
    def change(mid,pid,body,a,approval=False):
        with transaction(mid,a) as (c,role,identity):
            p,s=load(c,mid,pid); old=p['status']
            if body.expected_version!=p['proposal_version']: fail(409,'VERSION_CONFLICT','Reload proposal')
            if approval:
                lv=body.approval_level
                if lv not in (1,2): fail(422,'VALIDATION_ERROR','Invalid approval level')
                aa=approvals(c,p)
                if not eligible(p,s,aa,a,role,identity,lv): fail(409,'APPROVAL_CONFLICT','Approval not permitted')
                aid=uid('APR')
                c.execute('''INSERT INTO proposal_approvals(approval_id,proposal_id,merchant_id,proposal_version,approval_level,approver_id,approver_role,approved_at) VALUES (?,?,?,?,?,?,?,?)''',(aid,pid,mid,p['proposal_version'],lv,a['user_id'],role,now()))
                c.execute('INSERT INTO approval_identity_history VALUES (?,?)',(aid,identity))
                target='PENDING_L2' if lv==1 and levels(p)==2 else ('CLOSED_NO_ACTION' if p['action_type']=='MARK_NO_ACTION' else 'APPROVED'); event='PROPOSAL_APPROVED_L'+str(lv)
            else:
                if old!='PROPOSED' or p['insufficient_data'] or p['confidence_level']=='LOW': fail(409,'INVALID_STATE','Cannot submit proposal')
                target='PENDING_L1'; event='PROPOSAL_SUBMITTED'
            c.execute('UPDATE proposals SET status=?,updated_at=? WHERE proposal_id=? AND merchant_id=?',(target,now(),pid,mid))
            p,s=load(c,mid,pid); audit(c,p,s,a,role,identity,event,old); return view(c,p,s,a,role,identity)
    @app.post(path+'/{proposal_id}/submit')
    def submit(proposal_id:str,body:Version,mid=Depends(scoped),a=Depends(actor)): return change(mid,proposal_id,body,a)
    @app.post(path+'/{proposal_id}/approvals')
    def approve(proposal_id:str,body:Approve,mid=Depends(scoped),a=Depends(actor)): return change(mid,proposal_id,body,a,True)

if __name__=='__main__':
    setup()
    print('Governance alpha tables and synthetic demo identities ready. No real identity verification.')
