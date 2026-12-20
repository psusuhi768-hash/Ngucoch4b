"""External AI consent contract: no provider call, isolated application state."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.consent import (
    AI_BASE_URL, AI_MODEL, AI_PROVIDER, AI_PURPOSE, AI_SCOPE, AI_TERMS_VERSION,
    PURPOSE, RM_USER, TERMS_VERSION, setup,
)
from api.read_api import create_app
from database.connection import get_connection
from database.seed import seed_demo_data

M = '/api/v1/merchants/MCH-018'
P = M + '/external-ai-consents'
R = '/api/v1/rm/merchants/MCH-018/diagnostics?scope=VERIFIED_REVENUE'


def headers(i):
    return {'Authorization': 'Bearer ' + str(i) * 43} if i else {}


def future():
    return (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()


def grant_body(**overrides):
    return dict(
        opt_in=True, consent_purpose=AI_PURPOSE, consent_text_version=AI_TERMS_VERSION,
        data_scope=[AI_SCOPE], expiry=future(),
        provider=AI_PROVIDER, model=AI_MODEL, base_url=AI_BASE_URL,
    ) | overrides


def auth_body(**overrides):
    return dict(order_id='ORD-00047', provider=AI_PROVIDER,
                model=AI_MODEL, base_url=AI_BASE_URL) | overrides


class ExternalAIConsentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'app.sqlite'
        sessions = Path(temp.name) / 'sessions.json'
        seed_demo_data(self.db)
        setup(self.db)
        sessions.write_text(json.dumps({
            str(i)*43: {'user_id': user, 'expires_at': future()}
            for i, user in [(1, 'USR-001'), (2, 'USR-002'), (3, 'USR-003'),
                            (4, 'USR-004'), (5, 'USR-005'), (6, 'USR-006'), (7, RM_USER)]
        }), encoding='utf-8')
        # Only isolated tests enable the candidate policy; no provider is invoked.
        env = patch.dict(os.environ, {'NICHE_EXTERNAL_AI_CONSENT_ENABLED': 'true',
                                      'ENABLE_LIVE_LLM': 'false',
                                      'LLM_DATA_PROCESSING_CONSENT': 'false'})
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(create_app(self.db, sessions), raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def post(self, path, body, i=2, code=200):
        r = self.client.post(path, json=body, headers=headers(i))
        self.assertEqual(r.status_code, code, r.text)
        self.assertEqual(r.headers['cache-control'], 'no-store')
        return r.json()

    def get(self, path, i=2, code=200):
        r = self.client.get(path, headers=headers(i))
        self.assertEqual(r.status_code, code, r.text)
        return r.json()

    def grant(self, **kw):
        return self.post(P, grant_body(**kw), code=201)

    def authorize(self, **kw):
        return self.post(P+'/authorize', auth_body(**kw))

    def audit(self):
        return self.get(M+'/audit')

    def sql(self, statement, params=()):
        conn = get_connection(self.db)
        try:
            with conn:
                conn.execute(statement, params)
        finally:
            conn.close()

    def test_default_off_and_explicit_opt_in_required(self):
        os.environ.pop('NICHE_EXTERNAL_AI_CONSENT_ENABLED', None)
        self.assertEqual(self.get(P), [])
        self.assertEqual(self.post(P, grant_body(), code=403)['error']['code'], 'EXTERNAL_AI_DISABLED')
        self.assertEqual(self.post(P+'/authorize', auth_body(), code=403)['error']['code'], 'EXTERNAL_AI_DISABLED')
        self.assertEqual(self.audit(), [])
        os.environ['NICHE_EXTERNAL_AI_CONSENT_ENABLED'] = 'true'
        self.post(P, grant_body(opt_in=False), code=422)
        self.assertEqual(self.get(P), [])

    def test_authentication_role_and_merchant_isolation(self):
        for i, code in [(None, 401), (1, 403), (4, 403), (5, 403), (7, 403)]:
            with self.subTest(actor=i):
                self.get(P, i, code)
                self.post(P, grant_body(), i, code)
                self.post(P+'/authorize', auth_body(), i, code)
        self.post(P+'?merchant_id=MCH-011', grant_body(), code=403)
        self.assertEqual(self.audit(), [])

    def test_strict_purpose_scope_terms_recipient_and_expiry(self):
        for name, val in [
            ('opt_in', 'true'), ('opt_in', False), ('consent_purpose', PURPOSE),
            ('consent_text_version', TERMS_VERSION), ('data_scope', []),
            ('data_scope', [AI_SCOPE, AI_SCOPE]), ('data_scope', ['VERIFIED_REVENUE']),
            ('data_scope', ['AI_EXPLANATION']), ('data_scope', ['LLM_PROCESSING']),
            ('data_scope', [AI_SCOPE, 'CHANNEL_DIAGNOSTICS']),
            ('expiry', '2020-01-01T00:00:00+00:00'), ('expiry', '2099-01-01T00:00:00'),
            ('expiry', 'bad'), ('provider', 'Other'), ('model', 'other'),
            ('base_url', 'https://example.invalid/v1/chat/completions'),
            ('merchant_id', 'MCH-011'),
        ]:
            with self.subTest(field=name, value=val):
                self.post(P, grant_body(**{name: val}), code=422)
        self.assertEqual(self.get(P), [])
        self.assertEqual(self.audit(), [])

    def test_grant_authorize_audit_and_withdraw(self):
        record = self.grant()
        cid = record['consent_id']
        self.assertEqual(record['consented_by'], 'USR-002')
        self.assertEqual(record['data_scope'], [AI_SCOPE])
        self.assertEqual(record['consent_purpose'], AI_PURPOSE)
        self.assertEqual(record['consent_text_version'], AI_TERMS_VERSION)
        self.assertEqual(record['status'], 'GRANTED')
        self.assertEqual(self.get(P), [record])
        self.post(P, grant_body(), code=409)
        # A different currently authenticated owner of that same merchant may use it.
        auth = self.post(P+'/authorize', auth_body(), i=3)
        self.assertEqual(auth['authorized'], True)
        self.assertEqual(auth['merchant_id'], 'MCH-018')
        self.assertEqual(auth['order_id'], 'ORD-00047')
        self.assertEqual(auth['consent_id'], cid)
        self.assertEqual(auth['provider'], AI_PROVIDER)
        self.assertEqual(auth['model'], AI_MODEL)
        self.assertEqual(auth['base_url'], AI_BASE_URL)
        self.assertNotIn('evidence', auth)
        self.assertNotIn('action_amount_vnd', auth)
        self.post(P+'/'+cid+'/withdraw', {}, i=1, code=403)
        self.post(P+'/'+cid+'/withdraw', {}, i=5, code=403)
        self.assertEqual(self.post(P+'/'+cid+'/withdraw', {}, i=3)['status'], 'WITHDRAWN')
        self.assertEqual(self.post(P+'/authorize', auth_body(), code=403)['error']['code'], 'CONSENT_REQUIRED')
        self.post(P+'/'+cid+'/withdraw', {}, code=409)
        logs = self.audit()
        self.assertEqual([r['event_type'] for r in logs], [
            'EXTERNAL_AI_CONSENT_GRANTED', 'EXTERNAL_AI_PROCESSING_AUTHORIZED', 'EXTERNAL_AI_CONSENT_WITHDRAWN'
        ])
        a = logs[1]
        self.assertEqual(a['audit_id'], auth['authorization_id'])
        self.assertEqual(a['actor_id'], 'USR-003')
        self.assertEqual(a['linked_source_ids'], [cid, 'ORD-00047'])
        self.assertEqual(a['consent_id'], cid)
        self.assertNotEqual(self.grant()['consent_id'], cid)

    def test_no_consent_and_no_caching_across_policy_disable(self):
        self.assertEqual(self.post(P+'/authorize', auth_body(), code=403)['error']['code'], 'CONSENT_REQUIRED')
        record = self.grant()
        self.authorize()
        os.environ['NICHE_EXTERNAL_AI_CONSENT_ENABLED'] = 'false'
        self.assertEqual(self.post(P+'/authorize', auth_body(), code=403)['error']['code'], 'EXTERNAL_AI_DISABLED')
        # Revocation and history are not disabled by the global policy switch.
        self.assertEqual(self.get(P)[0]['status'], 'GRANTED')
        self.assertEqual(self.post(P+'/'+record['consent_id']+'/withdraw', {})['status'], 'WITHDRAWN')
        os.environ['NICHE_EXTERNAL_AI_CONSENT_ENABLED'] = 'true'
        self.post(P+'/authorize', auth_body(), code=403)

    def test_order_scope_and_recipient_are_checked_for_every_authorization(self):
        self.grant()
        self.post(P+'/authorize', auth_body(order_id='ORD-00373'), code=404)
        self.post(P+'/authorize', auth_body(order_id=''), code=422)
        self.post(P+'/authorize?merchant_id=MCH-011', auth_body(), code=403)
        self.post(P+'/authorize', auth_body(model='other'), code=422)
        self.post(P+'/authorize', auth_body(base_url='https://example.invalid'), code=422)
        self.post(P+'/authorize', auth_body(provider='Other'), code=422)
        self.post(P+'/authorize', auth_body(merchant_id='MCH-011'), code=422)
        self.post(P+'/authorize', auth_body(), i=1, code=403)
        self.assertEqual([a['event_type'] for a in self.audit()], ['EXTERNAL_AI_CONSENT_GRANTED'])

    def test_rm_and_external_ai_are_separate_both_directions(self):
        old = dict(opt_in=True, consent_purpose=PURPOSE, consent_text_version=TERMS_VERSION,
                   data_scope=['VERIFIED_REVENUE'], expiry=future())
        rm = self.post(M+'/consents', old, code=201)
        self.post(P+'/authorize', auth_body(), code=403)
        self.post(M+'/consents', {**old, 'data_scope':[AI_SCOPE]}, code=422)
        ai = self.grant()
        self.assertEqual([x['consent_id'] for x in self.get(M+'/consents')], [rm['consent_id']])
        self.assertEqual([x['consent_id'] for x in self.get(P)], [ai['consent_id']])
        self.post(M+'/consents/'+ai['consent_id']+'/withdraw', {}, code=404)
        self.post(P+'/'+rm['consent_id']+'/withdraw', {}, code=404)
        self.assertEqual(self.get(R, i=7)['scope'], 'VERIFIED_REVENUE')
        self.post(M+'/consents/'+rm['consent_id']+'/withdraw', {})
        self.get(R, i=7, code=403)
        self.authorize()  # RM withdrawal does not revoke the separate AI consent.
        self.post(P+'/'+ai['consent_id']+'/withdraw', {})
        self.post(P+'/authorize', auth_body(), code=403)

    def test_expired_wrong_version_malformed_scope_and_inactive_grantor_block(self):
        # Simulate historical records without altering immutable consent rows.
        for cid, version, scopes, ts, expiry in [
            ('CST-expired', AI_TERMS_VERSION, [AI_SCOPE],
             '2020-01-01T00:00:00+00:00', '2020-01-02T00:00:00+00:00'),
            ('CST-old-terms', 'old', [AI_SCOPE],
             '2020-01-01T00:00:00+00:00', future()),
            ('CST-mixed-scope', AI_TERMS_VERSION, [AI_SCOPE, 'VERIFIED_REVENUE'],
             '2020-01-01T00:00:00+00:00', future()),
            ('CST-future-grant', AI_TERMS_VERSION, [AI_SCOPE],
             '2099-01-01T00:00:00+00:00', '2099-01-02T00:00:00+00:00'),
        ]:
            self.sql(
                'INSERT INTO merchant_consents(consent_id,merchant_id,consented_by,role,timestamp,consent_purpose,consent_text_version,data_scope,expiry) VALUES (?,?,?,?,?,?,?,?,?)',
                (cid, 'MCH-018', 'USR-002', 'OWNER', ts, AI_PURPOSE, version, json.dumps(scopes), expiry),
            )
        self.post(P+'/authorize', auth_body(), code=403)
        self.grant()
        self.sql("UPDATE merchant_memberships SET is_active=0 WHERE user_id='USR-002' AND merchant_id='MCH-018'")
        self.post(P+'/authorize', auth_body(), i=2, code=403)
        self.post(P+'/authorize', auth_body(), i=3, code=403)

    def test_grant_and_withdraw_audit_transactions_roll_back(self):
        self.sql("CREATE TRIGGER fail_ai_grant BEFORE INSERT ON audit_logs WHEN NEW.event_type='EXTERNAL_AI_CONSENT_GRANTED' BEGIN SELECT RAISE(ABORT,'test'); END")
        self.post(P, grant_body(), code=409)
        self.assertEqual(self.get(P), [])
        self.sql('DROP TRIGGER fail_ai_grant')
        record = self.grant()
        self.sql("CREATE TRIGGER fail_ai_withdraw BEFORE INSERT ON audit_logs WHEN NEW.event_type='EXTERNAL_AI_CONSENT_WITHDRAWN' BEGIN SELECT RAISE(ABORT,'test'); END")
        self.post(P+'/'+record['consent_id']+'/withdraw', {}, code=409)
        self.assertEqual(self.get(P)[0]['status'], 'GRANTED')
        self.assertEqual(len(self.audit()), 1)

    def test_authorization_audit_failure_fails_closed(self):
        self.grant()
        self.sql("CREATE TRIGGER fail_ai_auth BEFORE INSERT ON audit_logs WHEN NEW.event_type='EXTERNAL_AI_PROCESSING_AUTHORIZED' BEGIN SELECT RAISE(ABORT,'test'); END")
        denied = self.post(P+'/authorize', auth_body(), code=409)
        self.assertNotIn('authorized', denied)
        self.assertEqual(len(self.audit()), 1)

if __name__ == '__main__':
    unittest.main()
