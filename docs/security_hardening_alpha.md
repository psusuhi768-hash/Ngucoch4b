# Phase 11.1 — Alpha API and evidence hardening

Base: f1d34fd plus Phase 10.3 investigation patch (334 tests reported by Dev 1).

- Authentication rejects malformed session JSON, invalid session shape, ambiguous duplicate Authorization headers and non-URL-safe demo tokens. Missing/invalid sessions return the existing 401 error envelope. This remains local synthetic session authentication, not production identity verification.
- Ordinary API handler failures are caught by the middleware before a response starts. A generic 500 response and an application log entry with a generated request ID replace raw exception text. Keep Uvicorn `--no-access-log`; this does not sanitize external infrastructure logging or streaming failures after headers have been sent.
- Evidence fields reject non-scalar values, boolean amounts, malformed numeric strings, numeric dates and invalid allocation flags. No new free-text fields are permitted.
- GL evidence adds nullable `account_code` in `source_lines` (and source projection where applicable). Only codes observed in the supplied BTC demo chart are allowed: 111, 112, 131, 511, 641, 642, 6422, 811, 3331, 3387. Unknown codes become null. Raw journal `memo` is omitted. This is an additive schema change, not a universal chart of accounts or an instruction to generate journal postings.
- No new routes, DB migration, token rotation, financial calculations, or approval policy changes.

## Verification

On a local copy of the supplied Phase 10.2 archive with Phase 10.3 applied and the original BTC dataset:
- `python -m pytest tests/test_security_hardening_alpha.py -q`: 10 passed.
- `python -m pytest tests/test_evidence.py tests/test_privacy_alpha.py -q`: 10 passed.

Run full suite on Dev 1 machine; expected 344 tests, not yet independently confirmed. Remaining: end-to-end privacy across browser/model/log/export, stable identity and authorization review, tokenization policy, audit provenance, and joint UAT. Live LLM stays disabled pending security verification.
