# NICHE — API Specification v2.1 (Alpha integration baseline)

**Date:** 2026-12-14 | **Backend:** Phase 11.3 | **Source commit:** `2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af` | **Branch:** `feature/data-engine`

**Status:** implementation-aligned Dev1 handover, proposed for joint Dev2/PO/BA freeze; not final UAT approval. Replaces repository v1.0 draft and supersedes incompatible examples in incremental Alpha notes. HTTP prefix remains `/api/v1`; `/health` still returns `contract_version: "2.0"`. The documentation revision does not change code or introduce an API version. Dev1 reported 369/369 regression tests on Windows. This handover independently exercises 71 TestClient requests on the exact archived source with the BTC dataset and temporary application state. Browser, real HTTP between the two apps, and Live LLM acceptance are separate gates.

## 1. Runtime and common contract

- Base `http://127.0.0.1:8000`; local synthetic demo only. Except `/health`, send `Authorization: Bearer <local-token>`. JSON writes use `Content-Type: application/json`. No password-login route, no production identity verification. Swagger/ReDoc/HTTP OpenAPI are disabled. `openapi.generated.json` is an offline route/request-model inventory; untyped response models and custom auth/error/CSV behavior are **not** fully represented there. Use this document and `api_samples.json` for those details.
- All JSON bodies are direct objects or arrays, not a `data` envelope. In sample file the capture wrapper is not the actual HTTP body. Array responses may be empty. No pagination implemented. IDs and enums are case-sensitive; never infer access from a path ID or UI role. No extra keys in modeled write bodies. `expected_version` and `approval_level` are strict integers (not bool/string).
- VND integer, signed when applicable; `null` means unknown/not applicable, not zero. Percentages use 0–100 scale, and observed effective fees may have partial coverage. Dates YYYY-MM-DD; reconciliation snapshot 2026-12-02T23:59:59+07:00; audit/consent/session timestamps use actual timezone-aware time, normally UTC. Ageing/settlement durations use business-day rules of engine, not browser calendar math.
- Authentication reads local session file and rechecks active user/membership per request; one valid Bearer header. Merchant-scoped routes require server grant. Conflicting query merchant_id denied. RM uses separate assigned scope. UI must discard stale responses and clear protected context on session/merchant/order changes. Never auto-fallback from API errors to mock. Never send token into JS, LLM, logs or Git.
- Snapshot computed on first merchant request and cached in process; restart to refresh source. Proposal lifecycle does not mutate source orders, snapshot KPIs or exception counts. Separate application SQLite from immutable BTC SQLite. `Cache-Control: no-store` responses. No financial execution service.

## 2. Endpoint catalogue (33 method/path operations)

`M = /api/v1/merchants/{merchant_id}`, `P = M/proposals/{proposal_id}`, `O = M/orders/{order_id}`. A/O = authorized Accountant or Owner; G = A/O plus verified demo identity for Governance; O-only = Owner; RM = assigned RM with valid consent. Write permission also depends on state, identity, version and evidence.

| Method | Path | Access | Success | Body / response |
|---|---|---|---|---|
| GET | /health | Public | 200 | Health |
| GET | /api/v1/me | Session | 200 | SessionContext |
| GET | /api/v1/merchants | Session | 200 | Merchant[] (ordinary grants) |
| GET | M/summary | A/O | 200 | MerchantSummary |
| GET | M/channels | A/O | 200 | ChannelSummary[] |
| GET | M/channel-recommendations | A/O | 200 | ChannelRecommendation[] |
| GET | M/orders | A/O | 200 | OrderDetail[] |
| GET | M/exceptions | A/O | 200 | OrderDetail[] G1–G3 |
| GET | M/watchlist | A/O | 200 | OrderDetail[] G4 |
| GET | M/manual-review | A/O | 200 | OrderDetail[] manual review |
| GET | O | A/O | 200 | OrderDetail |
| GET | O/evidence | A/O | 200 | Evidence[] |
| GET | M/cash-alerts | A/O | 200 | CashAlert[] |
| GET | M/proposals | G | 200 | Proposal[] |
| POST | M/proposals | G | 201 | Create → Proposal |
| GET | P | G | 200 | Proposal |
| POST | P/submit | G | 200 | Version → Proposal |
| POST | P/approvals | G | 200 | Approve → Proposal |
| POST | P/reject | G | 200 | Reason → Proposal |
| POST | P/return-for-revision | G | 200 | Reason → Proposal |
| POST | P/revise | G | 200 | Reason → Proposal |
| POST | P/confirm-owner | assigned Owner | 200 | Version → Proposal |
| POST | P/manual-execution | confirmed assigned Owner | 200 | Execution → Proposal |
| POST | P/evidence-pack | G + approval gates | 200 | EvidenceExport → JSON or CSV |
| POST | M/exports/orders | G | 200 | {} → CSV |
| GET | M/consents | O-only | 200 | Consent[] |
| POST | M/consents | O-only | 201 | Grant → Consent |
| POST | M/consents/{consent_id}/withdraw | O-only | 200 | Withdraw → Consent |
| GET | /api/v1/rm/merchants/{merchant_id}/diagnostics | RM | 200 | Diagnostics |
| GET | M/audit | A/O | 200 | AuditEvent[] |
| POST | O/investigations | A/O + verified demo identity | 201 | InvestigationRequest → Investigation |
| GET | O/investigations | A/O + verified demo identity | 200 | Investigation[] |
| GET | O/investigations/{investigation_id} | A/O + verified demo identity | 200 | Investigation |

GET orders/exceptions/watchlist/manual-review accept optional exact `channel` and `root_cause_code` query filters. Orders sorted by order_id; action queue by group, overdue days descending, absolute action amount descending, order_id; manual review by order_id. RM requires `scope=VERIFIED_REVENUE` or `CHANNEL_DIAGNOSTICS`. No generic `/forecast`, `/evaluate`, `/login` or financial execution endpoints: Forecast/Evaluate use OrderDetail and queue routes.

## 3. Session and read data

Health `{ "status":"ok", "contract_version":"2.0" }`.
SessionContext: `user_id`, `display_name`, `role` (OWNER/ACCOUNTANT/RM/null for mixed role grants), `merchants` (Merchant[]), `expires_at`. Merchant: `merchant_id`, `merchant_name`, `role`. RM may have empty merchants; do not fabricate ordinary grants.

### Financial projections

MerchantSummary fields are enumerated in the response field inventory below. Expected revenue is contractual expected net, not GMV. Unknown values remain null. Known subtotals are not imputed totals; present coverage counts beside KPI. `amount_basis`, `unresolved_count_basis`, `fee_metric_basis` describe limitations. Open exposure and customer money are separate; never infer a refund amount from signed exposure. Cash variance and technical anchor excluded from action queue, exposure, match rate and ranking exception denominator. Non-sales credits and owner top-up/interest are separate from revenue. ChannelSummary adds channel and omits merchant-only cash/bank/non-sales fields; no direct provider assumption.

OrderDetail is the authoritative financial view: `action_amount_vnd`, `open_exposure_vnd`, `difference_vnd`, `expected_net_vnd` have different meanings; no coalescing them into one UI field. `approval_allowed`/`claim_allowed` are engine gates, not actor permissions. `finding_id` and `chargeback_response_deadline` currently null. `third_party_export_allowed` currently false even if a separately approved Proposal later permits export. `buyer_display` null or masked object with nullable name/phone/city; UI only, omit completely from LLM. `payment_method`/`provider` null if not uniquely identified. Root cause codes from engine/BTC; `NONE` and `IN_TRANSIT` are not actionable exceptions; `NEEDS_REVIEW` blocks action when insufficient evidence. Status values in engine include MATCHED, IN_TRANSIT, OVERDUE, MONEY_AT_RISK, CUSTOMER_MONEY, DUPLICATE_CAPTURE, BOOK_MISMATCH, OPERATIONAL_ALERT, NEEDS_REVIEW. Unknown future enums must fail closed. Action enums: CLAIM, REFUND, JOURNAL_CORRECTION, PREPARE_DISPUTE_EVIDENCE, REVIEW_CUSTOMER_RECEIVABLE, REVIEW_PROVIDER_HOLD, HOLD_AND_VERIFY, INTERNAL_CASH_REVIEW, NO_ACTION_WAIT or null. MARK_NO_ACTION is a separate proposal intent, not an engine order action. Confidence HIGH/MEDIUM/LOW; do not enable approval for LOW or insufficient data. Queue G1 customer money, G2 money at risk, G3 accounting, G4 watchlist, MANUAL_REVIEW_LOW_CONFIDENCE; cash displayed separately.

Evidence is an array at O/evidence and O.evidence. Every record has `merchant_id`, `order_id`, `source_table`, `record_id`, `evidence_ref` (source_table:record_id), `facts` object, `source_found` bool, `source_record_count` int, `source_values` object/null, `source_lines` array. Source-specific safe projections may omit fields or return null. `source_found=false` is not verified evidence. Never fabricate references or overwrite scope. Findings have `finding_id` null, `root_cause_code`, `open_exposure_vnd`, `action_amount_vnd`, `action_type`, `approval_allowed`, `evidence_refs` array. Secondary signals are non-additive and not independent approvals. An authorized order without evidence returns []; missing order returns 404. GL account_code is projected from source; raw memo excluded. Evidence allowlist and masked display do not establish full PII compliance. Validate final typed LLM payload separately.

### Four verified demo orders

| Merchant / order | Status / root cause | Action | Amount VND | Exposure VND | Confidence | Levels | Verified evidence |
|---|---|---|---:|---:|---|---:|---:|
| MCH-018 / ORD-00047 | OVERDUE / COD_NOT_REMITTED | CLAIM | 418460 | 418460 | HIGH | 1 | 4 |
| MCH-011 / ORD-00373 | DUPLICATE_CAPTURE / DUPLICATE_CAPTURE | REFUND | 931000 | -922807 | HIGH | 2 | 11 |
| MCH-018 / ORD-02186 | IN_TRANSIT / IN_TRANSIT | NO_ACTION_WAIT | null | 0 | HIGH | 0 | 4 |
| MCH-011 / ORD-01255 | BOOK_MISMATCH / STALE_FEE_SCHEDULE | JOURNAL_CORRECTION | 2940 | 0 | HIGH | 2 | 10 |

ORD-00047: ageing 56 business days. ORD-02186 expected net 120990, payout 2026-12-02, grace 2026-12-03; no proposal or approval. ORD-01255 fee 8085 booked vs 11025 contract; impacts_books true and L2 regardless of amount. Do not hard-code these orders in production logic. Capture evidence references are actual, not synthetic invented IDs.

## 4. Governance writes and US-06

All write actors derived from session. Server recalculates data and proposal eligibility; no caller-supplied money, role, status, approvals or arbitrary text. Create request `{"order_id":"ORD-01255","intent":"RULE_ACTION"}`; optional `investigation_id`, `finding_id` (must null or omitted), reason null/omitted. Returns 201 PROPOSED v1. Existing proposal other than REJECTED/CLOSED_NO_ACTION blocks another create for same order. A system-generated proposal can be reviewed by Accountant or Owner. Manual author/editor and original creator restrictions apply for manual/revised proposals, including identity checks. L2 independent Owner when abs(amount)>1000000 or impacts_books or manual customer-money closure. Current approval history and distinct identities are validated server-side, not just user_id in UI.

| Request model | JSON example | Transition/constraints |
|---|---|---|
| Version | `{"expected_version":1}` | submit PROPOSED→PENDING_L1; confirm-owner stays APPROVED |
| Approve | `{"expected_version":1,"approval_level":1}` | L1 to PENDING_L2 when required, else APPROVED/CLOSED_NO_ACTION; L2 to APPROVED/CLOSED_NO_ACTION |
| Reason | `{"expected_version":1,"reason":"Additional review required"}` | reject pending→REJECTED same version; return pending→PROPOSED version+1 |
| Reason (revise) | `{"expected_version":2,"reason":"Rechecked source evidence"}` | draft only, changed reason, server reevaluates, version+1 and MANUAL_CREATED |
| Execution | `{"expected_version":3,"external_ref":"EXT-<32 hex characters>","executed_at":"<ISO timestamp with offset>"}` | APPROVED→EXECUTED only for confirmed assigned Owner; actual external reference, time after confirmation and not future, no duplicate ref |
| EvidenceExport | `{"expected_version":3,"format":"json"}` | approved verified evidence gate; format json (default) or csv |
| OrdersExport | `{}` | authorized CSV with audit |

Return for Revision increments version; explicit Revise increments again. Current response approvals only for current version; history retained. Refresh actual version before every write. Reject/return only by eligible reviewer at pending level. Reason values: `Evidence needs verification`, `Incorrect proposed action`, `Additional review required`, `Rechecked source evidence`. UI may translate labels but sends canonical text. No arbitrary free text.

MARK_NO_ACTION: POST M/proposals with order_id, intent MARK_NO_ACTION, reason `Reviewed and no external action needed` or `Resolution verified outside NICHE`. No investigation link. User-created closure requires approval, L2 for customer money; preserve underlying amount and books impact; closes to CLOSED_NO_ACTION, no execution or third-party evidence export. No direct closure of IN_TRANSIT, cash, or insufficient evidence. Closure reason required on resubmit after return; revise using valid closure reason.

Proposal canonical states: PROPOSED, PENDING_L1, PENDING_L2, APPROVED, REJECTED, EXECUTED, CLOSED_NO_ACTION. `proposal_version` in response vs `expected_version` in request. `amount_vnd` in proposal vs `action_amount_vnd` in order. `creation_source` SYSTEM_GENERATED/MANUAL_CREATED. `approvals` list: approval_id, proposal_id, proposal_version, approval_level, approver_id, approver_role, approved_at. `can_approve_l1`, `can_approve_l2`, `can_confirm_owner`, `can_record_execution`, `can_export_evidence` are server-computed capabilities for the returned proposal and current authorized context; approval and execution flags depend on the actor, while export also depends on the approved evidence gate. Refresh after each write and actor switch. Default owner group from engine; synthetic assignment USR-002 for MCH-018 and USR-005 for MCH-011. Confirm-owner only after approval. Manual execution records a completed external activity, never initiates it. Demo captures explicitly simulate this in a temporary DB.

### New additive US-06 fields (implemented at 2c69a74)

| Field | Type | Meaning |
|---|---|---|
| l2_checker_available | bool/null | true iff eligible checker exists during PENDING_L2; null otherwise |
| eligible_l2_checker_count | int/null | distinct eligible independent identities during PENDING_L2; null otherwise |
| display_status | string | PENDING_SECOND_APPROVER if PENDING_L2 and count=0; otherwise canonical status |

No Checker: `{"status":"PENDING_L2","l2_checker_available":false,"eligible_l2_checker_count":0,"display_status":"PENDING_SECOND_APPROVER","can_approve_l2":false,"can_export_evidence":false,"can_record_execution":false}`.

Count uses active users/memberships, OWNER, nonempty demo identity, independent L1 and author restrictions; not active online sessions or per-proposal named assignment. Same identity aliases count once. Persisted status remains PENDING_L2. No automatic approval. With eligible checker present, Accountant may still have can_approve_l2=false. Capture names L2_accountant, L2_checker, L2_no_checker, L2_restored and L2_v3 demonstrate distinction. Frontend uses canonical status for transitions and display_status for labels. Do not expose identity ID or invent checker roster. No schema migration needed for Phase 11.2/11.3 alone.

## 5. Investigation persistence

POST O/investigations with `{}` recommended. Optional `cited_ids` (string array/null max 200), `action_type` string/null, `action_amount_vnd` strict int/null, `validation_status` only FALLBACK. Supplied data must match engine; partial evidence may be persisted only for review, not linked as eligible. Server generates Vietnamese deterministic text; `model_version=NONE`, `prompt_version=NICHE-SERVER-TEMPLATE-1.0`. No raw LLM prose or arbitrary metadata accepted. No VALIDATED model persistence in Alpha. Investigation does not auto-create proposal. Optional link with `investigation_id` at RULE_ACTION create; same order/merchant, current engine facts, complete verified citations; linked version 1 only. Revision clears current displayed link but preserves history. `cited_ids` is persistence response; Dev2 Investigator may use `evidence_refs` internally. POST is not idempotent. Live LLM stays disabled pending security sign-off.

## 6. Consent, RM, audit

Grant POST M/consents:
```json
{"opt_in":true,"consent_purpose":"REVENUE_DIAGNOSTICS","consent_text_version":"v1.0-2026-12","data_scope":["VERIFIED_REVENUE","CHANNEL_DIAGNOSTICS"],"expiry":"<future ISO timestamp with offset>"}
```
Strict true opt-in, unique nonempty scopes, future timezone-aware expiry. Owner only; reject overlapping active consent. No prechecked checkbox. Terms version is Alpha configuration, not production consent wording. Withdraw POST M/consents/{consent_id}/withdraw with `{}` or `{"reason":"Consent withdrawn by Owner"}`. Response statuses GRANTED/WITHDRAWN; expired GRANTED records remain historical but access is denied. RM diagnostics rechecks assignment and effective consent before releasing scoped aggregates and recording audit. No ordinary merchant membership for RM; no order-level data. Summary object or null, channels array, financing_eligible currently false, disclaimer `Verified-revenue eligibility is not a loan approval`. 403 CONSENT_REQUIRED when missing/expired/withdrawn. No loan decision. GET audit returns direct array with linked_source_ids array, current/previous statuses and provenance; some fields nullable or conditional (investigation_id). Do not create local fake audit; successful server writes and audit atomic. No raw identity IDs exposed.

## 7. Exports and recommendations

Evidence Pack uses Proposal capability (not OrderDetail.third_party_export_allowed). Version and approvals rechecked, source consistency and verified scope required. JSON object with evidence; CSV attachment with UTF-8 BOM, same source fields plus evidence columns. Orders export one row per source order; cash anchor allocation technical only, audit once per cash allocation plus export event. No automatic external sending. CSV formula injection guarded; do not parse as JSON. Raw buyer data omitted. Capture file includes CSV headers/first two rows only (not a complete download).

ChannelRecommendation uses weights 35/30/20/15 (fee, speed, exception/loss, automation); backend trusted helper calculates Decimal monthly TCO with validated cohort and metrics, no user-provided candidate API. Dataset returns conditional KEEP with rank/score null and missing_inputs, not proof of optimal channel. Do not invent fee/SLA/TCO or use observed exception count rate as loss rate. Use `payment_methods`, `vpbank_alternative.comparison.options`, per-method candidates from BTC snapshot 2026-12-07; commercial data unverified, no direct substitute for COD/cash/marketplace. Source URL can be null. UI displays rationale and missing coverage; no independent live scoring. Full CHANGE/ADD/DROP needs BA-approved inputs.

## 8. Error contract and client behavior

Actual JSON: `{"error":{"code":"VERSION_CONFLICT","message":"Reload proposal","request_id":"<opaque ID>"}}`. 401 UNAUTHENTICATED; 403 FORBIDDEN/CONSENT_REQUIRED; 404 NOT_FOUND; 409 VERSION_CONFLICT/APPROVAL_CONFLICT/INVALID_STATE/INSUFFICIENT_EVIDENCE; 422 VALIDATION_ERROR; 500 INTERNAL_ERROR; 503 SERVICE_UNAVAILABLE. Framework unsupported method can return 405 INVALID_REQUEST. No raw stack trace. Handle unknown codes defensively. 401 invalidate context; 403 clear forbidden data and revalidate grants (consent denial is not automatic token expiry); 409 refresh and ask user to retry deliberately; no automatic write retries; 422 correct request; 500/503 show unavailable, never use mock as live data. On ambiguous write timeout reload state before any resubmission. All writes use session and server validation, regardless of UI capabilities.

## 9. Local setup / handoff

Separate Git worktree avoids overwriting Dev2:
```powershell
git fetch origin
git worktree add --detach ../NICHE_backend_alpha 2c69a74
cd ../NICHE_backend_alpha
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install httpx
```
If worktree already exists, stop server, check git status, retain changes, then update detached checkout only after review. Put BTC dataset at `data/ai-merchant-revenue-assurance/data/revenue_assurance.sqlite` with surrounding dataset folder. Run from project root, back up any existing app DB outside repo before upgrade:
```powershell
.\.venv\Scripts\python.exe -m api.demo_sessions
.\.venv\Scripts\python.exe -m api.governance
.\.venv\Scripts\python.exe -m api.consent
.\.venv\Scripts\python.exe -m uvicorn api.read_api:app --host 127.0.0.1 --port 8000 --no-access-log
```
Demo sessions generator retains existing file; expired tokens need deliberate local rotation (stop server, remove only session file, recreate, rerun consent setup). Never share `.env.niche_sessions.json`, app DB or backup. Demo accounts 001 Accountant/002 Owner/003 second Owner for MCH-018, 004 Accountant/005 Owner/006 second Owner for MCH-011, USR-RM-001 assigned RM. Use local tokens, not capture IDs. Dev2 and backend same machine for localhost. For testing use fresh isolated demo state or safely backed-up existing state. No production deployment. Requirements not pinned: clean install remains to verify. Test `python -m pytest tests/ -q` (369 verified on Dev1 machine); root test/ contains separate legacy Dev2 test, not part of regression count. Targeted US06: `python -m pytest tests/test_l2_availability_alpha.py tests/test_governance_consistency_alpha.py -q`.

## 10. Acceptance / limitations

- 33 registered operations; all exercised in 71 captured TestClient requests (including negative cases). API captures redacted buyer_display and truncated CSV. No session secrets or application DB shipped. Synthetic execution is only test state. No actual transaction was performed. Response schemas are mostly dynamically constructed, so sample-observed types below are not exhaustive formal Pydantic response schemas. Nullable fields may be non-null on other cases. Offline OpenAPI is unmodified runtime-generated inventory; consult actual custom error and auth semantics above.
- User-reported 369/369 Windows regression tests; not rerun in full for documentation handoff. TestClient is not live HTTP/browser E2E. Joint UAT, PII lifecycle/tokenization, Live LLM, clean installation, production-grade identity and commercial recommendation data remain unverified/incomplete. Do not mark UAT passed based on this document.
- Dev1 owns API and server enforcement. Dev2 owns Data Client, frontend, AI validation, browser integration. Freeze after Dev2/PO/BA confirmation; document gaps explicitly. Test two shops, all four demo orders and 29 scoped evidence records, no eligible checker / restored checker, independent L2, revision stale version, export, consent withdrawal/RM 403, isolation, safe rendering, context switch, and no financial execution. Cash test separate authorized fixture/shop. Disable Live LLM until accepted. No new backend features unless needed to fix acceptance defects.

## Appendix A — source and observed response fields

Source files: `api/read_api.py`, `api/governance.py`, `api/consent.py`, `api/investigations.py`, `api/exports.py`, `api/privacy.py`, `core/evidence.py`, `core/channel_recommendations.py`, `core/analyze.py`, `core/evaluate.py`, `database/schema.sql`, incremental `docs/*_alpha.md`. See `api_samples.json` for complete examples and exact field values. `openapi.generated.json` contains request models and paths.

Observed top-level field types across captured examples (not exhaustive; redaction affects buyer_display). For fields only observed null, consult semantic notes. Nested data examples in JSON. Cash alerts in the two demo merchants were empty; the CashAlert shape below is derived from `core/reporting_rules.py`, not a nonempty HTTP capture.

### SessionContext

| Field | Observed JSON types |
|---|---|
| `user_id` | string |
| `display_name` | string |
| `role` | string |
| `merchants` | array |
| `expires_at` | string |

### Merchant

| Field | Observed JSON types |
|---|---|
| `merchant_id` | string |
| `merchant_name` | string |
| `role` | string |

### MerchantSummary

| Field | Observed JSON types |
|---|---|
| `merchant_id` | string |
| `as_of_date` | string |
| `total_orders` | integer |
| `matched_orders` | integer |
| `match_rate_denominator` | integer |
| `exception_count` | integer |
| `unresolved_count` | integer |
| `manual_review_count` | integer |
| `in_transit_count` | integer |
| `cash_excluded_order_count` | integer |
| `expected_known_order_count` | integer |
| `actual_known_order_count` | integer |
| `in_transit_known_order_count` | integer |
| `exposure_known_order_count` | integer |
| `exposure_unknown_order_count` | integer |
| `customer_money_known_order_count` | integer |
| `cash_alert_count` | integer |
| `settlement_speed_sample_count` | integer |
| `match_rate_pct` | number |
| `effective_fee_pct` | number |
| `median_settlement_business_days` | integer |
| `expected_revenue_vnd` | integer |
| `actual_received_vnd` | integer |
| `in_transit_vnd` | integer |
| `positive_exposure_vnd` | integer |
| `negative_exposure_vnd` | integer |
| `net_exposure_vnd` | integer |
| `open_exposure_vnd` | integer |
| `customer_money_due_vnd` | integer |
| `total_deductions_vnd` | integer |
| `gross_successful_collection_vnd` | integer |
| `actual_payment_fee_vnd` | integer |
| `refund_vnd` | integer |
| `chargeback_vnd` | integer |
| `period_adjustment_vnd` | integer |
| `non_sales_credits_vnd` | integer |
| `owner_topup_vnd` | integer |
| `personal_transfer_vnd` | null |
| `bank_interest_vnd` | integer |
| `bank_fee_signed_vnd` | integer |
| `unidentified_credit_vnd` | integer |
| `cash_shortage_vnd` | integer |
| `root_cause_counts` | object |
| `ageing_buckets` | object |
| `amount_basis` | string |
| `unresolved_count_basis` | string |
| `gross_collection_payment_count` | integer |
| `fee_evidence_payment_count` | integer |
| `fee_metric_basis` | string |

### ChannelSummary

| Field | Observed JSON types |
|---|---|
| `merchant_id` | string |
| `as_of_date` | string |
| `total_orders` | integer |
| `matched_orders` | integer |
| `match_rate_denominator` | integer |
| `exception_count` | integer |
| `unresolved_count` | integer |
| `manual_review_count` | integer |
| `in_transit_count` | integer |
| `cash_excluded_order_count` | integer |
| `expected_known_order_count` | integer |
| `actual_known_order_count` | integer |
| `in_transit_known_order_count` | integer |
| `exposure_known_order_count` | integer |
| `exposure_unknown_order_count` | integer |
| `customer_money_known_order_count` | integer |
| `settlement_speed_sample_count` | integer |
| `match_rate_pct` | number |
| `effective_fee_pct` | number |
| `median_settlement_business_days` | integer / number |
| `expected_revenue_vnd` | integer |
| `actual_received_vnd` | integer |
| `in_transit_vnd` | integer |
| `positive_exposure_vnd` | integer |
| `negative_exposure_vnd` | integer |
| `net_exposure_vnd` | integer |
| `open_exposure_vnd` | integer |
| `customer_money_due_vnd` | integer |
| `total_deductions_vnd` | integer |
| `gross_successful_collection_vnd` | integer |
| `actual_payment_fee_vnd` | integer |
| `refund_vnd` | integer |
| `chargeback_vnd` | integer |
| `root_cause_counts` | object |
| `ageing_buckets` | object |
| `amount_basis` | string |
| `unresolved_count_basis` | string |
| `gross_collection_payment_count` | integer |
| `fee_evidence_payment_count` | integer |
| `fee_metric_basis` | string |
| `channel` | string |

### OrderDetail

| Field | Observed JSON types |
|---|---|
| `merchant_id` | string |
| `order_id` | string |
| `channel` | string |
| `as_of_date` | string |
| `status` | string |
| `expected_payout_date` | null / string |
| `grace_deadline` | null / string |
| `root_cause_code` | null / string |
| `default_owner` | null / string |
| `review_reason` | null / string |
| `confidence_reason` | string |
| `ageing_bucket` | null / string |
| `customer_paid_vnd` | integer |
| `contractual_fee_vnd` | integer / null |
| `expected_net_vnd` | integer / null |
| `actual_received_vnd` | integer / null |
| `difference_vnd` | integer / null |
| `open_exposure_vnd` | integer / null |
| `customer_money_due_vnd` | integer |
| `action_amount_vnd` | integer / null |
| `overdue_days` | integer / null |
| `approval_levels` | integer / null |
| `is_exception` | boolean / null |
| `confidence_level` | string |
| `insufficient_data` | boolean |
| `is_customer_money` | boolean |
| `impacts_books` | boolean |
| `approval_allowed` | boolean |
| `claim_allowed` | boolean |
| `kpi_excluded` | boolean |
| `priority` | string |
| `exposure_aggregation` | string |
| `queue_group` | null / string |
| `action_type` | null / string |
| `third_party_export_allowed` | boolean |
| `buyer_display` | null |
| `chargeback_response_deadline` | null |
| `finding_id` | null |
| `evidence` | array |
| `findings` | array |
| `secondary_signals` | array |
| `missing_or_ambiguous_evidence` | array |
| `payment_method` | string |
| `provider` | string |

### Evidence

| Field | Observed JSON types |
|---|---|
| `source_table` | string |
| `record_id` | string |
| `evidence_ref` | string |
| `facts` | object |
| `source_found` | boolean |
| `source_record_count` | integer |
| `source_values` | null / object |
| `source_lines` | array |
| `merchant_id` | string |
| `order_id` | string |

### Proposal

| Field | Observed JSON types |
|---|---|
| `proposal_id` | string |
| `merchant_id` | string |
| `order_id` | string |
| `action_type` | string |
| `title` | string |
| `explanation` | string |
| `amount_vnd` | integer |
| `impacts_books` | boolean |
| `is_customer_money` | boolean |
| `confidence_level` | string |
| `insufficient_data` | boolean |
| `status` | string |
| `proposal_version` | integer |
| `created_by` | string |
| `created_at` | string |
| `updated_at` | string |
| `reason` | null / string |
| `executed_by` | null / string |
| `executed_at` | null / string |
| `external_ref` | null / string |
| `finding_id` | null |
| `creation_source` | string |
| `default_owner` | string |
| `owner_confirmed` | boolean |
| `approval_levels` | integer |
| `linked_source_ids` | array |
| `approvals` | array |
| `can_approve_l1` | boolean |
| `can_approve_l2` | boolean |
| `can_export_evidence` | boolean |
| `can_record_execution` | boolean |
| `can_confirm_owner` | boolean |
| `eligible_l2_checker_count` | integer / null |
| `l2_checker_available` | boolean / null |
| `display_status` | string |
| `investigation_id` | null / string |

### Investigation

| Field | Observed JSON types |
|---|---|
| `investigation_id` | string |
| `merchant_id` | string |
| `order_id` | string |
| `created_by` | string |
| `created_at` | string |
| `summary` | string |
| `explanation` | string |
| `applied_rule` | string |
| `cited_ids` | array |
| `action_type` | string |
| `action_amount_vnd` | integer |
| `confidence_level` | string |
| `missing_information` | array |
| `prompt_version` | string |
| `model_version` | string |
| `validation_status` | string |
| `root_cause_code` | string |
| `order_status` | string |
| `as_of_date` | string |
| `open_exposure_vnd` | integer |
| `impacts_books` | boolean |
| `approval_levels` | integer |
| `approval_allowed` | boolean |

### Consent

| Field | Observed JSON types |
|---|---|
| `consent_id` | string |
| `merchant_id` | string |
| `consented_by` | string |
| `role` | string |
| `timestamp` | string |
| `consent_purpose` | string |
| `consent_text_version` | string |
| `data_scope` | array |
| `expiry` | string |
| `status` | string |
| `withdrawn_by` | null / string |
| `withdrawn_at` | null / string |

### Diagnostics

| Field | Observed JSON types |
|---|---|
| `merchant_id` | string |
| `as_of_date` | string |
| `scope` | string |
| `summary` | null / object |
| `channels` | array |
| `financing_eligible` | boolean |
| `disclaimer` | string |

### AuditEvent

| Field | Observed JSON types |
|---|---|
| `audit_id` | string |
| `merchant_id` | string |
| `actor_id` | string |
| `actor_role` | string |
| `event_type` | string |
| `entity_type` | string |
| `entity_id` | string |
| `proposal_id` | null / string |
| `proposal_version` | integer / null |
| `old_status` | null / string |
| `new_status` | null / string |
| `linked_source_ids` | array |
| `reason` | null / string |
| `created_at` | string |
| `approver_1_id` | null / string |
| `approver_2_id` | null / string |
| `rule_version` | null / string |
| `consent_id` | null / string |
| `finding_id` | null |
| `action_id` | null / string |
| `decision_id` | string |
| `prompt_version` | null / string |
| `model_version` | null / string |
| `investigation_id` | string |

### ChannelRecommendation

| Field | Observed JSON types |
|---|---|
| `merchant_id` | string |
| `channel` | string |
| `provider` | null / string |
| `as_of_date` | string |
| `eligible_for_ranking` | boolean |
| `eligible_for_recommendation` | boolean |
| `score` | null |
| `rank` | null |
| `effective_fee_pct` | number |
| `median_settlement_business_days` | integer / number |
| `exception_loss_rate_pct` | null |
| `observed_exception_rate_pct` | number |
| `observed_exception_rate_basis` | string |
| `automation_score` | null |
| `tco_month_vnd` | null |
| `recommendation` | string |
| `rationale` | string |
| `missing_inputs` | array |
| `payment_methods` | array |
| `payment_method_basis` | string |
| `fee_metric_basis` | string |
| `gross_collection_payment_count` | integer |
| `fee_evidence_payment_count` | integer |
| `settlement_speed_sample_count` | integer |
| `vpbank_alternative` | object |

### EvidencePack

| Field | Observed JSON types |
|---|---|
| `merchant_id` | string |
| `order_id` | string |
| `proposal_id` | string |
| `proposal_version` | integer |
| `status` | string |
| `root_cause_code` | string |
| `action_type` | string |
| `amount_vnd` | integer |
| `open_exposure_vnd` | integer |
| `expected_net_vnd` | integer |
| `expected_payout_date` | string |
| `grace_deadline` | string |
| `impacts_books` | boolean |
| `approval_levels` | integer |
| `as_of_date` | string |
| `evidence` | array |

### CashAlert — source-defined shape

| Field | Type / meaning |
|---|---|
| finding_id | string, CASH/{merchant_id}/{business_date} |
| merchant_id | string |
| business_date | date string |
| root_cause_code | CASH_DRAWER_SHORT |
| shortage_vnd | positive integer |
| variance_vnd | negative integer |
| allocated_order_id | string/null (technical anchor) |
| label | Operational Alert — Internal Check Only |
| kpi_excluded | true |
| claim_allowed | false |
| third_party_export_allowed | false |
| manual_review_export | boolean (no valid anchor) |

Ageing bucket keys: NOT_OVERDUE, 1-7, 8-30, 31+, UNKNOWN; each object contains order_count and exposure_vnd integers. Summary only counts positive eligible exposure in these buckets. Do not infer the shape of an empty array from its length.
