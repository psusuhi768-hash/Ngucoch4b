"""
Minimal LLM connectivity experiment for Hack4Biz Dev2.

Uses an OpenAI-compatible Chat Completions endpoint configured through environment
variables. No API key is hard-coded and no merchant/customer PII should be sent.
This is an experiment only: it does not calculate financial values or execute actions.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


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
            raise ValueError(
                "Missing LLM_API_KEY. Set it in your local environment; "
                "never commit the key to GitHub."
            )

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
    """Raised when the LLM request fails or returns an unexpected response."""


def call_llm(
    prompt: str,
    *,
    config: LLMConfig | None = None,
    _authorization: object | None = None,
    _synthetic_smoke: bool = False,
) -> str:
    """
    Send one prompt to an OpenAI-compatible Chat Completions API.

    The caller is responsible for masking PII before calling this function.
    The model is asked to explain only supplied facts; authoritative calculations
    must come from the deterministic backend/rule engine.
    """
    if not prompt or not prompt.strip():
        raise ValueError("prompt must not be empty")
    if _synthetic_smoke and prompt.strip() != build_demo_prompt():
        raise LLMError("Synthetic smoke accepts only the built-in synthetic prompt.")
    if not _synthetic_smoke:
        from agent.provider_boundary import is_valid_provider_authorization
        if not is_valid_provider_authorization(_authorization):
            raise LLMError("Provider call blocked: fresh Backend authorization is required.")
    # Live model invocation remains opt-in and disabled by default until the
    # typed reasoning-key contract and Alpha security gates are approved.
    if os.getenv("ENABLE_LIVE_LLM", "false").strip().lower() not in {"1", "true", "yes"}:
        raise LLMError("Live LLM invocation is disabled by default pending security approval.")

    cfg = config or LLMConfig.from_env()
    if not cfg.base_url:
        raise ValueError("LLM_BASE_URL must not be empty")
    # Pin policy for every caller, including explicit LLMConfig injection.
    if cfg.base_url.rstrip("/") != "https://tokenharbor.ai/v1/chat/completions":
        raise LLMError("LLM endpoint does not match the authorized TokenHarbor recipient.")
    if cfg.model != "claude-fable-5.2":
        raise LLMError("LLM model does not match the authorized External AI policy.")
    if not isinstance(cfg.timeout_seconds,int) or cfg.timeout_seconds < 1 or cfg.timeout_seconds > 120:
        raise LLMError("LLM timeout is outside the approved policy.")

    # Keep the documented prompt and the actual system-role message identical.
    from agent.prompts import SYSTEM_PROMPT
    payload: dict[str, Any] = {
        "model": cfg.model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt.strip()},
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
        },
        method="POST",
    )

    # Do not follow redirects: a 3xx must fail rather than forward Authorization
    # or prompt data to a recipient outside the pinned policy.
    from urllib.request import HTTPRedirectHandler, build_opener
    class _NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    try:
        with build_opener(_NoRedirect).open(request, timeout=cfg.timeout_seconds) as response:
            raw_body = response.read().decode("utf-8")
    except HTTPError as exc:
        if 300 <= exc.code < 400:
            raise LLMError("Provider redirect blocked by recipient policy.") from exc
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise LLMError(f"LLM API returned HTTP {exc.code}: {detail}") from exc
    except (URLError, TimeoutError) as exc:
        raise LLMError(f"Could not reach LLM API: {exc}") from exc

    try:
        result = json.loads(raw_body)
        content = result["choices"][0]["message"]["content"]
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("LLM API response did not contain choices[0].message.content") from exc

    if not isinstance(content, str) or not content.strip():
        raise LLMError("LLM API returned an empty message")

    return content.strip()


def build_demo_prompt() -> str:
    """Safe, synthetic prompt for checking connectivity; contains no personal data."""
    return (
        "Explain this synthetic order finding in 3-5 concise sentences. "
        "Order ID: ORD-00047. Merchant ID: MCH-018. "
        "Payment method: COD. Status: OVERDUE. Priority: HIGH. "
        "Expected net amount: 418460 VND. Actual received: 0 VND. "
        "Difference: 418460 VND. Expected payout date: 2026-09-14. "
        "As-of date: 2026-12-02. Evidence list: empty. "
        "Clearly state that evidence is currently unavailable and that a human "
        "should verify source records before proposing a claim. Do not invent evidence."
    )


def main() -> int:
    try:
        answer = call_llm(build_demo_prompt(), _synthetic_smoke=True)
    except (ValueError, LLMError) as exc:
        print(f"LLM experiment failed: {exc}", file=sys.stderr)
        return 1

    print("LLM connectivity: SUCCESS")
    print("\nModel response:\n")
    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

