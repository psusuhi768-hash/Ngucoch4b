# Architecture — proposed, 2026-12-09
Project: Hack4Biz Round 2 Topic 2 — AI Merchant Revenue Assurance Agent
Repo: https://github.com/psusuhi768-hash/Ngucoch4b

## Stack (pending team confirmation)
Python 3.12, SQLite, pandas, FastAPI, Streamlit, JSON, LLM API (provider/model TBD), pytest, Git/GitHub. Prefer simple deterministic calculations and a single integrated MVP over unnecessary complexity.

## Data flow
BTC dataset → data loader → forecast/reconciliation/evaluate/metrics → merchant-scoped read API → Data Client → Streamlit / AI investigation tools → human-reviewed proposal → approval/audit/consent records. AI tools only read authorized sanitized evidence; no financial execution.

## Ownership
- Nguyen: data/, core/ (data_loader, forecast, reconcile, evaluate, metrics), read API routes, merchant-scoped queries, sanitized evidence, unit tests, API specification.
- Other Dev: agent/, security/, ui/, app.py, AI tools and prompt, recommendations, app API routes (approval/consent/audit/proposals), integration tests, Prompt Engineering Document.
- Both: docs/, tests/ (separate test files), dependency changes, integration, sequence diagram, README. Agree owner of FastAPI entrypoint/router registration before editing.
- BA: business rules/tolerances, 50 practice orders and demo review, market/VPBank evidence. PO: wireframes, acceptance criteria, UAT. PM: milestones, business case, slide/video/submission.

## Git workflow
Shared baseline first on main via reviewed PR. Then feature/data-engine and feature/ai-app. Small commits, pull requests and review. Avoid force pushes and unreviewed edits to shared files. Never commit API keys or raw buyer data. Dataset redistribution must comply with contest rules; local data setup documented in README.

## Milestones
09–11 Dec: setup, contract, forecast, mock UI/AI. 12–15 Dec: reconciliation, metrics, agent, approvals, consent, integration. 16 Dec: alpha. 17–18 Dec: tests/fixes. 19 Dec: code freeze. 20 Dec: final commit. 21 Dec: real-product video. 22–23 Dec: review and submit by official 23:59 deadline on 23 Dec.
