# NICHE Dev2 QA / Joint Handoff — 2026-12-22

## Scope
- Reviewed the uploaded `Ngucoch4b.zip` in an isolated working copy.
- Removed the obsolete top-level `test/` directory. It contained a stale `test_llm_experiment.py` with the same module basename as the maintained `tests/test_llm_experiment.py`, which caused pytest import/collection conflicts.
- Updated four stale assertions in `tests/test_investigator.py` to match the current safety contract: unsafe completion prose is rejected; safe evidence-bounded prose is accepted; internal cash review explicitly prohibits third-party claims/exports; and `NO_ACTION_WAIT` uses the current English fallback wording.

## Verification
- `tests/test_investigator.py`: **35 passed**.
- Full suite collection: **649 tests collected**.
- Full-suite execution did not complete within the available run window. The run repeatedly stalled early in `tests/test_cash_review.py` around the merchant-wide KPI evaluation path. Therefore no full-regression pass is claimed.
- Dataset was mounted locally from the supplied competition dataset archive for investigation/testing, but is intentionally excluded from this handoff ZIP because the repository `.gitignore` explicitly treats raw dataset files as local-only due to potential buyer data.

## Secret scan
- No `.env` file, PEM/key file, credentials file, OpenAI-style `sk-...` key, GitHub PAT pattern, or long Bearer token was found in the reviewed project tree.
- `.env.example` contains blank credential fields and placeholder configuration only.
- The nested `hack4biz_dev2_dataclient_v2.zip` was also scanned for common key patterns; no matches found.
- This is a pattern-based scan, not a guarantee against every possible secret format. Keep real keys in local `.env` only and rotate any key that may have been pasted into a public/shared location.

## Dev1 follow-up
- Please confirm the canonical joint branch/checkpoint and run the full regression suite in the intended Windows/backend environment.
- The merchant-wide KPI evaluation path needs a performance investigation because it did not finish in the isolated test environment.
- No GitHub push or merge was performed.
