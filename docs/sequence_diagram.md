# NICHE — Sequence Diagram (Alpha baseline)
Source: backend 2c69a74; API Specification v2.1. Dev2 latest supplied package 14/12. Backend verified at API level; planned frontend governance bindings and live LLM not yet accepted.

## 01 — Analyze · Forecast · Evaluate
Read path: implemented backend; frontend runtime binding still subject to integration testing.
```mermaid
sequenceDiagram
    autonumber
    participant U as Merchant user
    participant UI as PO HTML / UI
    participant H as Streamlit host
    participant A as FastAPI
    participant E as Rule Engine
    participant D as BTC SQLite
    Note over U,D: 01  Establish authorized context
    U->>UI: Choose session / merchant
    UI->>H: Event + context_version
    H->>A: GET /me + /merchants (Bearer)
    A-->>H: Authorized grants or 401/403
    Note over U,D: Reject stale event, clear protected state on context change. Mock preview is explicit, never automatic fallback.
    Note over U,D: 02  Build scoped merchant snapshot
    H->>A: GET summary / channels / orders / queues
    A->>E: Authorize, scope, evaluate on cache miss
    E->>D: Read source records (read-only)
    D-->>E: Contracts / payments / settlement / bank / books
    E-->>A: Forecast + reconcile + evaluate + analyze
    A-->>H: Scoped KPIs, queues and masked display
    H-->>UI: Bind live fields, preserve null and coverage
    Note over U,D: 03  Read evidence & recommendations
    UI->>H: Select order / channel analysis
    H->>A: GET order, evidence / channel-recommendations
    A-->>H: Expected net, dates, exposure, citations, conditional KEEP
    H-->>UI: Show G1-G3, G4 watchlist, separate Cash banner
```

## 02 — Evidence-bounded investigation
Live LLM remains disabled pending security sign-off. Model branch is conditional, not an Alpha acceptance claim.
```mermaid
sequenceDiagram
    autonumber
    participant U as Merchant user
    participant H as Streamlit host
    participant A as FastAPI
    participant I as AI Investigator
    participant L as LLM (gated)
    participant S as Application DB
    Note over U,S: 01  Collect authoritative evidence
    U->>H: Investigate selected order
    H->>A: GET order + evidence
    A-->>H: Scoped facts + verified evidence_refs
    H->>I: Order + canonical evidence, omit buyer_display
    Note over U,S: Typed allowlist, source_found, exact scope and citation checks, no token, raw prompt, arbitrary PII.
    Note over U,S: 02  Explain without changing engine decision
    I->>I: Typed fields, action/status consistency
    Note over U,S: Current Alpha: model disabled. Deterministic Vietnamese explanation, insufficient evidence blocks actionable draft.
    I->>L: Optional future sanitized request only after security gate
    L-->>I: Structured candidate, validate or fallback
    I-->>H: Engine facts + safe explanation / draft
    H-->>U: Show evidence, confidence and proposed action
    Note over U,S: 03  Save optional investigation (implemented backend)
    H->>A: POST order/investigations {}
    A->>S: Validate engine + save deterministic history and audit atomically
    S-->>A: Commit or rollback
    A-->>H: 201 investigation_id, cited_ids, FALLBACK
    Note over U,S: No raw LLM prose persisted, no automatic proposal or execution. Frontend persistence integration to verify.
```

## 03 — Maker-Checker · Export · Manual recording
All write calls require authenticated scope, current proposal_version and server-side gates.
```mermaid
sequenceDiagram
    autonumber
    participant M as Maker / L1
    participant H as App / Data Client
    participant G as Governance API
    participant S as Application DB
    participant C as Owner (L2 / assigned)
    participant X as External system
    Note over M,X: 01  Create and submit
    M->>H: Review and propose
    H->>G: POST proposals (order_id, intent) / submit
    G->>S: Validate engine evidence, write proposal + audit
    G-->>H: PROPOSED v1 / PENDING_L1
    M->>H: Approve L1 (eligible actor)
    H->>G: POST approvals {expected_version, approval_level:1}
    G-->>H: APPROVED or PENDING_L2, server capability flags
    Note over M,X: 02  Independent L2 when required
    Note over M,X: If no eligible Owner: status PENDING_L2, display PENDING_SECOND_APPROVER, no export or execution.
    C->>H: Use independent authenticated session
    H->>G: POST approvals {expected_version, approval_level:2}
    G->>S: Check user + verified identity + version, audit
    G-->>H: APPROVED or CLOSED_NO_ACTION, 409 on conflict
    Note over M,X: Reject / return / revise are server transitions. Return and revise each increment version, old approvals do not count.
    Note over M,X: 03  Approved financial proposal only
    H->>G: POST evidence-pack (version, format) / confirm-owner
    G-->>H: Verified export / owner confirmation, audit committed
    C->>X: Assigned Owner acts outside NICHE (demo simulation)
    H->>G: Assigned Owner records manual-execution + actual reference
    G-->>H: EXECUTED record, no financial execution API
```

## 04 — Consent · RM · Tenant isolation
RM access is separate from merchant memberships. No loan decision, no raw order-level data.
```mermaid
sequenceDiagram
    autonumber
    participant O as Merchant Owner
    participant H as App / Data Client
    participant A as FastAPI / Auth
    participant S as Application DB
    participant R as RM user
    participant E as Rule Engine
    Note over O,E: 01  Explicit opt-in
    O->>H: Review terms, opt in, scope and expiry
    H->>A: POST merchant/consents (Bearer)
    A->>S: Owner check, persist GRANTED + audit
    A-->>H: 201 Consent object
    Note over O,E: 02  RM diagnostics
    R->>H: Select assigned merchant and scope
    H->>A: GET /rm/merchants/{id}/diagnostics?scope=...
    A->>S: Check RM assignment and effective consent
    Note over O,E: Missing, expired or withdrawn consent: HTTP 403 CONSENT_REQUIRED, do not release protected diagnostics.
    A->>E: Read scoped aggregate snapshot only if permitted
    E-->>A: Summary / channel diagnostics
    A-->>H: Scoped aggregates, financing_eligible=false
    Note over O,E: 03  Withdraw consent
    O->>H: Withdraw consent
    H->>A: POST consents/{consent_id}/withdraw
    A->>S: Persist WITHDRAWN + audit atomically
    A-->>H: 200 WITHDRAWN
    R->>H: Request diagnostics again
    H->>A: GET diagnostics
    A-->>H: 403 CONSENT_REQUIRED, clear denied context
```
