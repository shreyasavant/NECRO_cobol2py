#!/usr/bin/env python3
"""PreToolUse guard: block write tools whose TARGET PATH is inside the protected COBOL oracle directory.

Reads the Kiro hook event (JSON on stdin: tool_name, tool_input, cwd). Only path-like arguments are checked,
so writing a document that merely mentions the directory is allowed. Exit 2 blocks the tool call.
Fails closed: an unparsable event, or a write call with no recognisable path argument, is blocked.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTECTED = (ROOT / "legacy").resolve()
PATH_KEYS = {"path", "paths", "file_path", "filepath", "file", "files", "target", "target_file",
             "destination", "dest", "new_path", "old_path", "source_path", "directory", "dir"}


def block(msg: str) -> None:
    print(f"BLOCKED: {msg}", file=sys.stderr)
    sys.exit(2)


def candidates(obj, key=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from candidates(v, k.lower())
    elif isinstance(obj, list):
        for v in obj:
            yield from candidates(v, key)
    elif isinstance(obj, str) and (key in PATH_KEYS or key.endswith(("_path", "_paths", "_file"))):
        yield obj


def protected(p: str, cwd: Path) -> bool:
    try:
        q = Path(os.path.expanduser(p))
        q = (q if q.is_absolute() else cwd / q).resolve()
    except (OSError, RuntimeError, ValueError):
        return True  # unresolvable path: fail closed
    return q == PROTECTED or PROTECTED in q.parents


def main() -> None:
    try:
        ev = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        block("could not parse the hook event; refusing the write to keep the COBOL oracle safe.")
    cwd = Path(ev.get("cwd") or ROOT)
    paths = list(candidates(ev.get("tool_input") or {}))
    if not paths:
        block(f"write tool '{ev.get('tool_name')}' has no recognisable path argument; refusing to be safe.")
    hits = [p for p in paths if protected(p, cwd)]
    if hits:
        block(f"{', '.join(hits)} is inside the immutable COBOL oracle directory and must not be modified.")


if __name__ == "__main__":
    main()
