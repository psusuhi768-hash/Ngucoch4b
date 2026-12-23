
"""
Minimal LLM connectivity experiment for Hack4Biz Dev2.

OpenAI-compatible TokenHarbor Chat Completions.
Synthetic data only. No API key is hard-coded.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler


ENDPOINT = "https://tokenharbor.ai/v1/chat/completions"
APPROVED_MODEL = "claude-fable-5.2"


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str
    model: str
    timeout_seconds: int = 30
    temperature: float = 0.2
    max_tokens: int = 2000

    @classmethod
    def from_env(cls) -> "LLMConfig":
        api_key = os.getenv("LLM_API_KEY", "").strip()

        if not api_key:
            raise ValueError(
                "Missing LLM_API_KEY. Set it locally; never commit it."
            )

        return cls(
            api_key=api_key,
            base_url=os.getenv("LLM_BASE_URL", ENDPOINT).strip(),
            model=os.getenv("LLM_MODEL", APPROVED_MODEL).strip(),
            timeout_seconds=int(os.getenv("LLM_TIMEOUT_SECONDS", "30")),
        )


class LLMError(RuntimeError):
    """Raised when the provider request or response is invalid."""


def extract_content(result: dict[str, Any]) -> str:
    """Extract assistant text from an OpenAI-compatible response."""

    choices = result.get("choices")

    if not isinstance(choices, list) or not choices:
        raise LLMError(
            "Response has no choices. "
            f"Top-level keys: {list(result.keys())}"
        )

    choice = choices[0]

    if not isinstance(choice, dict):
        raise LLMError("Invalid choice object.")

    message = choice.get("message")

    if not isinstance(message, dict):
        raise LLMError(
            "Response has no valid message object. "
            f"Choice keys: {list(choice.keys())}"
        )

    content = message.get("content")
    finish_reason = choice.get("finish_reason")

    if isinstance(content, str):
        text = content.strip()

    elif isinstance(content, list):
        parts = []

        for block in content:
            if not isinstance(block, dict):
                continue

            if block.get("type") in {"text", "output_text"}:
                value = block.get("text")

                if isinstance(value, str) and value.strip():
                    parts.append(value.strip())

        text = "\n".join(parts)

    else:
        text = ""

    if not text:
        raise LLMError(
            "Provider returned empty assistant content. "
            f"finish_reason={finish_reason!r}; "
            f"message_keys={list(message.keys())}; "
            f"choice_keys={list(choice.keys())}; "
            f"content_type={type(content).__name__}"
        )

    return text


def call_llm(
    prompt: str,
    *,
    config: LLMConfig | None = None,
    _authorization: object | None = None,
    _synthetic_smoke: bool = False,
) -> str:

    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must not be empty")

    if _synthetic_smoke and prompt.strip() != build_demo_prompt():
        raise LLMError(
            "Synthetic smoke accepts only the built-in synthetic prompt."
        )

    if not _synthetic_smoke:
        from agent.provider_boundary import (
            is_valid_provider_authorization,
        )

        if not is_valid_provider_authorization(_authorization):
            raise LLMError(
                "Provider call blocked: fresh Backend authorization required."
            )

    if os.getenv("ENABLE_LIVE_LLM", "false").strip().lower() not in {
        "1", "true", "yes"
    }:
        raise LLMError("Live LLM invocation is disabled.")

    cfg = config or LLMConfig.from_env()

    if cfg.base_url.rstrip("/") != ENDPOINT:
        raise LLMError("Unauthorized TokenHarbor endpoint.")

    if cfg.model != APPROVED_MODEL:
        raise LLMError("Model does not match approved policy.")

    if not isinstance(cfg.timeout_seconds, int) or not (
        1 <= cfg.timeout_seconds <= 120
    ):
        raise LLMError("LLM timeout is outside approved policy.")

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
    """Synthetic prompt only. Contains no real merchant data."""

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
