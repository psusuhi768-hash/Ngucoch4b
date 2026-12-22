
"""
Minimal LLM connectivity experiment for Hack4Biz Dev2.

Uses an OpenAI-compatible Chat Completions endpoint.
No API key is hard-coded. Synthetic data only.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str
    model: str
    timeout_seconds: int = 30
    temperature: float = 0.2
    max_tokens: int = 500

    @classmethod
    def from_env(cls) -> "LLMConfig":
        api_key = os.getenv("LLM_API_KEY", "").strip()

        if not api_key:
            raise ValueError("Missing LLM_API_KEY.")

        return cls(
            api_key=api_key,
            base_url=os.getenv(
                "LLM_BASE_URL",
                "https://tokenharbor.ai/v1/chat/completions",
            ).strip(),
            model=os.getenv("LLM_MODEL", "").strip() or "claude-fable-5.2",
            timeout_seconds=int(os.getenv("LLM_TIMEOUT_SECONDS", "30")),
        )


class LLMError(RuntimeError):
    """Raised when the LLM request fails."""


def extract_content(result: dict[str, Any]) -> str:
    """Extract assistant text from an OpenAI-compatible response."""

    choices = result.get("choices")

    if not isinstance(choices, list) or not choices:
        raise LLMError(
            "Provider response has no choices. "
            f"Response keys: {list(result.keys())}"
        )

    choice = choices[0]

    if not isinstance(choice, dict):
        raise LLMError("Provider returned an invalid choice object.")

    message = choice.get("message")

    if not isinstance(message, dict):
        raise LLMError(
            "Provider response has no valid message object. "
            f"Choice keys: {list(choice.keys())}"
        )

    content = message.get("content")
    finish_reason = choice.get("finish_reason")

    # Standard OpenAI-compatible string response.
    if isinstance(content, str):
        text = content.strip()

    # Some providers return content as a list of text blocks.
    elif isinstance(content, list):
        text_parts = []

        for block in content:
            if not isinstance(block, dict):
                continue

            if block.get("type") == "text":
                value = block.get("text")

                if isinstance(value, str) and value.strip():
                    text_parts.append(value.strip())

        text = "\n".join(text_parts)

    else:
        text = ""

    if not text:
        raise LLMError(
            "Provider returned an empty assistant message. "
            f"finish_reason={finish_reason!r}; "
            f"message_keys={list(message.keys())}; "
            f"choice_keys={list(choice.keys())}"
        )

    return text


def call_llm(
    prompt: str,
    *,
    config: LLMConfig | None = None,
    _authorization: object | None = None,
    _synthetic_smoke: bool = False,
) -> str:

    if not prompt or not prompt.strip():
        raise ValueError("prompt must not be empty")

    if _synthetic_smoke and prompt.strip() != build_demo_prompt():
        raise LLMError(
            "Synthetic smoke accepts only the built-in synthetic prompt."
        )

    if not _synthetic_smoke:
        from agent.provider_boundary import is_valid_provider_authorization

        if not is_valid_provider_authorization(_authorization):
            raise LLMError(
                "Provider call blocked: fresh Backend authorization is required."
            )

    if os.getenv("ENABLE_LIVE_LLM", "false").strip().lower() not in {
        "1", "true", "yes"
    }:
        raise LLMError("Live LLM invocation is disabled.")

    cfg = config or LLMConfig.from_env()

    if not cfg.base_url:
        raise ValueError("LLM_BASE_URL must not be empty")

    if cfg.base_url.rstrip("/") != (
        "https://tokenharbor.ai/v1/chat/completions"
    ):
        raise LLMError("Unauthorized TokenHarbor endpoint.")

    if cfg.model != "claude-fable-5.2":
        raise LLMError("Model does not match the approved policy.")

    if not 1 <= cfg.timeout_seconds <= 120:
        raise LLMError("LLM timeout is outside the approved policy.")

    from agent.prompts import SYSTEM_PROMPT

    payload: dict[str, Any] = {
        "model": cfg.model,
        "messages": [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": prompt.strip(),
            },
        ],
        "temperature": cfg.temperature,
        "max_tokens": cfg.max_tokens,
    }

    request = Request(
        cfg.base_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {cfg.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(
            self, req, fp, code, msg, headers, newurl
        ):
            return None

    try:
        with build_opener(NoRedirect()).open(
            request,
            timeout=cfg.timeout_seconds,
        ) as response:
            raw_body = response.read().decode("utf-8")

    except HTTPError as exc:
        if 300 <= exc.code < 400:
            raise LLMError(
                "Provider redirect blocked by recipient policy."
            ) from exc

        detail = exc.read().decode(
            "utf-8", errors="replace"
        )[:1000]

        raise LLMError(
            f"LLM API returned HTTP {exc.code}: {detail}"
        ) from exc

    except (URLError, TimeoutError) as exc:
        raise LLMError(
            f"Could not reach LLM API: {exc}"
        ) from exc

    try:
        result = json.loads(raw_body)

    except json.JSONDecodeError as exc:
        raise LLMError(
            "Provider returned invalid JSON."
        ) from exc

    if not isinstance(result, dict):
        raise LLMError("Provider response is not a JSON object.")

    if result.get("error"):
        raise LLMError(
            f"Provider returned an error: {result['error']}"
        )

    return extract_content(result)


def build_demo_prompt() -> str:
    """Synthetic prompt only. No real merchant data."""

    return (
        "Explain this synthetic order finding in 3-5 concise sentences. "
        "Order ID: ORD-00047. Merchant ID: MCH-018. "
        "Payment method: COD. Status: OVERDUE. Priority: HIGH. "
        "Expected net amount: 418460 VND. Actual received: 0 VND. "
        "Difference: 418460 VND. Expected payout date: 2026-09-14. "
        "As-of date: 2026-12-02. Evidence list: empty. "
        "Clearly state that evidence is currently unavailable and that a human "
        "should verify source records before proposing a claim. "
        "Do not invent evidence."
    )


def main() -> int:
    try:
        answer = call_llm(
            build_demo_prompt(),
            _synthetic_smoke=True,
        )

    except (ValueError, LLMError) as exc:
        print(
            f"LLM experiment failed: {exc}",
            file=sys.stderr,
        )
        return 1

    print("LLM connectivity: SUCCESS")
    print("\nModel response:\n")
    print(answer)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
