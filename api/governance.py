"""Alpha proposal approval slice. Local synthetic identities only; no execution routes."""
import json
import re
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
CREATE TABLE IF NOT EXISTS demo_owner_assignments (
 merchant_id TEXT NOT NULL, owner_group TEXT NOT NULL, user_id TEXT NOT NULL,
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 PRIMARY KEY(merchant_id,owner_group), FOREIGN KEY(user_id,merchant_id) REFERENCES merchant_memberships(user_id,merchant_id)
);
CREATE TABLE IF NOT EXISTS owner_confirmations (
 proposal_id TEXT NOT NULL, merchant_id TEXT NOT NULL, proposal_version INTEGER NOT NULL,
 user_id TEXT NOT NULL, identity_id TEXT NOT NULL, confirmed_at TEXT NOT NULL,
 PRIMARY KEY(proposal_id,proposal_version), FOREIGN KEY(proposal_id,merchant_id) REFERENCES proposals(proposal_id,merchant_id),
 FOREIGN KEY(user_id,merchant_id) REFERENCES merchant_memberships(user_id,merchant_id)
);
CREATE TABLE IF NOT EXISTS approval_audit_context (
 audit_id TEXT PRIMARY KEY REFERENCES audit_logs(audit_id), actor_identity_id TEXT NOT NULL,
 approver_1_id TEXT, approver_2_id TEXT, approver_1_identity_id TEXT, approver_2_identity_id TEXT,
 rule_version TEXT NOT NULL
);
'''
CLOSURE_REASONS = {'Reviewed and no external action needed', 'Resolution verified outside NICHE'}
OWNER_GROUPS = ('carrier_ops','bank_recon','store_ops','marketplace_ops','merchant_finance','payment_ops')
HISTORY = ('proposal_version_security','approval_identity_history','approval_audit_context','owner_confirmations')
def setup(db_path=APP_DB_PATH):
    c=get_connection(db_path)
    try:
        with c:
            c.executescript(SCHEMA)
            if 'author_user_id' not in {x['name'] for x in c.execute('PRAGMA table_info(proposal_version_security)')}:
                c.execute('ALTER TABLE proposal_version_security ADD COLUMN author_user_id TEXT REFERENCES users(user_id)')
            for table in HISTORY:
                for op in ('UPDATE','DELETE'):
                    c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable history'); END")
            from api.investigations import install
            install(c)
            for u,*_ in DEMO_USERS:
                c.execute('INSERT OR IGNORE INTO demo_verified_identities VALUES (?,?)',(u,'DEMO-IDENTITY-'+u))
            # Explicit local demo assignments, not production operational roles.
            for mid,u in [('MCH-018','USR-002'),('MCH-011','USR-005')]:
                for group in OWNER_GROUPS:
                    c.execute('INSERT OR IGNORE INTO demo_owner_assignments(merchant_id,owner_group,user_id) VALUES (?,?,?)',(mid,group,u))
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
class Reason(Version):
    reason: str
class Approve(Version):
    approval_level: StrictInt

class Execution(Version):
    external_ref: str
    executed_at: str

def now(): return datetime.now(timezone.utc).isoformat()
def uid(prefix): return prefix+'-'+uuid4().hex

# A positive UI/engine flag alone cannot authorize a contradictory proposal.
PROPOSAL_STATUSES = frozenset({'OVERDUE','MONEY_AT_RISK','CUSTOMER_MONEY','DUPLICATE_CAPTURE','BOOK_MISMATCH'})
PROPOSAL_ACTIONS = frozenset({'CLAIM','REFUND','JOURNAL_CORRECTION','PREPARE_DISPUTE_EVIDENCE','REVIEW_CUSTOMER_RECEIVABLE','REVIEW_PROVIDER_HOLD','HOLD_AND_VERIFY'})


def proposal_evidence_refs(row, mid, oid):
    """Validate the authoritative projection before accepting create/revise/export.

    Missing source records are not citations. Verified records must have the
    canonical reference and exact scope; never relabel a conflicting record.
    """
    if (row.get('merchant_id') != mid or row.get('order_id') != oid
        or row.get('status') not in PROPOSAL_STATUSES
        or row.get('root_cause_code') in (None,'NONE','IN_TRANSIT','CASH_DRAWER_SHORT','NEEDS_REVIEW')
        or row.get('action_type') not in PROPOSAL_ACTIONS
        or row.get('approval_allowed') is not True
        or row.get('insufficient_data') is not False
        or row.get('confidence_level') not in ('HIGH','MEDIUM')
        or row.get('kpi_excluded') is not False
        or type(row.get('action_amount_vnd')) is not int
        or type(row.get('impacts_books')) is not bool
        or type(row.get('is_customer_money')) is not bool):
        return None
    records = row.get('evidence')
    if not isinstance(records,list): return None
    refs = []
    for e in records:
        if not isinstance(e,dict) or type(e.get('source_found')) is not bool:
            return None
        if e.get('merchant_id') != mid or e.get('order_id') != oid:
            return None
        if not e['source_found']: continue
        table,rid,ref = e.get('source_table'),e.get('record_id'),e.get('evidence_ref')
        if (not isinstance(table,str) or not table or not isinstance(rid,str) or not rid
            or ref != f'{table}:{rid}' or ref in refs): return None
        refs.append(ref)
    return sorted(refs) if refs else None


def register(app, db_path, actor, scoped, detail, fail, base, snapshot=None):
    from api.exports import EvidenceExport, OrdersExport, pack_data, order_rows, csv_response, ORDER_FIELDS, PACK_FIELDS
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
    def eligible(c,p,s,aa,a,role,identity,level):
        if p['insufficient_data'] or p['confidence_level']=='LOW' or p['status']!=f'PENDING_L{level}': return False
        if s['creation_source']=='MANUAL_CREATED' and (p['created_by']==a['user_id'] or c.execute('SELECT 1 FROM proposal_version_security WHERE proposal_id=? AND merchant_id=? AND (author_user_id=? OR author_identity_id=?)',(p['proposal_id'],p['merchant_id'],a['user_id'],identity)).fetchone()): return False
        if level==2:
            return role=='OWNER' and len(aa)==1 and aa[0]['approval_level']==1 and aa[0]['identity_id'] is not None and aa[0]['approver_id']!=a['user_id'] and aa[0]['identity_id']!=identity
        return role in ('OWNER','ACCOUNTANT') and not aa
    def l2_availability(c,p,s,aa):
        # Count independent eligible identities, not accounts or current sessions.
        # Reuse the exact approval predicate; no identity identifiers leave the API.
        if p['status'] != 'PENDING_L2':
            return None
        candidates=c.execute('''SELECT m.user_id,m.role,i.identity_id
            FROM merchant_memberships m JOIN users u ON u.user_id=m.user_id
            JOIN demo_verified_identities i ON i.user_id=m.user_id
            WHERE m.merchant_id=? AND m.role='OWNER' AND m.is_active=1
              AND u.is_active=1''',(p['merchant_id'],)).fetchall()
        return len({x['identity_id'] for x in candidates if x['identity_id']
                    and eligible(c,p,s,aa,{'user_id':x['user_id']},x['role'],x['identity_id'],2)})
    def assigned_owner(c,p,s,a,role):
        return role=='OWNER' and c.execute('SELECT 1 FROM demo_owner_assignments WHERE merchant_id=? AND owner_group=? AND user_id=? AND is_active=1',(p['merchant_id'],s['default_owner'],a['user_id'])).fetchone() is not None
    def confirmation(c,p):
        return c.execute('SELECT * FROM owner_confirmations WHERE merchant_id=? AND proposal_id=? AND proposal_version=?',(p['merchant_id'],p['proposal_id'],p['proposal_version'])).fetchone()
    def approved_pack(c,p,s):
        aa=approvals(c,p); required=levels(p)
        if p['status']!='APPROVED' or len(aa)!=required or [x['approval_level'] for x in aa]!=list(range(1,required+1)) or any(not x['identity_id'] for x in aa) or len({x['identity_id'] for x in aa})!=required or len({x['approver_id'] for x in aa})!=required:
            return None
        try: refs=json.loads(s['evidence_refs'])
        except (ValueError,TypeError): return None
        if not isinstance(refs,list) or not all(isinstance(x,str) for x in refs): return None
        row=detail(p['merchant_id'],p['order_id'])
        if proposal_evidence_refs(row,p['merchant_id'],p['order_id']) != refs: return None
        return pack_data(p,row,refs,required)
    def view(c,p,s,a,role,identity):
        aa=approvals(c,p); r=dict(p); confirmed=confirmation(c,p); assigned=assigned_owner(c,p,s,a,role)
        for k in ('impacts_books','is_customer_money','insufficient_data'): r[k]=bool(r[k])
        r.update(finding_id=None,creation_source=s['creation_source'],default_owner=s['default_owner'],owner_confirmed=confirmed is not None,approval_levels=levels(p),linked_source_ids=json.loads(s['evidence_refs']),approvals=[{k:v for k,v in dict(x).items() if k not in ('identity_id','merchant_id')} for x in aa],can_approve_l1=eligible(c,p,s,aa,a,role,identity,1),can_approve_l2=eligible(c,p,s,aa,a,role,identity,2),can_export_evidence=approved_pack(c,p,s) is not None,can_record_execution=bool(assigned and confirmed and confirmed['user_id']==a['user_id'] and confirmed['identity_id']==identity and p['status']=='APPROVED'),can_confirm_owner=bool(assigned and not confirmed and p['status']=='APPROVED'))
        checker_count=l2_availability(c,p,s,aa)
        r.update(eligible_l2_checker_count=checker_count,
                 l2_checker_available=None if checker_count is None else checker_count>0,
                 display_status='PENDING_SECOND_APPROVER' if checker_count==0 else p['status'])
        link=c.execute('SELECT investigation_id FROM proposal_investigations WHERE merchant_id=? AND proposal_id=?',(p['merchant_id'],p['proposal_id'])).fetchone()
        r['investigation_id']=link['investigation_id'] if link and p['proposal_version']==1 else None
        return r
    def audit(c,p,s,a,role,identity,event,old,reason=None):
        aid=uid('AUD'); aa={x['approval_level']:x for x in approvals(c,p)}
        c.execute('''INSERT INTO audit_logs(audit_id,merchant_id,actor_id,actor_role,event_type,entity_type,entity_id,proposal_id,proposal_version,old_status,new_status,linked_source_ids,created_at,reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(aid,p['merchant_id'],a['user_id'],role,event,'PROPOSAL',p['proposal_id'],p['proposal_id'],p['proposal_version'],old,p['status'],s['evidence_refs'],now(),reason))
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
        closure=body.intent=='MARK_NO_ACTION'
        if body.intent not in ('RULE_ACTION','MARK_NO_ACTION') or (closure and body.investigation_id is not None) or body.finding_id is not None or (closure and body.reason not in CLOSURE_REASONS) or (not closure and body.reason is not None):
            fail(422,'VALIDATION_ERROR','Invalid proposal intent or reason')
        r=detail(mid,body.order_id)
        refs=proposal_evidence_refs(r,mid,body.order_id)
        if refs is None: fail(409,'INSUFFICIENT_EVIDENCE','Action not eligible for proposal')
        amount=r['action_amount_vnd']; books=r['impacts_books']
        with transaction(mid,a) as (c,role,identity):
            if c.execute("SELECT 1 FROM proposals WHERE merchant_id=? AND order_id=? AND status NOT IN ('REJECTED','CLOSED_NO_ACTION')",(mid,body.order_id)).fetchone(): fail(409,'INVALID_STATE','Proposal already exists')
            if body.investigation_id is not None:
                from api.investigations import proposal_link
                proposal_link(c,mid,body.order_id,body.investigation_id,r,fail)
            pid=uid('PRP'); t=now()
            c.execute('''INSERT INTO proposals(proposal_id,merchant_id,order_id,action_type,title,explanation,amount_vnd,impacts_books,is_customer_money,confidence_level,created_by,created_at,updated_at,reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(pid,mid,body.order_id,'MARK_NO_ACTION' if closure else r['action_type'],r['root_cause_code'],'Manual no-action proposal' if closure else 'System-generated rule action',amount,int(books),int(bool(r['is_customer_money'])),r['confidence_level'],a['user_id'],t,t,body.reason))
            c.execute('INSERT INTO proposal_version_security(proposal_id,merchant_id,proposal_version,creation_source,author_identity_id,evidence_refs,default_owner,author_user_id) VALUES (?,?,?,?,?,?,?,?)',(pid,mid,1,'MANUAL_CREATED' if closure else 'SYSTEM_GENERATED',identity if closure else None,json.dumps(refs),r['default_owner'],a['user_id'] if closure else None))
            if body.investigation_id is not None:
                c.execute('INSERT INTO proposal_investigations VALUES (?,?,?,?)',(pid,mid,body.order_id,body.investigation_id))
            p,s=load(c,mid,pid); audit(c,p,s,a,role,identity,'PROPOSAL_CREATED',None,body.reason); return view(c,p,s,a,role,identity)
    def change(mid,pid,body,a,approval=False):
        with transaction(mid,a) as (c,role,identity):
            p,s=load(c,mid,pid); old=p['status']
            if body.expected_version!=p['proposal_version']: fail(409,'VERSION_CONFLICT','Reload proposal')
            if approval:
                lv=body.approval_level
                if lv not in (1,2): fail(422,'VALIDATION_ERROR','Invalid approval level')
                aa=approvals(c,p)
                if not eligible(c,p,s,aa,a,role,identity,lv): fail(409,'APPROVAL_CONFLICT','Approval not permitted')
                aid=uid('APR')
                c.execute('''INSERT INTO proposal_approvals(approval_id,proposal_id,merchant_id,proposal_version,approval_level,approver_id,approver_role,approved_at) VALUES (?,?,?,?,?,?,?,?)''',(aid,pid,mid,p['proposal_version'],lv,a['user_id'],role,now()))
                c.execute('INSERT INTO approval_identity_history VALUES (?,?)',(aid,identity))
                target='PENDING_L2' if lv==1 and levels(p)==2 else ('CLOSED_NO_ACTION' if p['action_type']=='MARK_NO_ACTION' else 'APPROVED'); event='PROPOSAL_APPROVED_L'+str(lv)
            else:
                if old!='PROPOSED' or p['insufficient_data'] or p['confidence_level']=='LOW': fail(409,'INVALID_STATE','Cannot submit proposal')
                if p['action_type']=='MARK_NO_ACTION' and p['reason'] not in CLOSURE_REASONS: fail(409,'INVALID_STATE','Confirm closure reason in a new revision')
                target='PENDING_L1'; event='PROPOSAL_SUBMITTED'
            c.execute('UPDATE proposals SET status=?,updated_at=? WHERE proposal_id=? AND merchant_id=?',(target,now(),pid,mid))
            p,s=load(c,mid,pid); audit(c,p,s,a,role,identity,event,old,p['reason'] if p['action_type']=='MARK_NO_ACTION' else None); return view(c,p,s,a,role,identity)
    @app.post(path+'/{proposal_id}/submit')
    def submit(proposal_id:str,body:Version,mid=Depends(scoped),a=Depends(actor)): return change(mid,proposal_id,body,a)
    @app.post(path+'/{proposal_id}/approvals')
    def approve(proposal_id:str,body:Approve,mid=Depends(scoped),a=Depends(actor)): return change(mid,proposal_id,body,a,True)


    # Until the dedicated PII service is installed, persist only reviewed reason text.
    reasons={'Evidence needs verification','Incorrect proposed action','Additional review required','Rechecked source evidence'}
    def lifecycle(mid,pid,body,a,operation):
        reason=body.reason.strip()
        if reason not in reasons|CLOSURE_REASONS: fail(422,'VALIDATION_ERROR','Select a supported review reason')
        with transaction(mid,a) as (c,role,identity):
            p,s=load(c,mid,pid); old=p['status']; version=p['proposal_version']
            if body.expected_version!=version: fail(409,'VERSION_CONFLICT','Reload proposal')
            if operation in ('reject','return-for-revision'):
                if reason not in reasons: fail(422,'VALIDATION_ERROR','Select a supported review reason')
                lv=1 if old=='PENDING_L1' else 2 if old=='PENDING_L2' else 0
                if not lv or not eligible(c,p,s,approvals(c,p),a,role,identity,lv):
                    fail(409,'INVALID_STATE','Review decision not permitted')
                target='REJECTED' if operation=='reject' else 'PROPOSED'
                next_version=version if operation=='reject' else version+1
                source=s['creation_source']; author_identity=s['author_identity_id']; author_user=s['author_user_id']; refs=s['evidence_refs']; owner=s['default_owner']
                c.execute('UPDATE proposals SET status=?,proposal_version=?,reason=?,updated_at=? WHERE merchant_id=? AND proposal_id=?',(target,next_version,reason,now(),mid,pid))
            else:
                if old!='PROPOSED': fail(409,'INVALID_STATE','Only draft proposals can be revised')
                closure=p['action_type']=='MARK_NO_ACTION'
                if reason not in (CLOSURE_REASONS if closure else reasons): fail(422,'VALIDATION_ERROR','Select a supported revision reason')
                r=detail(mid,p['order_id'])
                refs_list=proposal_evidence_refs(r,mid,p['order_id'])
                if refs_list is None: fail(409,'INSUFFICIENT_EVIDENCE','Action not eligible for proposal')
                if p['reason']==reason: fail(409,'INVALID_STATE','Revision must change draft content')
                next_version=version+1; source='MANUAL_CREATED'; author_identity=identity; author_user=a['user_id']; refs=json.dumps(refs_list); owner=r['default_owner']
                c.execute('''UPDATE proposals SET action_type=?,title=?,amount_vnd=?,impacts_books=?,is_customer_money=?,confidence_level=?,reason=?,proposal_version=?,updated_at=? WHERE merchant_id=? AND proposal_id=?''',('MARK_NO_ACTION' if closure else r['action_type'],r['root_cause_code'],r['action_amount_vnd'],int(r['impacts_books']),int(bool(r['is_customer_money'])),r['confidence_level'],reason,next_version,now(),mid,pid))
            if next_version!=version:
                c.execute('INSERT INTO proposal_version_security(proposal_id,merchant_id,proposal_version,creation_source,author_identity_id,evidence_refs,default_owner,author_user_id) VALUES (?,?,?,?,?,?,?,?)',(pid,mid,next_version,source,author_identity,refs,owner,author_user))
            p,s=load(c,mid,pid)
            audit(c,p,s,a,role,identity,{'reject':'PROPOSAL_REJECTED','return-for-revision':'PROPOSAL_RETURNED','revise':'PROPOSAL_REVISED'}[operation],old,reason)
            return view(c,p,s,a,role,identity)
    @app.post(path+'/{proposal_id}/reject')
    def reject(proposal_id:str,body:Reason,mid=Depends(scoped),a=Depends(actor)): return lifecycle(mid,proposal_id,body,a,'reject')
    @app.post(path+'/{proposal_id}/return-for-revision')
    def return_for_revision(proposal_id:str,body:Reason,mid=Depends(scoped),a=Depends(actor)): return lifecycle(mid,proposal_id,body,a,'return-for-revision')
    @app.post(path+'/{proposal_id}/revise')
    def revise(proposal_id:str,body:Reason,mid=Depends(scoped),a=Depends(actor)): return lifecycle(mid,proposal_id,body,a,'revise')

    @app.post(path+'/{proposal_id}/confirm-owner')
    def confirm_owner(proposal_id:str,body:Version,mid=Depends(scoped),a=Depends(actor)):
        with transaction(mid,a) as (c,role,identity):
            p,s=load(c,mid,proposal_id)
            if body.expected_version!=p['proposal_version']: fail(409,'VERSION_CONFLICT','Reload proposal')
            if not assigned_owner(c,p,s,a,role): fail(403,'FORBIDDEN','Assigned operational owner required')
            if p['status']!='APPROVED' or p['action_type']=='MARK_NO_ACTION' or confirmation(c,p): fail(409,'INVALID_STATE','Owner confirmation not permitted')
            c.execute('INSERT INTO owner_confirmations VALUES (?,?,?,?,?,?)',(proposal_id,mid,p['proposal_version'],a['user_id'],identity,now()))
            audit(c,p,s,a,role,identity,'DEFAULT_OWNER_CONFIRMED',p['status'])
            return view(c,p,s,a,role,identity)

    @app.post(path+'/{proposal_id}/manual-execution')
    def record_execution(proposal_id:str,body:Execution,mid=Depends(scoped),a=Depends(actor)):
        # Alpha accepts opaque external record UUIDs only; no buyer/account numbers or free text.
        if not re.fullmatch(r'EXT-[0-9a-fA-F]{32}',body.external_ref): fail(422,'VALIDATION_ERROR','Use an opaque external record reference')
        reference='EXT-'+body.external_ref[4:].lower()
        try:
            executed=datetime.fromisoformat(body.executed_at)
            if executed.tzinfo is None or executed>datetime.now(timezone.utc): raise ValueError()
        except (ValueError,TypeError): fail(422,'VALIDATION_ERROR','Invalid execution timestamp')
        with transaction(mid,a) as (c,role,identity):
            p,s=load(c,mid,proposal_id)
            if body.expected_version!=p['proposal_version']: fail(409,'VERSION_CONFLICT','Reload proposal')
            if not assigned_owner(c,p,s,a,role): fail(403,'FORBIDDEN','Assigned operational owner required')
            confirmed=confirmation(c,p)
            if p['status']!='APPROVED' or not confirmed or confirmed['user_id']!=a['user_id'] or confirmed['identity_id']!=identity or executed<datetime.fromisoformat(confirmed['confirmed_at']): fail(409,'INVALID_STATE','Confirmed owner and approved proposal required')
            if c.execute('SELECT 1 FROM proposals WHERE merchant_id=? AND external_ref=?',(mid,reference)).fetchone(): fail(409,'INVALID_STATE','External reference already recorded')
            c.execute('UPDATE proposals SET status=?,executed_by=?,executed_at=?,external_ref=?,updated_at=? WHERE merchant_id=? AND proposal_id=?',('EXECUTED',a['user_id'],executed.isoformat(),reference,now(),mid,proposal_id))
            p,s=load(c,mid,proposal_id)
            audit(c,p,s,a,role,identity,'MANUAL_EXECUTION_RECORDED','APPROVED')
            return view(c,p,s,a,role,identity)

    @app.post(path+'/{proposal_id}/evidence-pack')
    def export_evidence(proposal_id:str,body:EvidenceExport,mid=Depends(scoped),a=Depends(actor)):
        with transaction(mid,a) as (c,role,identity):
            p,s=load(c,mid,proposal_id)
            if body.expected_version!=p['proposal_version']: fail(409,'VERSION_CONFLICT','Reload proposal')
            pack=approved_pack(c,p,s)
            if pack is None: fail(409,'INVALID_STATE','Approved proposal with verified evidence required')
            response=pack if body.format=='json' else csv_response([{**pack,**e} for e in pack['evidence']],PACK_FIELDS+['source_table','record_id','evidence_ref','source_found','source_record_count','facts','source_values','source_lines'],'niche-evidence.csv')
            audit(c,p,s,a,role,identity,'EXPORT_EVIDENCE_PACK',p['status'])
            return response
    if snapshot is not None:
        @app.post(base+'/{merchant_id}/exports/orders')
        def export_orders(body:OrdersExport,mid=Depends(scoped),a=Depends(actor)):
            rows,report=snapshot(mid)
            with transaction(mid,a) as (c,role,identity):
                try: projected=order_rows(mid,rows,report)
                except ValueError: fail(409,'INSUFFICIENT_EVIDENCE','Invalid cash or order projection')
                response=csv_response(projected,ORDER_FIELDS,'niche-orders.csv')
                def log(event,kind,eid,refs):
                    aid=uid('AUD')
                    c.execute('INSERT INTO audit_logs(audit_id,merchant_id,actor_id,actor_role,event_type,entity_type,entity_id,linked_source_ids,created_at) VALUES (?,?,?,?,?,?,?,?,?)',(aid,mid,a['user_id'],role,event,kind,eid,json.dumps(refs),now()))
                    c.execute('INSERT INTO approval_audit_context VALUES (?,?,?,?,?,?,?)',(aid,identity,None,None,None,None,'BA-1.2'))
                log('EXPORT_ORDERS','MERCHANT',mid,[])
                for anchor in report['cash_csv_anchors']:
                    parent=anchor['parent_finding_id']
                    if not c.execute("SELECT 1 FROM audit_logs WHERE merchant_id=? AND event_type='CASH_ANCHOR_ALLOCATED' AND entity_id=?",(mid,parent)).fetchone():
                        log('CASH_ANCHOR_ALLOCATED','CASH_FINDING',parent,[parent,anchor['order_id']])
                return response

if __name__=='__main__':
    setup()
    print('Governance alpha tables and synthetic demo identities ready. No real identity verification.')
