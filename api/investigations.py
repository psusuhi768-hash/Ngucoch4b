"""Alpha investigation persistence: server-derived facts, no raw AI prose or prompts."""
import json
import sqlite3
from contextlib import contextmanager
from typing import Literal
from fastapi import Depends
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr
from database.connection import APP_DB_PATH, get_connection
from api.governance import now, uid

TEMPLATE_VERSION = 'NICHE-SERVER-TEMPLATE-1.0'
MODEL_VERSION = 'NONE'
RULE_VERSION = 'BA-1.2'
SCHEMA = '''
CREATE TABLE IF NOT EXISTS investigations (
 investigation_id TEXT PRIMARY KEY, merchant_id TEXT NOT NULL, order_id TEXT NOT NULL,
 created_by TEXT NOT NULL, created_at TEXT NOT NULL, payload_json TEXT NOT NULL,
 UNIQUE(investigation_id,merchant_id,order_id),
 FOREIGN KEY(created_by,merchant_id) REFERENCES merchant_memberships(user_id,merchant_id)
);
CREATE INDEX IF NOT EXISTS idx_investigation_order ON investigations(merchant_id,order_id,created_at);
CREATE TABLE IF NOT EXISTS proposal_investigations (
 proposal_id TEXT PRIMARY KEY, merchant_id TEXT NOT NULL, order_id TEXT NOT NULL,
 investigation_id TEXT NOT NULL,
 FOREIGN KEY(proposal_id,merchant_id) REFERENCES proposals(proposal_id,merchant_id),
 FOREIGN KEY(investigation_id,merchant_id,order_id) REFERENCES investigations(investigation_id,merchant_id,order_id)
);
'''


def install(c):
    # Called from existing governance setup; no destructive migration.
    for sql in SCHEMA.split(';'):
        if sql.strip(): c.execute(sql)
    c.execute('''CREATE TRIGGER IF NOT EXISTS proposal_investigations_scope_guard BEFORE INSERT ON proposal_investigations
        WHEN NOT EXISTS(SELECT 1 FROM proposals p WHERE p.proposal_id=NEW.proposal_id AND p.merchant_id=NEW.merchant_id AND p.order_id=NEW.order_id AND p.proposal_version=1)
        BEGIN SELECT RAISE(ABORT,'Investigation proposal scope mismatch'); END''')
    for table, key in [('investigations','investigation_id'),('proposal_investigations','proposal_id')]:
        for op in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable investigation history'); END")
        c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_replace BEFORE INSERT ON {table} WHEN EXISTS(SELECT 1 FROM {table} WHERE {key}=NEW.{key}) BEGIN SELECT RAISE(ABORT,'Immutable investigation history'); END")


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    cited_ids: list[StrictStr] | None = Field(default=None, max_length=200)
    action_type: StrictStr | None = None
    action_amount_vnd: StrictInt | None = None
    validation_status: Literal['FALLBACK'] = 'FALLBACK'
    # Contract's prose and model metadata fields are intentionally not accepted.
    # The backend renders text and records its own template version.


# Server-controlled Vietnamese templates; never embed raw source prose.
ROOT_LABELS = {
    'NONE':'Chưa phát hiện ngoại lệ theo dữ liệu hiện có',
    'IN_TRANSIT':'Đơn còn trong thời hạn đối soát',
    'COD_NOT_REMITTED':'Khoản COD chưa được xác nhận chuyển về',
    'DUPLICATE_CAPTURE':'Phát hiện thu tiền khách hàng trùng',
    'STALE_FEE_SCHEDULE':'Phí ghi sổ khác biểu phí hợp đồng có hiệu lực',
    'CASH_DRAWER_SHORT':'Chênh lệch quỹ tiền mặt cần kiểm tra nội bộ',
}
ACTION_LABELS = {
    'CLAIM':'Chuẩn bị hồ sơ đối soát, chưa gửi claim.',
    'REFUND':'Chuẩn bị đề xuất hoàn tiền, chưa thực hiện hoàn tiền.',
    'JOURNAL_CORRECTION':'Chuẩn bị đề xuất điều chỉnh sổ, chưa ghi bút toán.',
    'PREPARE_DISPUTE_EVIDENCE':'Chuẩn bị chứng từ để rà soát tranh chấp.',
    'REVIEW_CUSTOMER_RECEIVABLE':'Rà soát công nợ khách hàng.',
    'REVIEW_PROVIDER_HOLD':'Rà soát khoản tiền đang bị giữ.',
    'HOLD_AND_VERIFY':'Tạm giữ và xác minh thêm.',
    'INTERNAL_CASH_REVIEW':'Chỉ kiểm tra quỹ nội bộ, không claim bên thứ ba.',
    'NO_ACTION_WAIT':'Tiếp tục chờ, không tạo đề xuất hay yêu cầu duyệt.',
}
PROPOSAL_ACTIONS = frozenset(ACTION_LABELS)-{'NO_ACTION_WAIT','INTERNAL_CASH_REVIEW'}


def refs_for(row):
    """Only canonical verified references scoped to the current order."""
    refs = set()
    for e in row.get('evidence', []):
        ref = e.get('evidence_ref')
        if (e.get('source_found') is True and e.get('merchant_id') == row['merchant_id']
            and e.get('order_id') == row['order_id'] and isinstance(ref,str)
            and ref == f"{e.get('source_table')}:{e.get('record_id')}"):
            refs.add(ref)
    return sorted(refs)


def derive(row, refs):
    action = row.get('action_type')
    amount = row.get('action_amount_vnd')
    confidence = row.get('confidence_level')
    root = row.get('root_cause_code')
    full_refs = refs_for(row)
    eligible = (row.get('approval_allowed') is True and row.get('insufficient_data') is False
                and confidence in ('HIGH','MEDIUM') and bool(refs) and refs == full_refs and action in PROPOSAL_ACTIONS
                and type(amount) is int and not row.get('kpi_excluded')
                and row.get('status') not in ('MATCHED','IN_TRANSIT','NEEDS_REVIEW','OPERATIONAL_ALERT'))
    summary = ROOT_LABELS.get(root,'Cần rà soát nguyên nhân theo kết quả Rule Engine.')
    parts = []
    for key,label in [('expected_net_vnd','Net theo hợp đồng'),('actual_received_vnd','Tiền nhận đã xác định'),
                      ('open_exposure_vnd','Exposure có dấu'),('action_amount_vnd','Số tiền đề xuất')]:
        value = row.get(key)
        if type(value) is int: parts.append(f'{label}: {value:,} VND'.replace(',','.'))
    if root == 'IN_TRANSIT':
        for key,label in [('expected_payout_date','Ngày dự kiến'),('grace_deadline','Hạn grace')]:
            value = row.get(key)
            if isinstance(value,str):
                from datetime import date
                try: parts.append(f'{label}: {date.fromisoformat(value).isoformat()}')
                except ValueError: pass
    if eligible or action in ('NO_ACTION_WAIT','INTERNAL_CASH_REVIEW'):
        parts.append(ACTION_LABELS[action])
    else: parts.append('Chưa đủ điều kiện đề xuất hành động; cần rà soát thêm.')
    missing = []
    if not refs: missing.append('VERIFIED_EVIDENCE_REQUIRED')
    elif refs != full_refs: missing.append('FULL_EVIDENCE_REQUIRED')
    if row.get('insufficient_data') is not False or confidence == 'LOW': missing.append('SOURCE_VERIFICATION_REQUIRED')
    return dict(summary=summary,explanation='; '.join(parts),applied_rule=root,
                cited_ids=refs,action_type=action,action_amount_vnd=amount,
                confidence_level=confidence,missing_information=missing,
                prompt_version=TEMPLATE_VERSION,model_version=MODEL_VERSION,validation_status='FALLBACK',
                root_cause_code=root,order_status=row.get('status'),as_of_date=row.get('as_of_date'),
                open_exposure_vnd=row.get('open_exposure_vnd'),impacts_books=row.get('impacts_books'),
                approval_levels=row.get('approval_levels'),approval_allowed=bool(eligible))


def as_view(row):
    return dict(investigation_id=row['investigation_id'],merchant_id=row['merchant_id'],order_id=row['order_id'],
                created_by=row['created_by'],created_at=row['created_at'],**json.loads(row['payload_json']))


def proposal_link(c, mid, oid, iid, order, fail):
    record=c.execute('SELECT * FROM investigations WHERE investigation_id=? AND merchant_id=? AND order_id=?',(iid,mid,oid)).fetchone()
    if not record: fail(404,'NOT_FOUND','Investigation not found')
    p=json.loads(record['payload_json'])
    current=derive(order,refs_for(order))
    # Linking is optional. A historical or incomplete investigation cannot authorize a proposal.
    keys=('action_type','action_amount_vnd','root_cause_code','order_status','as_of_date','impacts_books','approval_levels','confidence_level')
    if not p['approval_allowed'] or not current['approval_allowed'] or any(p[k]!=current[k] for k in keys) or p['cited_ids'] != current['cited_ids']:
        fail(409,'INSUFFICIENT_EVIDENCE','Investigation no longer supports proposal')


def register(app,db_path,actor,scoped,detail,fail,base):
    path=base+'/{merchant_id}/orders/{order_id}/investigations'
    @contextmanager
    def tx(mid,a):
        c=get_connection(db_path)
        try:
            c.execute('BEGIN IMMEDIATE')
            member=c.execute('''SELECT m.role,i.identity_id FROM merchant_memberships m JOIN users u ON u.user_id=m.user_id
                LEFT JOIN demo_verified_identities i ON i.user_id=u.user_id WHERE m.merchant_id=? AND m.user_id=? AND m.is_active=1 AND u.is_active=1''',(mid,a['user_id'])).fetchone()
            if not member or member['role'] not in ('OWNER','ACCOUNTANT') or not member['identity_id']:
                fail(403,'FORBIDDEN','Access denied')
            yield c,member
            c.commit()
        except sqlite3.IntegrityError:
            c.rollback(); fail(409,'INVALID_STATE','Investigation or audit constraint rejected request')
        except sqlite3.OperationalError:
            c.rollback(); fail(503,'SERVICE_UNAVAILABLE','Investigation database unavailable')
        except BaseException:
            c.rollback(); raise
        finally: c.close()

    @app.post(path,status_code=201)
    def create(order_id:str,body:InvestigationRequest,mid=Depends(scoped),a=Depends(actor)):
        row=detail(mid,order_id)
        refs=refs_for(row)
        if body.cited_ids is not None:
            if len(set(body.cited_ids))!=len(body.cited_ids) or not set(body.cited_ids).issubset(refs):
                fail(422,'VALIDATION_ERROR','Unverified evidence citation')
            refs=sorted(body.cited_ids)
        for field in ('action_type','action_amount_vnd'):
            if field in body.model_fields_set and getattr(body,field)!=row.get(field):
                fail(422,'VALIDATION_ERROR','Action conflicts with Rule Engine')
        payload=derive(row,refs)
        with tx(mid,a) as (c,member):
            iid=uid('INV'); stamp=now(); aid=uid('AUD')
            c.execute('INSERT INTO investigations VALUES (?,?,?,?,?,?)',(iid,mid,order_id,a['user_id'],stamp,json.dumps(payload,ensure_ascii=False,allow_nan=False)))
            c.execute('''INSERT INTO audit_logs(audit_id,merchant_id,actor_id,actor_role,event_type,entity_type,entity_id,new_status,linked_source_ids,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)''',(aid,mid,a['user_id'],member['role'],'INVESTIGATION_RECORDED','INVESTIGATION',iid,'FALLBACK',json.dumps(refs),stamp))
            c.execute('INSERT INTO approval_audit_context VALUES (?,?,?,?,?,?,?)',(aid,member['identity_id'],None,None,None,None,RULE_VERSION))
            return as_view(c.execute('SELECT * FROM investigations WHERE investigation_id=?',(iid,)).fetchone())

    @app.get(path)
    def list_investigations(order_id:str,mid=Depends(scoped),a=Depends(actor)):
        detail(mid,order_id)
        with tx(mid,a) as (c,_):
            return [as_view(r) for r in c.execute('SELECT * FROM investigations WHERE merchant_id=? AND order_id=? ORDER BY created_at,investigation_id',(mid,order_id))]

    @app.get(path+'/{investigation_id}')
    def get_investigation(order_id:str,investigation_id:str,mid=Depends(scoped),a=Depends(actor)):
        detail(mid,order_id)
        with tx(mid,a) as (c,_):
            r=c.execute('SELECT * FROM investigations WHERE merchant_id=? AND order_id=? AND investigation_id=?',(mid,order_id,investigation_id)).fetchone()
            if not r: fail(404,'NOT_FOUND','Investigation not found')
            return as_view(r)
