"""Apply catalogued defects (source transforms) to a correct modern implementation."""
from __future__ import annotations

from pathlib import Path
from typing import Any


class DefectError(ValueError):
    pass


def apply_defects(source: str, defects: list[dict[str, Any]]) -> str:
    out = source
    for d in defects:
        if out.count(d["find"]) != 1:
            raise DefectError(f"defect {d['id']}: pattern must match exactly once (matched {out.count(d['find'])})")
        out = out.replace(d["find"], d["replace"])
        imp = d.get("extra_import")
        if imp:
            out = out.replace("from decimal import", imp + "\nfrom decimal import", 1)
    return out


def write_variant(correct: Path, defects: list[dict[str, Any]], dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(apply_defects(correct.read_text(), defects))
    return dest
