# Phase 10.3 — Investigation persistence (Alpha)

Baseline: f1d34fd61b3437f88dfe9349e7fd050136470cae; 323 tests previously confirmed on Dev 1's machine. This patch stores server-generated deterministic investigation records. It does not call an LLM, certify client/model output, create a proposal automatically, or execute financial actions.

## Install (PowerShell)
Stop Uvicorn, copy the patch to project root, back up the application state outside the repo, then run:

```powershell
Copy-Item database/app_state.sqlite ../app_state_phase10_2_backup.sqlite
.\.venv\Scripts\python.exe -m api.governance
.\.venv\Scripts\python.exe -m pytest tests/test_investigations_alpha.py -v --tb=short
.\.venv\Scripts\python.exe -m pytest tests/ -q
```

Existing governance setup now creates two new immutable tables (`investigations`, `proposal_investigations`) and triggers. Setup is additive/idempotent. Existing tokens and proposal/consent history are retained. No new source-dataset mutation. Do not commit the database, backup or session JSON. Fresh installations still follow demo_sessions → governance → consent setup.

## API (all require Bearer session and server-authorized active Owner/Accountant)
M = `/api/v1/merchants/{merchant_id}`.

- `POST M/orders/{order_id}/investigations` — 201, persist a new deterministic record and an `INVESTIGATION_RECORDED` audit event atomically.
- `GET M/orders/{order_id}/investigations` — 200, list records for the scoped order.
- `GET M/orders/{order_id}/investigations/{investigation_id}` — 200, retrieve one scoped record.

Recommended request body: `{}`. Optional fields: `cited_ids` (array of unique verified evidence_ref strings, or null to use all), `action_type` (string/null), `action_amount_vnd` (strict integer/null), `validation_status` (only `FALLBACK`). Supplied action/amount must exactly match the server's current engine record; omitting them is recommended. Empty or partial citations can be recorded for review but disable the investigation's approval_allowed flag. The full verified citation set is required for a proposal link. All references come from the authenticated merchant/order, source_found=true and canonical source_table:record_id.

**Contract delta requiring Dev 2 agreement:** Google Docs v2.0 draft accepts summary/explanation/applied_rule/missing_information/model/prompt version supplied by client. Alpha implementation rejects these and other extra fields with 422. Server constructs all persisted explanation and provenance fields; no arbitrary client/model prose, raw prompt, token or PII is accepted. `prompt_version` is the server template identifier `NICHE-SERVER-TEMPLATE-1.0`, not a real model prompt version; `model_version` is `NONE`, `validation_status` is `FALLBACK`. This slice does not implement `VALIDATED` model output persistence. Do not claim that a real model generated or validated the saved explanation.

Response object (actual fields): investigation_id, merchant_id, order_id, created_by, created_at, summary, explanation, applied_rule, cited_ids, action_type, action_amount_vnd, confidence_level, missing_information, prompt_version, model_version, validation_status, root_cause_code, order_status, as_of_date, open_exposure_vnd, impacts_books, approval_levels, approval_allowed. Amount and action may be null. `approval_allowed` is a business gate, never actor approval authorization. Response text is generated in Vietnamese from server facts; no external action is claimed. Full evidence is retrieved from the existing evidence endpoint; no raw buyer display or full evidence payload is persisted here.

401 invalid session; 403 missing membership/identity or RM; 404 missing order or investigation in scope; 422 invalid body/forged amount/action/citation; 409 state/constraint failure; 503 database unavailable. Error envelope unchanged. No automatic retries for POST; separate intentional investigation requests create separate records (not idempotent).

## Optional proposal linkage
`POST M/proposals` with `{"order_id":"ORD-01255","intent":"RULE_ACTION","investigation_id":"INV-..."}`.
Existing callers may omit investigation_id. Link must match merchant/order and current engine facts, complete verified citations and investigation eligibility. It does not bypass any existing proposal validation or L1/L2 authorization. Manual MARK_NO_ACTION remains user initiated and cannot supply this link. Investigation linkage is associated with proposal version 1; version 2+ displays investigation_id=null and historical link remains immutable. No persisted finding_id introduced in this phase. Audit GET includes investigation_id/template/model provenance for investigation events and linked proposal version 1 events.

## Tests and limits
11 new tests passed on a copy of exact uploaded checkpoint with original BTC dataset, including all 4 demo orders, scoped retrieval, malformed action/amount and PII injection, missing/partial citations, proposal linkage and revision, audit atomicity, immutable history, inconsistent status. A combined governance run timed out after the new test group; no full regression result claimed. Expected user regression: 334 (323 + 11). Browser, real LLM, new HTTP endpoints in actual Dev 2 integration, UAT and full privacy hardening remain unverified. Do not enable live LLM solely because this patch passes tests. This is a constrained server fallback for Alpha, not final contract lock.
