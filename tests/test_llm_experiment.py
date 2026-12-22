import json
from datetime import datetime, timedelta, timezone

import pytest

from agent.llm_experiment import LLMConfig, LLMError, call_llm


def _valid_permit():
    from agent.provider_boundary import ProviderAuthorization, _ISSUER

    return ProviderAuthorization(
        merchant_id="MCH-018",
        order_id="ORD-00047",
        consent_id="CONSENT-001",
        authorization_id="AUTH-001",
        consent_purpose="AI_ASSISTED_INVESTIGATION",
        consent_text_version="external-ai-v1-2026-12-20",
        provider="TokenHarbor",
        model="claude-fable-5.2",
        base_url="https://tokenharbor.ai/v1/chat/completions",
        data_scope=("EXTERNAL_AI_PROCESSING",),
        expiry=(datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
        _issuer=_ISSUER,
    )


class FakeResponse:
    def __init__(self, body: dict):
        self.body = json.dumps(body).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body


def _install_fake_transport(monkeypatch, handler):
    class FakeOpener:
        def open(self, request, timeout):
            return handler(request, timeout)

    # The production transport imports build_opener lazily from urllib.request.
    monkeypatch.setattr(
        "urllib.request.build_opener",
        lambda *handlers: FakeOpener(),
    )


def test_call_llm_returns_assistant_text(monkeypatch):
    monkeypatch.setenv("ENABLE_LIVE_LLM", "true")
    captured = {}

    def fake_open(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["authorization"] = request.get_header("Authorization")
        return FakeResponse(
            {"choices": [{"message": {"content": "Human review is recommended."}}]}
        )

    _install_fake_transport(monkeypatch, fake_open)
    cfg = LLMConfig(
        api_key="test-key",
        base_url="https://tokenharbor.ai/v1/chat/completions",
        model="claude-fable-5.2",
    )

    result = call_llm(
        "Explain this synthetic finding.",
        config=cfg,
        _authorization=_valid_permit(),
    )

    assert result == "Human review is recommended."
    assert captured["url"] == cfg.base_url
    assert captured["authorization"] == "Bearer test-key"
    assert captured["payload"]["model"] == "claude-fable-5.2"


def test_call_llm_rejects_empty_prompt():
    cfg = LLMConfig(
        "test-key",
        "https://tokenharbor.ai/v1/chat/completions",
        "claude-fable-5.2",
    )
    with pytest.raises(ValueError, match="prompt must not be empty"):
        call_llm("  ", config=cfg)


def test_call_llm_rejects_unexpected_response(monkeypatch):
    monkeypatch.setenv("ENABLE_LIVE_LLM", "true")
    _install_fake_transport(
        monkeypatch,
        lambda request, timeout: FakeResponse({"unexpected": []}),
    )
    cfg = LLMConfig(
        "test-key",
        "https://tokenharbor.ai/v1/chat/completions",
        "claude-fable-5.2",
    )

    with pytest.raises(LLMError, match="Response has no choices"):
        call_llm("Test prompt", config=cfg, _authorization=_valid_permit())


def test_call_llm_uses_documented_system_prompt(monkeypatch):
    monkeypatch.setenv("ENABLE_LIVE_LLM", "true")
    from agent.prompts import SYSTEM_PROMPT

    captured = {}

    def fake_open(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse({"choices": [{"message": {"content": "ok"}}]})

    _install_fake_transport(monkeypatch, fake_open)
    cfg = LLMConfig(
        "test-key",
        "https://tokenharbor.ai/v1/chat/completions",
        "claude-fable-5.2",
    )
    call_llm("safe prompt", config=cfg, _authorization=_valid_permit())
    assert captured["payload"]["messages"][0] == {
        "role": "system",
        "content": SYSTEM_PROMPT,
    }


def test_live_llm_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_LIVE_LLM", raising=False)
    cfg = LLMConfig("test-key", "https://example.test", "claude-fable-5.2")
    with pytest.raises(LLMError, match="invocation is disabled"):
        call_llm("safe synthetic prompt", config=cfg, _authorization=_valid_permit())


def test_explicit_config_cannot_bypass_recipient_or_model_policy(monkeypatch):
    monkeypatch.setenv("ENABLE_LIVE_LLM", "true")
    config = LLMConfig(
        api_key="test",
        base_url="https://attacker.invalid/v1/chat/completions",
        model="claude-fable-5.2",
    )
    with pytest.raises(LLMError, match="endpoint"):
        call_llm("synthetic only", config=config, _authorization=_valid_permit())

    config = LLMConfig(
        api_key="test",
        base_url="https://tokenharbor.ai/v1/chat/completions",
        model="other-model",
    )
    with pytest.raises(LLMError, match="approved policy"):
        call_llm("synthetic only", config=config, _authorization=_valid_permit())


def test_direct_call_llm_without_authorization_never_reaches_network(monkeypatch):
    monkeypatch.setenv("ENABLE_LIVE_LLM", "true")
    calls = []

    def forbidden_transport(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("Network transport must not be created.")

    monkeypatch.setattr("urllib.request.build_opener", forbidden_transport)
    cfg = LLMConfig(
        "test-key",
        "https://tokenharbor.ai/v1/chat/completions",
        "claude-fable-5.2",
    )
    with pytest.raises(LLMError, match="fresh Backend authorization"):
        call_llm("merchant data", config=cfg)
    assert calls == []


def test_synthetic_smoke_rejects_arbitrary_prompt(monkeypatch):
    monkeypatch.setenv("ENABLE_LIVE_LLM", "true")
    cfg = LLMConfig(
        "test-key",
        "https://tokenharbor.ai/v1/chat/completions",
        "claude-fable-5.2",
    )
    with pytest.raises(LLMError, match="built-in synthetic prompt"):
        call_llm("merchant PII", config=cfg, _synthetic_smoke=True)
