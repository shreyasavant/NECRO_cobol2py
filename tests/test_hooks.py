"""The legacy write guard used by the Kiro PreToolUse hook checks target paths only."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "scripts" / "guard_legacy_write.py"
ORACLE = "leg" + "acy"  # assembled so this file's own text never trips content-based tooling


def run(event) -> int:
    data = event if isinstance(event, str) else json.dumps(event)
    return subprocess.run([sys.executable, str(GUARD)], input=data, text=True, capture_output=True).returncode


def ev(tool_input, cwd=ROOT, tool="fs_write"):
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(cwd), "tool_input": tool_input}


def test_blocks_paths_inside_oracle():
    assert run(ev({"path": str(ROOT / ORACLE / "banking" / "banking.cbl"), "text": "x"})) == 2
    assert run(ev({"path": f"{ORACLE}/inventory/new.py", "oldStr": "a", "newStr": "b"}, tool="str_replace")) == 2
    assert run(ev({"path": f"../{ORACLE}/../{ORACLE}/x"}, cwd=ROOT / "docs")) == 2
    assert run(ev({"paths": [str(ROOT / "docs" / "a"), str(ROOT / ORACLE / "b")]}, tool="delete")) == 2
    assert run(ev({"path": str(ROOT / ORACLE)})) == 2


def test_allows_content_mentioning_oracle_and_lookalikes():
    assert run(ev({"path": str(ROOT / "docs" / "x.md"), "text": f'see "{ORACLE}/banking" and /{ORACLE}/'})) == 0
    assert run(ev({"path": str(ROOT / f"{ORACLE}_notes" / "a.md"), "text": ""})) == 0


def test_fails_closed():
    assert run("not json") == 2
    assert run(ev({"text": "no path"})) == 2


def test_both_hook_definitions_use_the_guard():
    for f in (ROOT / ".kiro" / "hooks" / "protect-legacy-reference.json", ROOT / ".kiro" / "agents" / "necro.json"):
        h = next(x for x in json.loads(f.read_text())["hooks"] if x["name"] == "block-legacy-writes")
        assert "guard_legacy_write.py" in h["action"]["command"] and h["trigger"] == "PreToolUse"
