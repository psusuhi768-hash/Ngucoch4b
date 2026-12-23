# Final Joint UAT Status - NICHE Release Candidate

**Date:** 23 December 2026 (Vietnam time)

**Branch:** `integration/joint-e0172c8`

**Functional RC:** `e4535fea1ac29c01971818490fc390d8ff480361`

**Prior functional RC:** `f7d054dce0e739485c1f112dcb3fe527131061ab`

**Previous documentation checkpoint:** `234c2052289bbcd2e0427326eeb6b2168f325276`

**Backend baseline:** `e0172c8`

**Status: TECHNICAL EVIDENCE RECORDED / NOT SIGNED OFF**

## 1. Release change and evidence provenance

Joint local testing on Windows exposed a clipped detail view for ORD-01255: governance buttons below the evidence list could not be reached. The fix constrains iframe content height and enables internal scrolling. The GitHub comparison from 234c205 to e4535fe confirms 17 additions in frontend/index.html only. Backend, Rule Engine, Database Schema and API Contract were not changed by this fix. The manual Live governance session used the CSS-fixed working tree subsequently committed as e4535fe.

Dev1 (Hạnh Nguyên) supplied screenshots, exported artifacts and terminal logs. Dev2 supplied a local Windows report and Browser E2E/pytest logs. This document records observed and reported evidence, not independent execution by the document author. Joint witnesses and sign-off are not yet recorded.

## 2. Automated verification

| Verification | Result | Scope |
|---|---|---|
| Full regression | 653/653 PASS | Dev1 at d675eab; not a fresh run at final RC |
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

### Export evidence verification

- ORD-01255_evidence_pack.json: MCH-011; APPROVED; version 1; 2,940 VND; impacts_books true; approval_levels 2; 10 unique evidence_refs across 8 tables; all source_found true and every evidence row matches merchant/order scope.
- niche-orders.csv: UTF-8 BOM; 59 unique order IDs, all MCH-011; ORD-01255 matches root cause, action, amount and approval levels; CSV status BOOK_MISMATCH describes order reconciliation, not proposal status.
- No obvious sensitive field names (buyer, telephone, email, token or secret) found in structured key inspection; this is not a comprehensive PII/security certification. Do not attach raw exports to public repository or competition ZIP without dataset-owner approval.

## 4. Coverage boundaries and remaining acceptance

| Item | Status |
|---|---|
| ORD-00373 / ORD-02186 | Prior smoke counts 11/4; Dev2 reports ORD-00373 DUPLICATE_CAPTURE, VNPAY, signed exposure -922,807 VND and L1+L2 display; final-session manual NO_ACTION_WAIT and both case walkthroughs not recorded |
| Source evidence counts | Smoke 4/11/4/10 = 29 reported; Dev1 directly observed 4 and 10 in this session |
| Stale expected_version / revision | Automated logic coverage reported; live version-conflict/revision not exercised (v1 retained) |
| Manual-created author independence | Automated coverage reported; live system-generated proposal scenario differs. L1 may be Accountant or Owner per Backend eligibility; L2 independently identified Owner |
| Export and consent audit events | Proposal events directly observed; separate export/RM/consent event rows and audit refresh still to be recorded; test suite covers audit behavior |
| Consent terms before first opt-in | Terms version displayed N/A for NOT_RECORDED, then correctly stored v1.0-2026-12; PO/BA review needed; test expiry was not a PO-approved production policy |
| CHANNEL_DIAGNOSTICS read after grant | Scope granted, but manual read not exercised; automated coverage reported |
| Real in-flight stale events | Synthetic bridge coverage PASS; not equivalent to all possible live races |
| External AI | OFF-by-default design; deterministic explanation observed; no acceptance of external provider processing |
| Confidence / insufficient data, manual execution | Automated coverage as applicable; no actual financial execution performed; additional product review if required |
| PO/BA screen and business acceptance | PENDING |
| PM release/sign-off | PENDING |

## 5. Release decision and signatures

The observed main live technical journeys passed and the CSS clipping defect was fixed and regression-tested. No claim of complete Joint UAT or fresh full regression at e4535fe. Before sign-off, PO/BA/PM must review open evidence items and explicitly accept remaining limitations or request additional verification; Dev1 and Dev2 confirm their evidence and witness records.

| Role | Acceptance |
|---|---|
| Dev1 | Technical evidence supplied; formal sign-off pending |
| Dev2 | Technical report and logs supplied; formal sign-off pending |
| PO | Pending |
| BA | Pending |
| PM | Pending |

Keep demo data and backups local. Do not commit session tokens, secrets, database, raw exports or raw buyer PII. The release code remains frozen except for approved defect corrections; the updated handover files are documentation only.
