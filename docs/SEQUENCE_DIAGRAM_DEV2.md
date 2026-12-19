# NICHE — Sequence Diagram (Dev2 integration view)

```mermaid
sequenceDiagram
    actor User
    participant UI as PO HTML / Streamlit Component
    participant Host as Streamlit Python Host (Dev2)
    participant Auth as Dev1 FastAPI Auth & Merchant Scope
    participant API as Dev1 Read API / Rule Engine
    participant Agent as Dev2 AI Investigator / Validator
    participant LLM as LLM Provider

    User->>UI: Select Mock or Live mode
    UI->>Host: Component render / user intent
    alt Mock Preview
        Host->>Host: Load captured fixtures; label Mock Preview
    else Live API
        Host->>Auth: GET /api/v1/me (Bearer token)
        Auth-->>Host: Authenticated actor/session
        Host->>Auth: GET /api/v1/merchants (Bearer token)
        Auth-->>Host: Authorized merchant grants
    end
    User->>UI: Select authorized merchant / order
    UI->>Host: select_order(event_id, context_version, merchant_id, order_id)
    Host->>Host: Validate shape, deduplicate, check active context and grant
    alt Invalid, stale or unauthorized
        Host-->>UI: ERROR acknowledgement; do not fetch
    else Valid request
        Host->>API: GET merchant-scoped order detail
        API-->>Host: Deterministic engine output
        Host->>API: GET merchant/order-scoped evidence
        API-->>Host: Attributable evidence records
        Host->>Host: Verify returned merchant/order scope
        Host-->>UI: SUCCESS acknowledgement + sanitized data payload
    end
    User->>UI: Run validated investigation
    UI->>Host: investigate_order(event_id, context_version, order_id)
    Host->>API: Re-read selected order and evidence
    API-->>Host: Engine output + source evidence
    Host->>Agent: Order + evidence
    Agent->>Agent: Filter source_found, scope-check, remove buyer PII
    alt No attributable evidence
        Agent-->>Host: Deterministic NEEDS_REVIEW fallback
    else Evidence available
        Agent->>LLM: Sanitized prompt (no token / buyer PII)
        LLM-->>Agent: Structured JSON candidate
        Agent->>Agent: Validate schema, citations, status, root cause, confidence and action against engine
        alt Output invalid or provider failure
            Agent-->>Host: Deterministic fallback + validation reason
        else Output valid
            Agent-->>Host: Validated explanation and engine-constrained action
        end
    end
    Host-->>UI: Sanitized result payload
    UI->>UI: Render text nodes; keep financial values from engine

    Note over User,API: Governance writes remain disabled until Dev1 confirms stable write endpoints and PO-approved UX.
    Note over Host,LLM: Bearer token and raw buyer PII never enter browser state or LLM prompt.
```

## Ownership notes
- Dev1 owns authentication/authorization, merchant isolation, Rule Engine, API/database and governance enforcement.
- Dev2 owns Streamlit host, bridge, Data Client consumer, AI Investigator, prompt and output validation.
- Browser-supplied merchant/role fields are intent/context only; Dev1 backend remains final authorization authority.
- Mock fixtures are labelled Mock Preview and are never silently substituted after a Live API error.
