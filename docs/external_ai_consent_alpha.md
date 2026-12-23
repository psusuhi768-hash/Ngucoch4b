# NICHE — External AI Processing Consent (20 Dec 2026)

**Candidate contract.** Based on integration checkpoint
`08fc38b17cb02274e8c058762457d2053fa85125`. Requires PO/privacy/security
approval of the proposed terms and provider before any real dataset is sent.
This change does not authorize real external data transfer by itself.

## Purpose and non-breaking separation

- Existing `REVENUE_DIAGNOSTICS` consent, `VERIFIED_REVENUE` and
  `CHANNEL_DIAGNOSTICS`, existing RM endpoint and semantics remain separate.
- New purpose: `AI_ASSISTED_INVESTIGATION`.
- New canonical data scope: exactly `["EXTERNAL_AI_PROCESSING"]`.
- Candidate terms version: `external-ai-v1-2026-12-20`.
- Candidate provider/model/URL from Dev2's handover:
  `TokenHarbor`, `claude-fable-5.2`,
  `https://tokenharbor.ai/v1/chat/completions`.
  The model/recipient have not been independently certified in this patch.
- Provider/model/URL are bound to this immutable policy version. Changing
  them or the approved terms requires a new version and fresh merchant consent.
- Use existing merchant_consents and audit_logs tables; no migration or
  Rule Engine changes. Existing RM consent routes exclude the AI purpose,
  preventing UI ambiguity and cross-purpose withdrawal.
- An active authenticated OWNER of the requested merchant may grant, list,
  withdraw and request authorization. The grantor must remain an active OWNER
  for consent to authorize processing. Other owners of that merchant may
  request authorization. ACCOUNTANT and RM may not.
- The server determines the actor from the bearer session. No actor/merchant
  overrides in request JSON. Consent uses UTC-aware expiry, explicit opt-in,
  approved version and exact scope. Expired, withdrawn, revoked, malformed
  and incorrect-purpose consents cannot authorize.
- Audit writes are transactional: if an audit write fails, grant/withdraw/
  authorization fails. Audit records authorization, not proof that a provider
  actually received a prompt or produced a response.

## Default disabled

Backend process environment:

```dotenv
NICHE_EXTERNAL_AI_CONSENT_ENABLED=false
```

If absent or not exactly `true`, grant and authorization are denied
(`403 EXTERNAL_AI_DISABLED`). Listing and withdrawal continue to work for
owners even while disabled. The policy flag must remain false until approval.
For isolated automated tests only, the test suite sets the flag true internally.

Frontend defaults remain:

```dotenv
ENABLE_LIVE_LLM=false
LLM_DATA_PROCESSING_CONSENT=false
```

No real keys or session tokens appear in this patch. Do not set any flags true
to bypass consent. In the current baseline, Backend permission is separate
from these frontend flags. No external request is made by any new Backend endpoint.

## API contract

All paths use the prefix `/api/v1/merchants/{merchant_id}/external-ai-consents`.
All require the authenticated owner's existing bearer session.
Response bodies are direct JSON objects/arrays (not a data envelope).
Existing `/consents` and RM routes remain unchanged for RM data.

### GET collection — 200

Returns an array of AI-purpose consent rows only, including consent_id,
merchant_id, consented_by, role, timestamp, consent_purpose,
consent_text_version, data_scope, expiry, status, withdrawn_by, withdrawn_at,
provider/model/base_url (provided for the current policy version).
May include historical withdrawn or expired rows. A GRANTED row is not
sufficient by itself to enable external processing.

### POST collection — 201

Example **candidate** consent request; expiry is illustrative, choose a
future timezone-aware time at approved UAT.

```json
{
  "opt_in": true,
  "consent_purpose": "AI_ASSISTED_INVESTIGATION",
  "consent_text_version": "external-ai-v1-2026-12-20",
  "data_scope": ["EXTERNAL_AI_PROCESSING"],
  "expiry": "2026-12-22T18:00:00+07:00",
  "provider": "TokenHarbor",
  "model": "claude-fable-5.2",
  "base_url": "https://tokenharbor.ai/v1/chat/completions"
}
```

Returns the newly persisted row. Refuses duplicate active consent, missing
or false opt-in, obsolete terms, unknown/mixed scopes, wrong destination,
invalid expiry, unknown fields, wrong role or merchant.

### POST /authorize — 200

Must be called freshly from server-side frontend immediately before each
external provider invocation, including Investigate and Regenerate.
Do not cache the positive response or use a successful consent grant/list
as substitute authorization. No provider calls are made in this endpoint.

```json
{
  "order_id": "ORD-00047",
  "provider": "TokenHarbor",
  "model": "claude-fable-5.2",
  "base_url": "https://tokenharbor.ai/v1/chat/completions"
}
```

Positive response (IDs and expiry below are schematic):

```json
{
  "authorized": true,
  "merchant_id": "MCH-018",
  "order_id": "ORD-00047",
  "consent_id": "CST-...",
  "authorization_id": "AUD-...",
  "consent_purpose": "AI_ASSISTED_INVESTIGATION",
  "consent_text_version": "external-ai-v1-2026-12-20",
  "data_scope": ["EXTERNAL_AI_PROCESSING"],
  "expiry": "2026-12-22T11:00:00+00:00",
  "provider": "TokenHarbor",
  "model": "claude-fable-5.2",
  "base_url": "https://tokenharbor.ai/v1/chat/completions"
}
```

The Backend checks the specific order belongs to the merchant and records
`EXTERNAL_AI_PROCESSING_AUTHORIZED` in audit with consent_id and order_id.
No financial/evidence/customer values or secrets appear in this response.
The caller must verify every binding and still enforce frontend Live-mode,
approval flags, PII masking/minimization and output validation.
Any HTTP error, timeout, inconsistent/missing field or context change
must block provider transmission; do not reuse an earlier authorization.

### POST /{consent_id}/withdraw — 200

Body `{}` or `{"reason":"Consent withdrawn by Owner"}`.
Returns WITHDRAWN record and writes an append-only audit event.
Withdrawal prevents subsequent authorization, including when global policy
is disabled. It does not by itself cancel an already in-flight request or
erase data previously sent to a third party.

### Error contract

Same envelope as existing Backend: `{"error":{"code":"...","message":"...","request_id":"..."}}`.
401 UNAUTHENTICATED; 403 FORBIDDEN / EXTERNAL_AI_DISABLED / CONSENT_REQUIRED;
404 NOT_FOUND (including wrong-purpose consent or unknown scoped order);
409 INVALID_STATE (duplicate, repeated withdrawal or audit rollback);
422 VALIDATION_ERROR; 503 SERVICE_UNAVAILABLE for SQLite operational errors.
Every response remains non-cacheable.

## Dev2 implementation boundary

1. Add explicit owner-only consent controls, separate from RM consent UI.
   Present PO-approved terms and the exact provider/model/recipient before opt-in.
   Never grant automatically.
2. Replace guessed scope aliases and cached list-based checks with the new
   authenticated POST authorize call from a common server-side gate.
   Verify recipient and the exact merchant/order returned before provider request.
3. Only allowlisted, masked, necessary order/evidence fields may be used.
   No direct buyer identity, contacts, raw files, bearer tokens or arbitrary logs.
4. Generated text is explanation/draft only. Canonical amounts, status and actions
   stay protected and must be validated. No financial write or auto-send.
5. Use explicit deterministic/blocked labels. Provider errors cannot be
   presented as successful Live LLM. Never use Mock fallback in Live API mode.
6. Do not expose secrets to HTML/browser. Use local environment or approved secret store.
7. No model invocation in this Backend patch. The preflight authorizes one
   immediate call in the trusted application; it is not a network proxy,
   single-use capability token or atomic guarantee against withdrawal while
   a request is in flight. Production egress enforcement and provider retention/
   privacy review remain outside this Alpha change.

## Verification

Run (Windows PowerShell from repository root):

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_external_ai_consent.py -v
.\.venv\Scripts\python.exe -m pytest tests/test_consent_alpha.py tests/test_external_ai_consent.py -q --tb=short
```

New tests use isolated temporary application databases and demo sessions.
Some order/RM tests require the same restricted original BTC dataset
already present in the local integration worktree. No dataset is shipped.
Run full suite before integration and independently verify Browser E2E.
