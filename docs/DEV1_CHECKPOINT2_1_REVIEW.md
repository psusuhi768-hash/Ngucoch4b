# DEV 2 → DEV 1 — CHECKPOINT 2.1 REVIEW HANDOVER

Date: 13/12/2026
Package: `NICHE_Dev2_pre_dev1_review_2_1.zip`

## Scope of this handover
This is a code-review package for Dev 1, not a completed Alpha Demo and not a claim that browser E2E or Live API integration has passed.

## Changes included in Checkpoint 2.1
1. Fixed the Streamlit bootstrap defect: `app.py` called `load_dotenv()` without importing it. Added `from dotenv import load_dotenv`.
2. Kept the Custom Component bridge and versioned event/context validation from Checkpoint 2.
3. Kept Python-owned Live session establishment via `GET /api/v1/me` and `GET /api/v1/merchants`; browser-supplied role/merchant values remain untrusted selectors.
4. Kept tenant context reset, stale-context rejection, event deduplication, and disabled prototype governance writes.
5. Updated `formatVND()` so null/undefined/empty values render `N/A`, not VND 0.
6. Wired the documented `SYSTEM_PROMPT` from `agent/prompts.py` as the actual system-role message in `agent/llm_experiment.py` and added a parity regression test.
7. Fixed deterministic fallback mapping for `INTERNAL_CASH_REVIEW` and `MARK_NO_ACTION`.
8. Added `docs/PROMPT_ENGINEERING_DOCUMENT.md` and `docs/DEV2_PRE_PO_CHECKLIST.md`.

## Verification performed in this build environment
- `python -m pytest tests -q`: 63 passed.
- `python -m compileall -q .`: passed.
- JavaScript syntax: extracted all four inline scripts from `frontend/index.html`; `node --check` passed for each.
- ZIP integrity: to be checked after packaging.
- Streamlit browser runtime: NOT RUN; Streamlit is not installed in this build environment.
- Live API: NOT RUN; no reachable backend/session token was available.

## Known remaining gaps — do not mark DONE
1. PO HTML visual dashboard/queue/detail/channel cards still use prototype in-browser data. Backend read payloads are fetched into Python but are not yet fully bound into every visual component.
2. AI Investigator and Validator are implemented/tested at Python level, but a verified UI event → AI call → safe result display flow is not complete.
3. Browser E2E and Live Read API tests must be run on a machine with Streamlit and a reachable Dev 1 backend.
4. Safe rendering of API/LLM text into the existing `innerHTML` templates is not complete. Do not inject untrusted API/LLM strings into those templates until safe rendering is implemented.
5. Governance writes remain disabled. Do not enable until Dev 1 provides a stable commit and confirmed request/response schemas/permission rules.
6. Phase 9.2/9.3/9.4 must not be assumed available from the `e26b13b` baseline unless Dev 1 confirms a new commit hash.
7. Channel Recommendation / VPBank Alternative is not implemented as a live, evidence-backed feature. Needs BA/PO-approved criteria and sourced VPBank data or clearly labeled assumptions.

## Review requested from Dev 1
- Review the Checkpoint 2.1 diff, especially bootstrap, event validation/context isolation, Data Client scope checks, AI validation and prompt parity.
- Confirm whether any event/schema changes are required before the next frontend binding checkpoint.
- Provide a stable commit hash for Phase 9.2/9.3/9.4 before Dev 2 integrates those APIs.
- Provide a reachable local backend setup and test-session procedure for MCH-018 and MCH-011. Do not send bearer tokens through GitHub or commit them.
- Confirm actual field names/role values from the latest backend for merchant grants and order/evidence responses.

## Next Dev 2 checkpoint
- Bind captured/API-backed summary, channel, order list, order detail and evidence fields into the existing PO visual components without redesigning the PO layout.
- Wire the investigation UI event to the Investigator and render only validated output through safe text rendering.
- Verify browser runtime and then Live Read API against the confirmed backend commit.


## Checkpoint 2.2 additions
- Added a PII-filtered Python-to-component `ui_payload` for dashboard, selected order, evidence, and investigation result.
- Added a safe DOM-rendered backend data panel; dynamic API/AI strings are assigned with `textContent`.
- Added a real UI `Run validated investigation` event that invokes the existing evidence-bounded Investigator in Python.
- Added channel metrics display only; recommendation/ranking remains pending because no backend recommendation endpoint exists in the supplied handover.
- PO prototype cards are still not fully data-bound. The separate verified panel explicitly distinguishes real fetched values from prototype visuals.
- Browser runtime and Live API remain unverified in this build environment.
