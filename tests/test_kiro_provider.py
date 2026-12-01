"""Kiro CLI provider: the only live AI path. Uses a fake kiro-cli binary; no network or credits."""
import os
import stat
import textwrap

import pytest

from necro.agents import llm
from necro.agents.llm import KiroProvider, LLMError, provider_from_env


def fake_cli(tmp_path, body: str):
    f = tmp_path / "kiro-cli"
    f.write_text("#!/bin/sh\n" + textwrap.dedent(body))
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return str(f)


OK = r'''
cat > /dev/null
pwd > "$OUT_DIR/cwd"; env > "$OUT_DIR/env"; echo "$@" > "$OUT_DIR/argv"
echo '{"type":"runStarted","data":{}}'
echo '{"type":"sessionUpdate","data":{"update":{"_meta":{"kiro":{"kind":"session_usage","credits":[{"usage":0.5}]}}}}}'
echo '{"type":"runFinished","data":{"sessionId":"s-1","status":"success","finalText":"ROOT_CAUSE: x","finalTextTruncated":false}}'
'''


def test_complete_parses_stream_and_isolates(tmp_path, monkeypatch):
    monkeypatch.setenv("NECRO_SECRET_SHOULD_NOT_LEAK", "leak")
    monkeypatch.setenv("KIRO_API_KEY", "ksk-test")
    out = tmp_path / "out"
    out.mkdir()
    binary = fake_cli(tmp_path, OK.replace("$OUT_DIR", str(out)))
    r = KiroProvider(binary, timeout_s=20).complete("repair", "sys", "prompt")
    assert r.text == "ROOT_CAUSE: x" and r.credits == 0.5 and r.session_id == "s-1" and not r.replayed
    argv = (out / "argv").read_text()
    assert "--trust-tools=" in argv and "--trust-all-tools" not in argv and "--v3" in argv and "stream-json" in argv
    env = (out / "env").read_text()
    assert "NECRO_SECRET_SHOULD_NOT_LEAK" not in env and "KIRO_API_KEY=ksk-test" in env
    cwd = (out / "cwd").read_text().strip()
    assert "necro-kiro-" in cwd and not os.path.exists(cwd)  # fresh empty workspace, removed afterwards


def test_run_error_and_bad_exit_raise(tmp_path):
    err = fake_cli(tmp_path, """cat >/dev/null; echo '{"type":"runError","data":{"stage":"prompt","message":"quota","errorType":"ThrottlingException"}}'; exit 1\n""")
    with pytest.raises(LLMError, match="ThrottlingException"):
        KiroProvider(err, timeout_s=20).complete("repair", "s", "p")
    crash = fake_cli(tmp_path, "cat >/dev/null; echo boom >&2; exit 2\n")
    with pytest.raises(LLMError, match="exited 2"):
        KiroProvider(crash, timeout_s=20).complete("repair", "s", "p")


def test_timeout_kills(tmp_path):
    slow = fake_cli(tmp_path, "cat >/dev/null; sleep 30\n")
    with pytest.raises(LLMError, match="timed out"):
        KiroProvider(slow, timeout_s=1).complete("repair", "s", "p")


def test_disabled_by_default_and_switch(monkeypatch, tmp_path):
    monkeypatch.delenv("LIVE_KIRO_ENABLED", raising=False)
    with pytest.raises(LLMError, match="disabled"):
        provider_from_env()
    monkeypatch.setenv("LIVE_KIRO_ENABLED", "true")
    monkeypatch.setenv("NECRO_KIRO_BIN", fake_cli(tmp_path, OK))
    assert isinstance(provider_from_env(), KiroProvider)
    monkeypatch.setenv("LIVE_KIRO_ENABLED", "false")  # emergency switch
    with pytest.raises(LLMError):
        provider_from_env()


def test_no_other_model_providers():
    src = open(llm.__file__).read().lower()
    assert "openai" not in src.replace("no openai/anthropic dependency", "") and "api.anthropic.com" not in src
