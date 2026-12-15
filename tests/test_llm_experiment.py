import json
from io import BytesIO

import pytest

from agent.llm_experiment import LLMConfig, LLMError, call_llm


class FakeResponse:
    def __init__(self, body: dict):
        self.body = json.dumps(body).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body


def test_call_llm_returns_assistant_text(monkeypatch):
    monkeypatch.setenv("ENABLE_LIVE_LLM","true")
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["authorization"] = request.get_header("Authorization")
        return FakeResponse({
            "choices": [{"message": {"content": "Human review is recommended."}}]
        })

    monkeypatch.setattr("agent.llm_experiment.urlopen", fake_urlopen)
    cfg = LLMConfig(
        api_key="test-key",
        base_url="https://example.test/v1/chat/completions",
        model="test-model",
    )

    result = call_llm("Explain this synthetic finding.", config=cfg)

    assert result == "Human review is recommended."
    assert captured["url"] == cfg.base_url
    assert captured["authorization"] == "Bearer test-key"
    assert captured["payload"]["model"] == "test-model"


def test_call_llm_rejects_empty_prompt():
    cfg = LLMConfig("test-key", "https://example.test", "test-model")
    with pytest.raises(ValueError, match="prompt must not be empty"):
        call_llm("  ", config=cfg)


def test_call_llm_rejects_unexpected_response(monkeypatch):
    monkeypatch.setenv("ENABLE_LIVE_LLM","true")
    monkeypatch.setattr(
        "agent.llm_experiment.urlopen",
        lambda request, timeout: FakeResponse({"unexpected": []}),
    )
    cfg = LLMConfig("test-key", "https://example.test", "test-model")

    with pytest.raises(LLMError, match="did not contain"):
        call_llm("Test prompt", config=cfg)


def test_call_llm_uses_documented_system_prompt(monkeypatch):
    monkeypatch.setenv("ENABLE_LIVE_LLM","true")
    from agent.prompts import SYSTEM_PROMPT
    captured = {}
    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse({"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr("agent.llm_experiment.urlopen", fake_urlopen)
    cfg = LLMConfig("test-key", "https://example.test/v1/chat/completions", "test-model")
    call_llm("safe prompt", config=cfg)
    assert captured["payload"]["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}


def test_live_llm_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_LIVE_LLM",raising=False)
    cfg=LLMConfig("test-key","https://example.test","test-model")
    with pytest.raises(LLMError,match="disabled by default"):
        call_llm("safe synthetic prompt",config=cfg)
