"""Provider-independent LLM interface.

Providers:
  * ReplayProvider        - returns recorded responses by role (offline, free, deterministic).
                            Responses are labeled `replayed=True` everywhere; no tokens are reported.
  * OpenAICompatProvider  - any OpenAI-style /chat/completions endpoint (OpenAI, Ollama, vLLM, ...).
  * AnthropicProvider     - Anthropic Messages API.
Configuration is via environment variables (see .env.example). LLM output is untrusted text.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Protocol

import httpx


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: float
    replayed: bool = False

    def cost_usd(self) -> float | None:
        pin, pout = os.environ.get("NECRO_PRICE_IN_PER_MTOK"), os.environ.get("NECRO_PRICE_OUT_PER_MTOK")
        if self.input_tokens is None or self.output_tokens is None or not pin or not pout:
            return None
        return self.input_tokens / 1e6 * float(pin) + self.output_tokens / 1e6 * float(pout)


class LLMProvider(Protocol):
    name: str

    def complete(self, role: str, system: str, prompt: str, max_tokens: int = 4096) -> LLMResponse: ...


class ReplayProvider:
    name = "replay"

    def __init__(self, responses: dict[str, list[str]], label: str = "recorded") -> None:
        self.responses = {k: list(v) for k, v in responses.items()}
        self.cursor: dict[str, int] = {}
        self.label = label

    def complete(self, role: str, system: str, prompt: str, max_tokens: int = 4096) -> LLMResponse:
        i = self.cursor.get(role, 0)
        queue = self.responses.get(role, [])
        if i >= len(queue):
            raise LLMError(f"replay exhausted for role '{role}' after {i} responses")
        self.cursor[role] = i + 1
        return LLMResponse(queue[i], "replay", self.label, None, None, 0.0, replayed=True)


class OpenAICompatProvider:
    name = "openai-compatible"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 120) -> None:
        self.base_url, self.api_key, self.model, self.timeout = base_url.rstrip("/"), api_key, model, timeout

    def complete(self, role: str, system: str, prompt: str, max_tokens: int = 4096) -> LLMResponse:
        t0 = time.perf_counter()
        r = httpx.post(f"{self.base_url}/chat/completions", timeout=self.timeout,
                       headers={"Authorization": f"Bearer {self.api_key}"},
                       json={"model": self.model, "max_tokens": max_tokens, "temperature": 0,
                             "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
        if r.status_code != 200:
            raise LLMError(f"LLM HTTP {r.status_code}: {r.text[:300]}")
        j = r.json()
        u = j.get("usage") or {}
        return LLMResponse(j["choices"][0]["message"]["content"], self.name, self.model,
                           u.get("prompt_tokens"), u.get("completion_tokens"), (time.perf_counter() - t0) * 1000)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model: str, timeout: float = 120) -> None:
        self.api_key, self.model, self.timeout = api_key, model, timeout

    def complete(self, role: str, system: str, prompt: str, max_tokens: int = 4096) -> LLMResponse:
        t0 = time.perf_counter()
        r = httpx.post("https://api.anthropic.com/v1/messages", timeout=self.timeout,
                       headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                       json={"model": self.model, "max_tokens": max_tokens, "temperature": 0, "system": system,
                             "messages": [{"role": "user", "content": prompt}]})
        if r.status_code != 200:
            raise LLMError(f"LLM HTTP {r.status_code}: {r.text[:300]}")
        j = r.json()
        u = j.get("usage") or {}
        return LLMResponse("".join(b.get("text", "") for b in j["content"]), self.name, self.model,
                           u.get("input_tokens"), u.get("output_tokens"), (time.perf_counter() - t0) * 1000)


def provider_from_env() -> LLMProvider:
    """NECRO_LLM_PROVIDER=openai|anthropic. Keys are read from the environment only."""
    kind = os.environ.get("NECRO_LLM_PROVIDER", "").lower()
    model = os.environ.get("NECRO_LLM_MODEL", "")
    if kind == "anthropic" and os.environ.get("ANTHROPIC_API_KEY"):
        return AnthropicProvider(os.environ["ANTHROPIC_API_KEY"], model or "claude-sonnet-4-5")
    if kind == "openai" and os.environ.get("NECRO_LLM_API_KEY"):
        return OpenAICompatProvider(os.environ.get("NECRO_LLM_BASE_URL", "https://api.openai.com/v1"),
                                    os.environ["NECRO_LLM_API_KEY"], model or "gpt-4o")
    raise LLMError("no live LLM configured: set NECRO_LLM_PROVIDER (openai|anthropic) and the matching API key, "
                   "or run the seeded replay scenario")
