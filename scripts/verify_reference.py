#!/usr/bin/env python3
"""Check legacy/ against legacy/PROTECTED.sha256. `--update` records hashes (deliberate, reviewed act)."""
import hashlib, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "legacy" / "PROTECTED.sha256"
files = sorted(p for p in (ROOT / "legacy").rglob("*") if p.is_file() and p.name != "PROTECTED.sha256" and "__pycache__" not in p.parts)
cur = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
if "--update" in sys.argv:
    MANIFEST.write_text("".join(f"{h}  {n}\n" for n, h in cur.items())); print(f"recorded {len(cur)} files"); sys.exit(0)
rec = dict((l.split("  ", 1)[1], l.split("  ", 1)[0]) for l in MANIFEST.read_text().splitlines() if l)
bad = [n for n in set(rec) | set(cur) if rec.get(n) != cur.get(n)]
if bad:
    print("PROTECTED REFERENCE MODIFIED:", *sorted(bad), sep="\n  "); sys.exit(1)
print(f"legacy reference intact ({len(cur)} files)")
