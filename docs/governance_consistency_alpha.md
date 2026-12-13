# Phase 11.2 — Governance consistency guard

Base: reconstructed from f1d34fd plus the Phase 10.3 and 11.1 packages (corresponding to 4be8444, not a verified Git checkout).

No route, request body, response shape, migration or session changes. A shared governance guard checks authoritative order scope, eligible status, action, confidence, typed approval flags and amount, and canonical evidence references before proposal creation, draft revision and evidence export. Contradictory or missing fields fail closed with 409; export capability becomes false. Missing source records are not citations. No new financial execution capability is introduced.

Run `python -m pytest tests/test_governance_consistency_alpha.py -q` (15 cases). Then `python -m pytest tests/ -q` (expected 359 including 344 existing tests). The new tests inject synthetic projections into the governance router; they do not prove HTTP authentication, real evidence or UI E2E. Dataset-based regression and joint UAT remain required. No change to tokenization or LLM security gate.
