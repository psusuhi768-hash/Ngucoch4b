"""Behavioral fail-closed checks for the External AI provider boundary."""
from unittest.mock import Mock
import pytest
from agent.provider_boundary import invoke_authorized_provider

def test_invalid_authorization_means_zero_provider_calls():
    authorize=Mock(side_effect=PermissionError("denied"))
    provider=Mock(return_value="should-not-run")
    with pytest.raises(PermissionError):
        invoke_authorized_provider(merchant_id="MCH-018",order_id="ORD-00047",
            current_merchant="MCH-018",local_gate=True,authorize=authorize,
            provider=provider,prompt="synthetic prompt")
    assert authorize.call_count == 1
    assert provider.call_count == 0

def test_stale_merchant_context_means_zero_provider_calls():
    authorize=Mock()
    provider=Mock()
    with pytest.raises(PermissionError):
        invoke_authorized_provider(merchant_id="MCH-018",order_id="ORD-00047",
            current_merchant="MCH-011",local_gate=True,authorize=authorize,
            provider=provider,prompt="synthetic prompt")
    authorize.assert_not_called()
    provider.assert_not_called()

def test_closed_local_gate_means_zero_provider_calls():
    authorize=Mock()
    provider=Mock()
    with pytest.raises(PermissionError):
        invoke_authorized_provider(merchant_id="MCH-018",order_id="ORD-00047",
            current_merchant="MCH-018",local_gate=False,authorize=authorize,
            provider=provider,prompt="synthetic prompt")
    authorize.assert_not_called()
    provider.assert_not_called()

def test_authorize_false_means_zero_provider_calls():
    authorize=Mock(return_value=False); provider=Mock()
    with pytest.raises(PermissionError, match="not granted"):
        invoke_authorized_provider(merchant_id="MCH-018",order_id="ORD-00047",
            current_merchant="MCH-018",local_gate=True,authorize=authorize,
            provider=provider,prompt="merchant prompt")
    authorize.assert_called_once_with("MCH-018","ORD-00047")
    provider.assert_not_called()

def test_refresh_timeout_invalidates_all_derived_artifacts():
    from agent.artifact_lifecycle import invalidate_ai_artifacts
    state={"niche_ai_result":{"summary":"stale"},"niche_evidence":[{"id":"stale"}],
           "niche_order_data":{"order_id":"ORD-00047"},
           "niche_selected_order":{"order_id":"ORD-00047"},
           "niche_export_artifact":{"content":b"old"},
           "niche_action_draft_1":{"draft_status":"EDITED"},
           "niche_show_draft_preview":True,"niche_has_unsaved_draft":True}
    invalidate_ai_artifacts(state)
    assert state["niche_ai_result"] is None
    assert state["niche_evidence"] is None
    assert state["niche_order_data"] is None
    assert state["niche_selected_order"] is None
    assert state["niche_export_artifact"] is None
    assert not any(k.startswith("niche_action_draft_") for k in state)
    assert "niche_show_draft_preview" not in state
    assert state["niche_has_unsaved_draft"] is False

def test_blocked_save_invalidates_old_export_and_draft():
    from agent.artifact_lifecycle import invalidate_ai_artifacts
    state={"niche_ai_result":{"summary":"x"},"niche_evidence":[],
           "niche_order_data":{"order_id":"ORD-00047"},"niche_export_artifact":{"content":b"old"},
           "niche_action_draft_2":{"draft_status":"EDITED"},"niche_show_draft_preview":True,
           "niche_has_unsaved_draft":True}
    invalidate_ai_artifacts(state, keep_order=True)
    assert state["niche_export_artifact"] is None
    assert not any(k.startswith("niche_action_draft_") for k in state)
    assert state["niche_order_data"] == {"order_id":"ORD-00047"}

from datetime import datetime, timedelta, timezone


def _valid_backend_authorization():
    return {
        "authorized": True,
        "merchant_id": "MCH-018",
        "order_id": "ORD-00047",
        "consent_purpose": "AI_ASSISTED_INVESTIGATION",
        "consent_text_version": "external-ai-v1-2026-12-20",
        "provider": "TokenHarbor",
        "model": "claude-fable-5.2",
        "base_url": "https://tokenharbor.ai/v1/chat/completions",
        "data_scope": ["EXTERNAL_AI_PROCESSING"],
        "consent_id": "CONSENT-001",
        "authorization_id": "AUTH-001",
        "expiry": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
    }


@pytest.mark.parametrize("decision", [
    True,
    {"authorized": True},
    {**_valid_backend_authorization(), "order_id": "ORD-OTHER"},
    {**_valid_backend_authorization(), "provider": "OtherProvider"},
    {k: v for k, v in _valid_backend_authorization().items() if k != "authorization_id"},
])
def test_incomplete_or_mismatched_backend_authorization_blocks_provider(decision):
    authorize = Mock(return_value=decision)
    provider = Mock()
    with pytest.raises(PermissionError):
        invoke_authorized_provider(
            merchant_id="MCH-018", order_id="ORD-00047",
            current_merchant="MCH-018", local_gate=True,
            authorize=authorize, provider=provider, prompt="synthetic prompt",
        )
    authorize.assert_called_once_with("MCH-018", "ORD-00047")
    provider.assert_not_called()


def test_complete_backend_authorization_allows_single_provider_call():
    authorize = Mock(return_value=_valid_backend_authorization())
    provider = Mock(return_value="ok")
    result = invoke_authorized_provider(
        merchant_id="MCH-018", order_id="ORD-00047",
        current_merchant="MCH-018", local_gate=True,
        authorize=authorize, provider=provider, prompt="synthetic prompt",
    )
    assert result == "ok"
    provider.assert_called_once()
    permit = provider.call_args.kwargs["_authorization"]
    from agent.provider_boundary import is_valid_provider_authorization
    assert is_valid_provider_authorization(permit)
