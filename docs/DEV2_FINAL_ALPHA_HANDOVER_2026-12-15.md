# Dev2 Final Alpha Handover — 15/12/2026

## Backend target supplied by Dev1
- Repository: `psusuhi768-hash/Ngucoch4b`
- Branch: `feature/data-engine`
- Functional/API contract baseline: `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` (Phase 11.3; API Specification v2.1 and captures originate here)
- Latest Alpha integration commit: `38e4b53`
- Dev1-reported Backend regression: 369/369 PASS
- Dev1-reported clean Windows installation: PASS
- Dev1-reported actual Uvicorn HTTP smoke on `38e4b53`: PASS, two merchants, four mandatory orders, 29 evidence records, unauthenticated 401, cross-merchant 403, nonexistent order 404.

These Backend results are reported by Dev1 and are not represented as independently rerun by Dev2. Use `38e4b53` for the Alpha worktree; do not merge Backend source into `feature/ai-app`.

## Dev2 package checks performed in this environment
- `python -m pytest -q`: 150 passed.
- `python -m compileall -q agent services tests app.py frontend_bridge.py scripts`: passed.
- ZIP integrity: passed.
- API Specification v2.1, 71 API captures and generated OpenAPI schema are retained in `handover/`.
- Live LLM remains disabled. No mock fallback is allowed in Live mode.

## Not yet accepted
- Governance write workflow on the running Backend + UI pair.
- Browser E2E on the running Streamlit + PO frontend + Backend pair.
- Joint UAT signed by Dev1, PO and BA.
- Live LLM security acceptance.

Do not mark any of these as PASS until executed and recorded by the team.

## Ownership for Alpha
- Dev1: Backend/API/Rule Engine/authorization defects; provide latest running Backend, local demo sessions and API defect triage.
- Dev2: Data Client, AI Agent, Frontend binding, Governance UI integration, Browser E2E, PII/LLM guardrails, Prompt Engineering Document and README.
- Joint: integration, cross-testing, four mandatory orders, two merchant views, evidence scope, Maker-Checker, Consent/RM, Audit, exports and final acceptance.

## Local commands (Windows PowerShell)

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
python -m compileall -q agent services tests app.py frontend_bridge.py scripts
python -m streamlit run app.py
```

In a second terminal, run the read-only HTTP smoke with a locally generated token:

```powershell
$env:NICHE_API_TOKEN = '<local token>'
$env:NICHE_API_BASE_URL = 'http://127.0.0.1:8000'
python scripts/smoke_live_api.py --merchant MCH-018 --cross-merchant MCH-011
Remove-Item Env:NICHE_API_TOKEN
```

Repeat using the MCH-011 Accountant token and reverse the merchant arguments. Then run Browser E2E using a local token as described in `scripts/ALPHA_UAT_RUNBOOK.md`.

## Apply this source snapshot to the existing Dev2 branch

Extract the ZIP, then run `scripts/APPLY_TO_FEATURE_AI_APP.ps1 -RepoPath "C:\path\to\Ngucoch4b"`. The script requires a clean Git worktree on `feature/ai-app`, excludes local secrets/databases/caches, copies source files, and does not commit or push. Review `git diff` and run tests in that checkout before committing.

Suggested commit message: `Integrate Alpha UI, Agent and Governance with API v2.1`.

## Git safety
- Target Dev2 branch: `feature/ai-app`.
- Do not merge `main` or Dev1 branch as part of this handover.
- Do not commit `.env`, tokens, local DBs, raw buyer data or screenshots containing secrets.
- This package is a source snapshot, not a Git commit on the team's existing branch. Dev2 must apply it to the actual `feature/ai-app` checkout, inspect `git diff`, run tests there, then commit and push from that authenticated checkout.
