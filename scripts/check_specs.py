#!/usr/bin/env python3
"""Spec consistency: each spec has requirements/design/tasks; design property tests named in `tests/` exist."""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
errs = []
for d in sorted((ROOT / ".kiro" / "specs").iterdir()):
    if not d.is_dir(): continue
    for f in ("requirements.md", "design.md", "tasks.md"):
        if not (d / f).exists(): errs.append(f"{d.name}: missing {f}")
    dm = d / "design.md"
    if dm.exists():
        for mod in set(re.findall(r"tests/(test_\w+\.py)", dm.read_text())):
            if not (ROOT / "tests" / mod).exists(): errs.append(f"{d.name}: design references missing tests/{mod}")
print("\n".join(errs) or "specs consistent"); sys.exit(1 if errs else 0)
