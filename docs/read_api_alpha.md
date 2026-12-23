# Read API alpha — contract v2.0 subset

Base http://127.0.0.1:8000, prefix /api/v1. Run only locally on the synthetic BTC dataset. This is not production authentication or a complete implementation of API Contract v2.0. Existing 258 tests were confirmed on Dev 1's machine; the 20 new tests were run on a reconstructed checkpoint 2c53252 + phase 7.2, not the full regression.

## Setup on Windows PowerShell

From the project root:

```
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe -m api.demo_sessions
.\.venv\Scripts\python.exe -m uvicorn api.read_api:app --host 127.0.0.1 --port 8000 --no-access-log
```

Demo session file `.env.niche_sessions.json` is ignored by existing `.gitignore` (`.env.*`). Do not commit or share tokens. Generator seeds existing demo DB without replacing it. Tokens are random and expire in 7 days. For expired credentials stop server, manually delete ONLY the session file, and regenerate. Keep private, do not deploy externally. No password login or verified-identity enrollment yet.

In another PowerShell terminal:

```
Invoke-RestMethod http://127.0.0.1:8000/health
$sessions = Get-Content .env.niche_sessions.json -Raw | ConvertFrom-Json
$token = ($sessions.PSObject.Properties | Where-Object { $_.Value.user_id -eq 'USR-001' }).Name
$headers = @{ Authorization = "Bearer $token" }
Invoke-RestMethod http://127.0.0.1:8000/api/v1/me -Headers $headers
Invoke-RestMethod http://127.0.0.1:8000/api/v1/merchants/MCH-018/summary -Headers $headers
```

USR-001 accountant 018, USR-002/003 owners 018, USR-004 accountant 011, USR-005/006 owners 011. Dev 2 should run local backend and generate their own local credentials, not reuse Dev 1's token file. No auth via user_id header. Use Bearer token. Requests without token -> 401; valid MCH-018 token to MCH-011 -> 403. Unavailable orders within authorized shop -> 404.

## Delivered read routes
GET /health, /api/v1/me, /api/v1/merchants; GET /api/v1/merchants/{merchant_id}/summary, /channels, /orders, /exceptions, /watchlist, /manual-review, /orders/{order_id}, /orders/{order_id}/evidence, /cash-alerts. All return direct JSON. Order-list filters channel and root_cause_code exact. First request computes merchant snapshot; subsequent requests use in-memory cache after fresh authorization. Restart to refresh source snapshot. Exceptions reflect source snapshot, not proposal state. Source loader still reads full immutable dataset internally, then scopes frames before evaluation and caching. No raw buyer columns returned; buyer_display=null, no partial mask/tokenization service yet. Evidence allowlist only. Stable finding IDs, partial mask UI, log/export/LLM tokenization, full evidence chain, verified identity, governance writes, RM, consent, audit and recommendation routes are NOT implemented. approval_allowed is engine eligibility only, not a permission to invoke a write. third_party_export_allowed=false pending export service. Unknown fee coverage fields remain visible; don't rank on incomplete fees. API schema adaptation uses contract names but full strict client schema compatibility requires Dev 2 testing.

Test command: `.\.venv\Scripts\python.exe -m pytest tests/test_read_api.py -v --tb=short` (20 cases, dataset required); full `tests/` expected 278 tests. No UAT status changes until team runs actual UI/Alpha tests.
