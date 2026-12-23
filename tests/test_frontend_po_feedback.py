from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_medium_missing_sources_uses_normalized_confidence_key():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "${confidenceKey === 'MEDIUM' && (order.confidenceMissingSources || []).length ?" in html
    assert "${order.confidence === 'MEDIUM' && (order.confidenceMissingSources || []).length ?" not in html


def test_no_action_wait_hides_verified_fallback_label():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "${order.investigationFallback && !order.isSystemNoAction ?" in html


def test_live_proposal_binding_uses_canonical_status_version_and_capabilities():
    html=(ROOT/"frontend"/"index.html").read_text(encoding="utf-8")
    assert "proposalVersion:p.proposal_version ?? null" in html
    assert "canApproveL1:p.can_approve_l1===true" in html
    assert "canApproveL2:p.can_approve_l2===true" in html
    assert "Multiple Backend proposals exist" in html
    assert "proposalByOrder" not in html


def test_unverified_llm_explanation_is_not_rendered_in_browser():
    html=(ROOT/"frontend"/"index.html").read_text(encoding="utf-8")
    assert "payload.investigation.ai_explanation" not in html
    assert "Backend integration pending — prototype action is disabled." not in html


def test_us06_uses_backend_display_and_checker_availability_fields():
    html=(ROOT/"frontend"/"index.html").read_text(encoding="utf-8")
    assert "const displayStatus = proposal && typeof proposal.display_status === \"string\" && proposal.display_status" in html
    assert "l2CheckerAvailable:typeof p.l2_checker_available==='boolean'?p.l2_checker_available:null" in html
    assert "eligibleL2CheckerCount:Number.isInteger(p.eligible_l2_checker_count)?p.eligible_l2_checker_count:null" in html
    assert "order.displayStatus === 'PENDING_SECOND_APPROVER'" in html
    assert "order.canApproveL2 === true" in html


def test_live_consent_and_audit_use_v21_field_names():
    html=(ROOT/"frontend"/"index.html").read_text(encoding="utf-8")
    assert "consent.consented_by" in html and "consent.timestamp" in html
    assert "a.actor_id" in html and "a.event_type" in html and "a.linked_source_ids" in html
    assert 'data_scope:["VERIFIED_REVENUE","CHANNEL_DIAGNOSTICS"]' in html


def test_live_fallback_is_identified_as_backend_deterministic_not_model_output():
    html=(ROOT/"frontend"/"index.html").read_text(encoding="utf-8")
    assert "validation_status === \"FALLBACK\" && payload.investigation.model_version === \"NONE\"" in html
    assert "Backend deterministic explanation" in html
    assert "không phải kết quả từ mô hình AI" in html


def test_expired_granted_consent_is_not_rendered_as_effective_access():
    html=(ROOT/"frontend"/"index.html").read_text(encoding="utf-8")
    assert "m.consent.status === 'GRANTED' && Number.isFinite(consentExpiryMs) && consentExpiryMs > Date.now()" in html
    assert 'consentExpired?"EXPIRED"' in html
    assert 'x.status==="GRANTED" && Number.isFinite(Date.parse(x.expiry || "")) && Date.parse(x.expiry)>now' in html


def test_live_context_reset_clears_tenant_and_draft_state_fail_closed():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "function clearTenantContext(message)" in html
    assert "state.merchants = {};" in html
    assert "state.selectedOrderId = null;" in html
    assert "state.hasUnsavedDraft = false;" in html
    assert "closeModal();" in html
    assert "Live API snapshot is missing or invalid." in html


def test_live_snapshot_requires_matching_bridge_merchant_even_without_context_change():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "config.ui_payload.merchant_id !== config.merchant_id" in html
    assert "payload.mode !== \"api\"" in html
    assert "payload.dashboard.summary" in html


def test_live_order_evidence_and_verified_panel_reject_explicit_cross_tenant_rows():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "o.merchant_id===mid" in html
    assert "e.merchant_id===mid" in html
    assert "e.order_id===selected.order_id" in html
    assert "e.merchant_id===payload.merchant_id" in html


def test_browser_e2e_uses_exact_token_label_and_context_recovery_scenarios():
    script = (ROOT / "scripts" / "browser_e2e.py").read_text(encoding="utf-8")
    assert "get_by_label('Backend Bearer token', exact=True)" in script
    assert "context reset + tenant isolation" in script
    assert "missing/null snapshot at unchanged context version" in script
    assert "mismatched merchant snapshot rejected" in script
    assert "valid snapshot recovery" in script
