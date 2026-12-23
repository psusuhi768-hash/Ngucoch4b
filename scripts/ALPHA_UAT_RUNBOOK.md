# NICHE Alpha — runbook for 15–16 Dec 2026

## Confirmed integration target
- Backend repository: `psusuhi768-hash/Ngucoch4b`
- Branch: `feature/data-engine`
- Functional baseline: `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` (Phase 11.3); latest Dev1 integration commit: `38e4b53` (use this checkout for Alpha). API v2.1 captures are from the functional baseline.
- API base: `http://127.0.0.1:8000`, prefix `/api/v1`
- Dev1 reports 369/369 regression PASS. The handover includes 71 API captures over 33 operations from TestClient. Dev1 additionally reports Live Uvicorn HTTP smoke PASS against `38e4b53`; retain Dev1 test output as evidence. This does not constitute Browser E2E or Joint UAT.

## Before running
1. Dev1 starts the Backend at `127.0.0.1:8000` from latest commit `38e4b53` (functional baseline `2c69a74`) and runs its own regression suite.
2. Use local demo sessions created by Dev1: USR-001/004 Accountant, USR-002/005 Owner, USR-003/006 second Owner, USR-RM-001 RM. Tokens must be created locally and never copied from captures.
3. Keep `.env.niche_sessions.json`, bearer tokens, local DB backups and `.env` out of Git and screenshots.
4. Start Dev2 from this folder in Live API mode. `ENABLE_LIVE_LLM=false` remains mandatory.

## Dev2 verification
```powershell
python -m pip install -r requirements.txt
python -m pytest -q
python -m compileall -q agent services tests app.py frontend_bridge.py scripts
$env:NICHE_API_TOKEN = '<USR-001 token>'
$env:NICHE_API_BASE_URL = 'http://127.0.0.1:8000'
python scripts/smoke_live_api.py --merchant MCH-018 --cross-merchant MCH-011
Remove-Item Env:NICHE_API_TOKEN
```
Repeat with USR-004 and reverse merchant arguments. The smoke script never prints the token and only performs GET checks.

## Browser smoke
With Streamlit running and a Live Accountant session connected:
```powershell
python -m pip install playwright
python -m playwright install chromium
$env:NICHE_API_TOKEN = '<local token>'
python scripts/browser_e2e.py --url http://127.0.0.1:8501
Remove-Item Env:NICHE_API_TOKEN
```
This verifies browser rendering only. It is not Joint UAT.

## Joint UAT checklist — record PASS/FAIL with Dev1 and PO
- [ ] Both Accountant sessions authenticate and see only their granted merchant.
- [ ] All four mandatory orders match captured status/action/amount/exposure and expected net.
- [ ] Evidence counts are 4 / 11 / 4 / 10 (29 total); every evidence record has exact merchant/order scope and `source_found=true`.
- [ ] ORD-02186 shows IN_TRANSIT / NO_ACTION_WAIT, expected net 120,990 VND, exposure 0, grace deadline 2026-12-03, no proposal and no approval.
- [ ] Medium/Low confidence copy and missing-source display are correct; Low/insufficient data cannot be approved.
- [ ] ORD-01255 remains L1 pending until independent Owner L2; same identity cannot approve both levels; independent Owner can approve L2.
- [ ] Proposal `proposal_version` is used for submit/approve/export; stale version returns conflict and UI refreshes.
- [ ] Evidence Pack JSON/CSV and Orders CSV are downloaded from Backend; CSV has UTF-8 BOM.
- [ ] Consent grant/withdraw is performed by Owner only; RM diagnostics uses separate RM token; withdrawn consent returns 403.
- [ ] Merchant switching clears old tenant data; stale browser events are rejected.
- [ ] Audit entries are refreshed from Backend after writes.
- [ ] PII masking, Propose-Only boundary and no external financial execution are accepted.
- [ ] PO signs off copy, forecast placement, consent terms and final screen visibility.

## Explicit boundaries
- The browser smoke script does not mutate proposals or consent.
- Governance write APIs are wired to Backend and are never simulated in Mock Preview. Each write is single-shot; no automatic retry.
- Manual execution only records an externally completed action reference; NICHE does not initiate transfers, refunds or journal posting.
- Live LLM remains disabled. Free-text LLM output is discarded; the browser receives deterministic Backend/Rule Engine explanations only.
- Joint UAT, real Uvicorn HTTP integration, Browser E2E against the running system and PO acceptance must be recorded by the team; local unit tests cannot substitute for them.
