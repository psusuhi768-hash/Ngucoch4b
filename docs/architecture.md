# NICHE — Alpha architecture

14 December 2026 · Backend implementation baseline `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` · API specification v2.1. The documentation-only commits `bf960fa` and `1a2aa7f` add the API specification and sequence diagrams. This document supersedes the 09 December proposed architecture. It is not a joint UAT sign-off.

![Alpha solution architecture](architecture_alpha.svg)

## Components and ownership

| Component | Owner | Implementation boundary |
|---|---|---|
| Streamlit / PO HTML custom component, event bridge, Data Client | Dev 2 | `app.py`, `frontend/`, `frontend_bridge.py`, `services/data_client.py`; latest reviewed package 14 Dec, full write binding and browser E2E pending |
| AI Investigator, prompts, typed allowlist and output validation | Dev 2 | `agent/`; deterministic fallback available, live model disabled pending security acceptance |
| FastAPI, sessions, merchant authorization, safe evidence projection | Dev 1 | `api/read_api.py`, `api/demo_sessions.py`, `api/privacy.py`; demo bearer sessions, not production authentication |
| Deterministic calculations and evidence | Dev 1 | `core/data_loader.py`, `forecast.py`, `reconcile.py`, `evaluate.py`, `analyze.py`, `financial_metrics.py`, `evidence.py`, `channel_recommendations.py` |
| Governance, consent/RM, investigation history, export | Dev 1 | `api/governance.py`, `consent.py`, `investigations.py`, `exports.py` |
| Source and application persistence | Dev 1 | BTC SQLite read-only; separate application SQLite for identities, proposals, approvals, audit, consent and investigations |

## Runtime and trust boundaries

The Python Data Client calls FastAPI at `http://127.0.0.1:8000/api/v1` with a locally generated demo bearer token; the token does not enter browser JS or model inputs. The server rechecks role, merchant grant and state for each protected operation. RM uses a separate assigned scope with effective consent, not ordinary merchant access. Financial calculations are deterministic, using the fixed reconciliation snapshot of 02 December 2026. Unknown data remains unknown; cash variance is separate from revenue exposure. See `api_contract.md` for exact requests, fields and errors.

Only scoped, verified and sanitized evidence can enter the AI investigator. The optional LLM path remains disabled pending acceptance. The backend currently persists a deterministic investigation, not raw LLM prose. Evidence, action and amount originate in the rule engine; the frontend cannot set authorization or execute financial actions. A proposal is versioned and human approved; L2 is independent when required, and checker availability is distinct from actor authorization. Manual external activity may be recorded only after the relevant approval/owner gates; no refund, ledger posting or claim is executed by NICHE. Audit is persisted on the backend. Source snapshot KPIs do not change with proposal status.

## Verification and remaining gates

Dev 1 reported 369 regression tests passing at the implementation baseline; 71 API requests across 33 operations were exercised with TestClient for the API handover. These do not establish combined HTTP/browser UAT. Dev 2's latest reviewed package reported 127 tests; no assumption of subsequent changes or a final integrated commit. Remaining: governance write/UI binding, browser and cross-merchant E2E, end-to-end PII/log/export checks, Golden Dataset/UAT sign-off, clean install and final joint review. Channel ranking remains conditional KEEP when inputs are missing. No live banking provider integration; external execution is manual or explicitly simulated for demo.

## Git workflow

Keep feature branches separate until reviewed integration on a dedicated branch. Resolve shared documentation/dependency conflicts deliberately. Do not commit tokens, application state or raw PII. The final submission commit and reproducible setup must be verified together by both developers. See `sequence_diagram.md` for detailed flows.
