"""Read-only local Alpha smoke checks; start the backend before running.
No tokens, buyer data, or response bodies are printed. No financial writes.
"""
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8000'
CASES = (
    ('MCH-018', 'USR-001', 'ORD-00047', 'CLAIM', 418460, 418460, 1, 4),
    ('MCH-011', 'USR-004', 'ORD-00373', 'REFUND', 931000, -922807, 2, 11),
    ('MCH-018', 'USR-001', 'ORD-02186', 'NO_ACTION_WAIT', None, 0, 0, 4),
    ('MCH-011', 'USR-004', 'ORD-01255', 'JOURNAL_CORRECTION', 2940, 0, 2, 10),
)


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def main():
    sessions = json.loads((ROOT / '.env.niche_sessions.json').read_text(encoding='utf-8'))
    tokens = {row['user_id']: token for token, row in sessions.items()}

    def get(path, user=None, expected=200):
        headers = {'Authorization': 'Bearer ' + tokens[user]} if user else {}
        response = requests.get(BASE + path, headers=headers, timeout=180)
        require(response.status_code == expected, f'{path}: expected {expected}, received {response.status_code}')
        return response.json()

    require(get('/health').get('status') == 'ok', 'Health check failed')
    print('PASS health')
    for mid, user in [('MCH-018', 'USR-001'), ('MCH-011', 'USR-004')]:
        require(get('/api/v1/me', user).get('user_id') == user, 'Wrong authenticated actor')
        result = get('/api/v1/merchants/' + mid + '/summary', user)
        require(result.get('merchant_id') == mid and result.get('total_orders') == 59, 'Wrong merchant summary')
        print(f'PASS {mid} session and summary')
    for mid, user, oid, action, amount, exposure, levels, count in CASES:
        path = f'/api/v1/merchants/{mid}/orders/{oid}'
        order = get(path, user)
        evidence = get(path + '/evidence', user)
        require((order.get('action_type'), order.get('action_amount_vnd'), order.get('open_exposure_vnd'), order.get('approval_levels')) == (action, amount, exposure, levels), f'{oid}: unexpected engine facts')
        require(len(evidence) == count and all(e.get('source_found') is True and e.get('merchant_id') == mid and e.get('order_id') == oid and e.get('evidence_ref') for e in evidence), f'{oid}: evidence mismatch')
        print(f'PASS {oid}: {count} evidence records')
    get('/api/v1/me', expected=401)
    get('/api/v1/merchants/MCH-011/summary', 'USR-001', 403)
    get('/api/v1/rm/merchants/MCH-018/diagnostics?scope=VERIFIED_REVENUE', 'USR-RM-001', 403)
    print('PASS 401 / cross-merchant 403 / RM no-consent 403')
    print('BACKEND ALPHA SMOKE PASS')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Do not print arbitrary exceptions or response bodies.
        print('BACKEND ALPHA SMOKE FAILED:', str(exc) if type(exc) is RuntimeError else type(exc).__name__, file=sys.stderr)
        sys.exit(1)
