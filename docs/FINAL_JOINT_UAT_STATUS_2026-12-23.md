# Final Joint UAT Status - NICHE Release Candidate

**Date:** 23 December 2026  
**Branch:** `integration/joint-e0172c8`  
**Release Candidate:** `f7d054dce0e739485c1f112dcb3fe527131061ab`  
**Backend baseline:** `e0172c8`  
**Status:** **PENDING - NOT SIGNED OFF**

## 1. Purpose

This record separates Dev1-reported release evidence from Joint UAT evidence that still must be produced by Dev1, Dev2 and PO/BA together. It is not a declaration of Joint UAT completion.

## 2. Evidence reported by Dev1

| Verification | Reported result | Scope / qualification |
|---|---|---|
| Full regression | 653/653 PASS at `d675eab` | This count belongs to `d675eab`; it is not a fresh full-suite run at RC `f7d054d`. |
| Backend Live API smoke | PASS | Dev1 reports local Windows verification. |
| Browser E2E | PASS | MCH-018 and MCH-011 before the final merchant-label change. |
| JavaScript context isolation, fail-closed and merchant-label checks | 11 test groups PASS | Dev1-reported. |
| Live dashboard after final merchant-label change | PASS | MCH-018 verified by Dev1; MCH-011 E2E should be repeated against the final revision. |
| Windows launcher | START, DEMO LOGIN and STOP PASS | Dev1-reported. |
| External AI | Disabled by default | Deterministic explanation/fallback remains the release behavior. |

These results are source-team evidence. They are recorded as reported, not as tests independently executed by this document.

## 3. Joint UAT execution status

No completed, jointly witnessed UAT log was available when this status record was prepared. Therefore every scenario below remains **NOT RUN / PENDING** until the team records the build, account, steps, observed result, evidence and witness.

| Scenario | Required verification | Current status |
|---|---|---|
| RC identity | Confirm both machines / checkouts use RC `f7d054d` and Backend baseline `e0172c8` | PENDING |
| MCH-018 Accountant | Authenticate, view only MCH-018 and its authorized orders/evidence | PENDING |
| MCH-011 Accountant | Authenticate, view only MCH-011 and its authorized orders/evidence | PENDING |
| Tenant isolation | Switch merchant/session; old tenant data, drafts, modal and order state must clear; stale events rejected | PENDING |
| Snapshot validation | Missing/null/mismatched snapshot fails closed; valid matching snapshot recovers | PENDING |
| Mandatory order set | Verify ORD-00047, ORD-00373, ORD-02186 and ORD-01255 statuses/actions/amount bases against Backend | PENDING |
| Evidence integrity | Verify evidence counts 4 / 11 / 4 / 10 (29 total), exact merchant/order scope, source_found=true and citations | PENDING |
| NO_ACTION_WAIT | ORD-02186 stays IN_TRANSIT / NO_ACTION_WAIT; no proposal, approval or loss claim | PENDING |
| Confidence / review | Low confidence and insufficient evidence block financial approval; missing sources are displayed accurately | PENDING |
| Maker-Checker L2 | ORD-01255 requires independent Owner L2; same identity cannot approve both levels | PENDING |
| Proposal versioning | Refresh proposal_version; stale expected_version is rejected and UI refreshes | PENDING |
| Consent / RM | Owner-only consent grant/withdraw; RM uses separate read-only token and assigned scope; withdrawn consent is denied | PENDING |
| Exports | Orders CSV and Evidence Pack are Backend-generated; verify content, authorization, audit and CSV UTF-8 BOM | PENDING |
| Browser stability | No JavaScript errors after Dashboard, Queue, Pending, Channels, Consent, Order Detail, reset and recovery scenarios | PENDING |
| Human/PO acceptance | Action Draft, copy, source labels, safeguards, screen visibility and limitations accepted by PO/BA | PENDING |

## 4. Minimum execution record to complete this report

For each scenario record:

- RC commit SHA and Backend baseline actually tested.
- Local account identity (never the token), merchant scope and role.
- Exact steps / order ID / expected outcome.
- Actual outcome: PASS or FAIL.
- Screenshot, test output, browser console evidence or API response with secrets/PII removed.
- Tester and witness (Dev1 / Dev2 / PO/BA), plus timestamp.

Do not paste Bearer tokens, API keys, session files, raw buyer PII or application database contents into this record.

## 5. Blockers / release decision

1. Final Joint UAT is not signed off.
2. Re-run or jointly witness the MCH-011 Browser E2E after the final merchant-label change; the current Dev1 report confirms the post-change live dashboard on MCH-018 only.
3. Complete tenant-isolation, snapshot recovery, four mandatory order/evidence, Maker-Checker, consent/RM, exports, audit and PO/BA checks against RC `f7d054d`.
4. Only after the test record is completed and accepted by Dev1, Dev2 and PO/BA should this status be changed to PASS / SIGNED OFF.

## 6. Scope protection

This UAT handover is documentation-only. It does not authorize changes to Backend, Rule Engine, Database Schema, API Contract or accepted frontend code. Any newly discovered defect must be reported with reproducible evidence and owner approval before a code change.
