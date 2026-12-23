# Final Joint UAT Status - NICHE Release Candidate

**Date:** 23 December 2026 (Vietnam time)

**Branch:** `integration/joint-e0172c8`

**Functional RC:** `e4535fea1ac29c01971818490fc390d8ff480361`

**Prior functional RC:** `f7d054dce0e739485c1f112dcb3fe527131061ab`

**Test-suite cleanup checkpoint:** `e40e9522258566a046477f37d66ecd35820c1688` (test-only; release application unchanged)

**Previous documentation checkpoint:** `7ad88a1d5583c5536147b1c49d16db564dc6c682` (earlier `234c2052289bbcd2e0427326eeb6b2168f325276`)

**Backend baseline:** `e0172c8`

**Status: TECHNICAL EVIDENCE RECORDED / NOT SIGNED OFF**

## 1. Release change and evidence provenance

Joint local testing on Windows exposed a clipped detail view for ORD-01255: governance buttons below the evidence list could not be reached. The fix constrains iframe content height and enables internal scrolling. The GitHub comparison from 234c205 to e4535fe confirms 17 additions in frontend/index.html only. Backend, Rule Engine, Database Schema and API Contract were not changed by this fix. The manual Live governance session used the CSS-fixed working tree subsequently committed as e4535fe.

The subsequent GitHub comparison from 7ad88a1 to e40e952 confirms one deletion only: the obsolete 65-line test/test_llm_experiment.py. The maintained tests/test_llm_experiment.py already covers all three legacy scenarios and additional provider controls. No application code changed.

Dev1 (Hạnh Nguyên) supplied screenshots, exported artifacts and terminal logs. Dev2 supplied a local Windows report and Browser E2E/pytest logs. This document records observed and reported evidence, not independent execution by the document author. Joint witnesses and sign-off are not yet recorded.

## 2. Automated verification

| Verification | Result | Scope |
|---|---|---|
| Full regression | 653/653 PASS | Dev1 Windows at 7ad88a1 (functional RC e4535fe), 695.28s (11:35); run before test-only cleanup |
| Legacy experiment test | 1 PASS, 2 FAIL | Obsolete urlopen monkeypatch; incompatible with hardened build_opener transport; superseded duplicate removed at e40e952 |
| Default root pytest collection | 653 collected, no errors | After legacy deletion; prior collection conflict resolved |
| Maintained LLM experiment tests | 8/8 PASS, 0.05s | After legacy deletion; included in canonical 653; transport mocked, no live external provider |
| Backend Alpha / Live API smoke | PASS | Reported; four demo orders and 401/cross-merchant 403/RM 403 |
| Governance/consistency/lifecycle/L2/consent/exports | 48/48 PASS | Dev2 at f7d054d; Python 3.13.17, 122.03s; test database |
| JS Context Runtime | 11/11 groups PASS | Dev1 after CSS fix |
| Targeted frontend pytest | 12/12 PASS | Dev1 after CSS fix |
| Browser E2E | MCH-018 and MCH-011 PASS | Dev1 after CSS fix; authenticated Live read-only views; no JS errors |
| Context reset, missing/null snapshot, wrong merchant snapshot, recovery, foreign summary | 5 synthetic bridge scenarios PASS per merchant | Separate from actual Live writes |
| Windows launcher | SETUP, START, DEMO_LOGIN, STOP PASS | Dev2 reported at f7d054d; Dev1 restarted after fix |
| git diff --check | PASS | CSS fix before commit |

## 3. Manual Live UAT record

Tester: Dev1; local synthetic demo identities; 23 Dec 2026. Witness: not recorded. Screenshots and exported files retained in private test evidence.

| ID | Scenario / account | Observed result | Status |
|---|---|---|---|
| UAT-01 | MCH-018 / USR-001 Dashboard | Live authenticated; Organic Góc Bếp; actual 10,435,640 VND; match 86.54% | PASS |
| UAT-02 | ORD-00047 / USR-001 | COD_NOT_REMITTED, CLAIM, 418,460 VND, 4 cited records, Rule Engine explanation, no external action | PASS |
| UAT-03 | Switch to MCH-011 / USR-004 | Denim Dust Studio, actual 48,456,219 VND, match 85.19%, net exposure 118,538; no old merchant values observed | PASS |
| UAT-04 | ORD-01255 / USR-004 create | STALE_FEE_SCHEDULE, JOURNAL_CORRECTION 2,940 VND, open exposure 0, 10 records/8 tables; proposal created | PASS |
| UAT-05 | USR-004 submit | Pending L1, proposal version 1 | PASS |
| UAT-06 | USR-005 approve L1 | Pending L2, impacts_books true | PASS |
| UAT-07 | USR-005 remains logged in | Self-Approval Blocked; no L2 button | PASS (UI; direct rejection covered by pytest) |
| UAT-08 | Independent Owner USR-006 approve L2 | APPROVED, ready for manual execution; not EXECUTED | PASS |
| UAT-09 | USR-006 exports | JSON Evidence Pack and Orders CSV downloaded and parsed | PASS |
| UAT-10 | Audit Log | Investigation, create, submit, L1 and L2 events observed with correct actor and proposal version 1 | PASS for observed proposal events |
| UAT-11 | Owner consent initial state | NOT_RECORDED; unchecked opt-in | PASS for initial gate; terms display issue noted |
| UAT-12 | RM / MCH-011 / VERIFIED_REVENUE without consent | HTTP 403; no diagnostics shown | PASS |
| UAT-13 | USR-005 grants | GRANTED, v1.0-2026-12, VERIFIED_REVENUE and CHANNEL_DIAGNOSTICS; expiry 24 Dec 23:59:59 ICT (test value) | PASS |
| UAT-14 | RM / MCH-011 after grant | VERIFIED_REVENUE aggregate, 59 orders, 46 matched, 85.19%, financing_eligible false | PASS |
| UAT-15 | USR-005 withdraws | WITHDRAWN, unchecked opt-in | PASS |
| UAT-16 | RM after withdrawal | HTTP 403 CONSENT_REQUIRED; no diagnostics displayed | PASS |
| UAT-17 | ORD-00373 / USR-004 | DUPLICATE_CAPTURE, REFUND 931,000 VND; signed exposure -922,807; 11 evidence records/7 source tables; impacts_books true; create and submit v1 | PASS |
| UAT-18 | ORD-00373 / USR-005 | Return for Revision with canonical reason Evidence needs verification; Backend accepted; Proposed v2 | PASS |
| UAT-19 | ORD-00373 / USR-004 | Save Revision -> Proposed v3; resubmit -> Pending L1 v3; no financial execution | PASS |
| UAT-20 | Audit revision sequence | PROPOSAL_CREATED and PROPOSAL_SUBMITTED v1 (USR-004); PROPOSAL_RETURNED v2 (USR-005); PROPOSAL_REVISED and PROPOSAL_SUBMITTED v3 (USR-004) | PASS |
| UAT-21 | Audit persistence / exports / consent / RM | 17 existing MCH-011 records after restart; EXPORT_EVIDENCE_PACK and EXPORT_ORDERS (USR-006), CONSENT_GRANTED and CONSENT_WITHDRAWN (USR-005), RM_DATA_ACCESSED (USR-RM-001) observed | PASS |
| UAT-22 | ORD-02186 / USR-001 | IN_TRANSIT, NO_ACTION_WAIT; expected net 120,990 VND; exposure 0; difference and action amount N/A; 4 verified records/4 tables; approval/export controls disabled; no proposal | PASS |

### Export evidence verification

- ORD-01255_evidence_pack.json: MCH-011; APPROVED; version 1; 2,940 VND; impacts_books true; approval_levels 2; 10 unique evidence_refs across 8 tables; all source_found true and every evidence row matches merchant/order scope.
- niche-orders.csv: UTF-8 BOM; 59 unique order IDs, all MCH-011; ORD-01255 matches root cause, action, amount and approval levels; CSV status BOOK_MISMATCH describes order reconciliation, not proposal status.
- No obvious sensitive field names (buyer, telephone, email, token or secret) found in structured key inspection; this is not a comprehensive PII/security certification. Do not attach raw exports to public repository or competition ZIP without dataset-owner approval.

## 4. Coverage boundaries and remaining acceptance

| Item | Status |
|---|---|
| ORD-00373 / ORD-02186 | Both directly checked in final manual session; ORD-00373 REFUND and revision; ORD-02186 NO_ACTION_WAIT with validated explanation |
| Source evidence counts | 4/11/4/10 = 29 directly observed on Live UI across the four sample orders |
| Stale expected_version / revision | Live revision v1 -> v2 -> v3 and resubmit verified; stale expected_version rejection and revision after L2 still not manually exercised; automated coverage available |
| Manual-created author independence | Automated coverage reported; live system-generated proposal scenario differs. L1 may be Accountant or Owner per Backend eligibility; L2 independently identified Owner |
| Export and consent audit events | Directly observed all listed export, RM read, consent and proposal lifecycle events; persistence after restart observed |
| Consent terms before first opt-in | Terms version displayed N/A for NOT_RECORDED, then correctly stored v1.0-2026-12; PO/BA review needed; test expiry was not a PO-approved production policy |
| CHANNEL_DIAGNOSTICS read after grant | Scope granted, but manual read not exercised; automated coverage reported |
| Real in-flight stale events | Synthetic bridge coverage PASS; not equivalent to all possible live races |
| External AI | OFF-by-default design; deterministic explanation observed; no acceptance of external provider processing |
| Confidence / insufficient data, manual execution | Automated coverage as applicable; no actual financial execution performed; additional product review if required |
| PO/BA screen and business acceptance | PENDING |
| PM release/sign-off | PENDING |

## 5. Release decision and signatures

The observed main live technical journeys passed and the CSS clipping defect was fixed and regression-tested. Fresh canonical regression completed on functional RC e4535fe (HEAD 7ad88a1); test-only cleanup verified by collection and targeted tests. No claim of complete Joint UAT or a full re-run after test-only cleanup. Before sign-off, PO/BA/PM must review open evidence items and explicitly accept remaining limitations or request additional verification; Dev1 and Dev2 confirm their evidence and witness records.

| Role | Acceptance |
|---|---|
| Dev1 | Technical evidence supplied; formal sign-off pending |
| Dev2 | Technical report and logs supplied; formal sign-off pending |
| PO | Pending |
| BA | Pending |
| PM | Pending |

Keep demo data and backups local. Do not commit session tokens, secrets, database, raw exports or raw buyer PII. The release code remains frozen except for approved defect corrections; the latest handover update is documentation only. Keep the Windows regression and legacy-failure logs, screenshots and stakeholder witness details in the private UAT evidence folder. Neither raw dataset nor session tokens belong in the release ZIP.
