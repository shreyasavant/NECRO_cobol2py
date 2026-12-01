"""LLM interface. Kiro CLI is the only live provider; there is no OpenAI/Anthropic dependency.

Providers:
  * ReplayProvider - returns bundled responses by role (offline, free, deterministic). Every response is
                     labeled `replayed=True` with a provenance label; nothing pretends to be live AI.
  * KiroProvider   - runs `kiro-cli chat --v3 --no-interactive --output-format stream-json` (Kiro CLI headless).
                     Authentication: an existing `kiro-cli login`, or KIRO_API_KEY in the worker environment.

Isolation of the Kiro call (KiroProvider):
  * zero tools trusted (`--trust-tools=`): the model cannot read files, run commands or call MCP servers;
    it only sees the evidence NECRO puts in the prompt and returns text.
  * runs in a fresh empty temporary directory, so no workspace .kiro hooks, agents or MCP servers load.
  * minimal environment: PATH, HOME (needed for the stored login), KIRO_API_KEY if set. No NECRO secrets.
  * argv list (no shell), prompt on stdin, wall-clock timeout, process-group kill, output cap.
LLM output is untrusted text; callers screen any code before it is executed in the sandbox.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from typing import Protocol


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
    credits: float | None = None
    session_id: str | None = None

    def cost_usd(self) -> float | None:
        """Kiro bills in credits, not USD; no dollar figure is invented."""
        return None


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


MAX_KIRO_OUTPUT = 4 * 1024 * 1024


class KiroProvider:
    name = "kiro-cli"

    def __init__(self, binary: str, model: str | None = None, timeout_s: float = 300) -> None:
        self.binary, self.model, self.timeout_s = binary, model, timeout_s

    def argv(self) -> list[str]:
        a = [self.binary, "chat", "--v3", "--no-interactive", "--output-format", "stream-json", "--trust-tools="]
        if self.model:
            a += ["--model", self.model]
        return a

    @staticmethod
    def env() -> dict[str, str]:
        e = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"),
             "LANG": "C.UTF-8", "NO_COLOR": "1"}
        if os.environ.get("KIRO_API_KEY"):
            e["KIRO_API_KEY"] = os.environ["KIRO_API_KEY"]
        return e

    @staticmethod
    def parse(stream: str) -> tuple[str, float | None, str | None]:
        """Return (final_text, credits, session_id) from Kiro stream-json, or raise LLMError."""
        final, credits, sid = None, None, None
        for line in stream.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            t, d = ev.get("type"), ev.get("data") or {}
            if t == "runError":
                raise LLMError(f"kiro-cli runError at {d.get('stage')}: {d.get('message')} "
                               f"({d.get('errorType') or 'unclassified'})")
            if t == "runFinished":
                sid = d.get("sessionId")
                if d.get("status") != "success":
                    raise LLMError(f"kiro-cli run finished with status {d.get('status')!r}")
                if d.get("finalTextTruncated"):
                    raise LLMError("kiro-cli final text was truncated")
                final = d.get("finalText") or ""
            if t == "sessionUpdate":
                meta = (((d.get("update") or {}).get("_meta") or {}).get("kiro") or {})
                if meta.get("kind") == "session_usage":
                    try:
                        credits = sum(float(c["usage"]) for c in meta.get("credits", []))
                    except (KeyError, TypeError, ValueError):
                        pass
        if final is None:
            raise LLMError("kiro-cli produced no runFinished event")
        return final, credits, sid

    def complete(self, role: str, system: str, prompt: str, max_tokens: int = 4096) -> LLMResponse:
        text = f"{system}\n\n{prompt}\n"
        t0 = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="necro-kiro-") as cwd:
            try:
                p = subprocess.Popen(self.argv(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     cwd=cwd, env=self.env(), start_new_session=True)
            except OSError as e:
                raise LLMError(f"cannot start kiro-cli: {e}") from e
            try:
                out, err = p.communicate(text.encode(), timeout=self.timeout_s)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    p.kill()
                p.communicate()
                raise LLMError(f"kiro-cli timed out after {self.timeout_s:.0f} s")
        if len(out) > MAX_KIRO_OUTPUT:
            raise LLMError("kiro-cli output exceeded the size cap")
        if p.returncode != 0 and b"runError" not in out:
            raise LLMError(f"kiro-cli exited {p.returncode}: {err.decode('utf-8', 'replace')[-300:]}")
        final, credits, sid = self.parse(out.decode("utf-8", "replace"))
        return LLMResponse(final, self.name, self.model or "kiro-default", None, None,
                           (time.perf_counter() - t0) * 1000, replayed=False, credits=credits, session_id=sid)


def live_kiro_enabled() -> bool:
    return os.environ.get("LIVE_KIRO_ENABLED", "false").strip().lower() in ("1", "true", "yes")


def provider_from_env() -> LLMProvider:
    """Live AI is Kiro CLI only, and only when LIVE_KIRO_ENABLED=true (emergency switch: set it to false)."""
    if not live_kiro_enabled():
        raise LLMError("live Kiro mode is disabled (LIVE_KIRO_ENABLED is not true); use the seeded scenario")
    binary = os.environ.get("NECRO_KIRO_BIN") or shutil.which("kiro-cli")
    if not binary:
        raise LLMError("kiro-cli not found on PATH; install Kiro CLI or use the seeded scenario")
    return KiroProvider(binary, os.environ.get("NECRO_KIRO_MODEL") or None,
                        float(os.environ.get("NECRO_KIRO_TIMEOUT_S", "300")))
