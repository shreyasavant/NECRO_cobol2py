"""Program registry: bundled legacy programs and user uploads.

Layout:
  legacy/<id>/program.json, <id>.cbl, invariants.py, examples.json   (immutable reference)
  modern/<id>/correct.py, defects.json, seeded.json                  (modern side)
  data/uploads/<id>/<id>.cbl                                         (uploaded, no invariants)
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any

from necro.analysis.cobol import ProgramAnalysis, analyze

ROOT = Path(__file__).resolve().parents[2]
if not (ROOT / "legacy").exists():  # editable install fallback
    ROOT = Path(os.environ.get("NECRO_ROOT", Path.cwd()))
DATA_DIR = Path(os.environ.get("NECRO_DATA_DIR", ROOT / "data"))
LEGACY_DIR = ROOT / "legacy"
MODERN_DIR = ROOT / "modern"
UPLOAD_DIR = DATA_DIR / "uploads"

ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,30}$")


@dataclass
class Program:
    id: str
    title: str
    description: str
    cobol_path: Path
    bundled: bool
    invariants_path: Path | None = None
    examples_path: Path | None = None
    modern_dir: Path | None = None
    _analysis: ProgramAnalysis | None = field(default=None, repr=False)

    @property
    def source(self) -> str:
        return self.cobol_path.read_text()

    @property
    def source_sha256(self) -> str:
        return hashlib.sha256(self.cobol_path.read_bytes()).hexdigest()

    @property
    def analysis(self) -> ProgramAnalysis:
        if self._analysis is None:
            self._analysis = analyze(self.source)
        return self._analysis

    @property
    def correct_impl(self) -> Path | None:
        p = self.modern_dir / "correct.py" if self.modern_dir else None
        return p if p and p.exists() else None

    def field_keys(self) -> tuple[dict[str, str], dict[str, str]]:
        """COBOL field name -> modern API key (IN-/OUT- prefix dropped, snake_case)."""
        return ({f.name: api_key(f.name) for f in self.analysis.input.fields},
                {f.name: api_key(f.name) for f in self.analysis.output.fields})

    def invariants(self) -> tuple[list, list]:
        if not self.invariants_path:
            return [], []
        mod = _load_module(self.invariants_path, f"necro_inv_{self.id}")
        return list(getattr(mod, "INVARIANTS", [])), list(getattr(mod, "METAMORPHIC", []))

    def examples(self) -> list[dict[str, str]]:
        if not self.examples_path:
            return []
        return json.loads(self.examples_path.read_text())["cases"]

    def defects(self) -> list[dict[str, Any]]:
        if not self.modern_dir or not (self.modern_dir / "defects.json").exists():
            return []
        return json.loads((self.modern_dir / "defects.json").read_text())["defects"]

    def seeded(self) -> dict[str, Any] | None:
        if not self.modern_dir or not (self.modern_dir / "seeded.json").exists():
            return None
        return json.loads((self.modern_dir / "seeded.json").read_text())

    def summary(self) -> dict[str, Any]:
        try:
            a = self.analysis
            width = {"input": a.input.width, "output": a.output.width}
            err = None
        except Exception as e:  # noqa: BLE001
            width, err = None, str(e)
        return {"id": self.id, "title": self.title, "description": self.description, "bundled": self.bundled,
                "source_sha256": self.source_sha256, "record_width": width, "contract_error": err,
                "has_invariants": self.invariants_path is not None,
                "has_reference_modern": self.correct_impl is not None,
                "has_seeded_scenario": self.seeded() is not None, "n_defects": len(self.defects())}


def api_key(cobol_name: str) -> str:
    n = re.sub(r"^(IN|OUT)-", "", cobol_name)
    return n.lower().replace("-", "_")


def _load_module(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _from_manifest(d: Path) -> Program:
    m = json.loads((d / "program.json").read_text())
    return Program(
        id=m["id"], title=m["title"], description=m.get("description", ""), cobol_path=d / m["cobol"],
        bundled=True,
        invariants_path=(d / m["invariants"]) if m.get("invariants") else None,
        examples_path=(d / m["examples"]) if m.get("examples") else None,
        modern_dir=ROOT / m["modern_dir"] if m.get("modern_dir") else None,
    )


def list_programs() -> list[Program]:
    out = []
    if LEGACY_DIR.exists():
        for d in sorted(LEGACY_DIR.iterdir()):
            if (d / "program.json").exists():
                out.append(_from_manifest(d))
    if UPLOAD_DIR.exists():
        for d in sorted(UPLOAD_DIR.iterdir()):
            src = next(d.glob("*.cbl"), None)
            if src:
                out.append(Program(id=d.name, title=f"Uploaded: {d.name}", description="User-uploaded COBOL program",
                                   cobol_path=src, bundled=False))
    return out


def get_program(pid: str) -> Program:
    for p in list_programs():
        if p.id == pid:
            return p
    raise KeyError(f"unknown program '{pid}'")


MAX_UPLOAD_BYTES = 64 * 1024


def register_upload(pid: str, source: str) -> Program:
    """Validate and store an uploaded COBOL program. The contract check is static; compilation
    and execution happen only inside the sandbox."""
    if not ID_RE.match(pid):
        raise ValueError("program id must match ^[a-z][a-z0-9_]{1,30}$")
    if any(p.id == pid for p in list_programs()):
        raise ValueError(f"program id '{pid}' already exists")
    if len(source.encode()) > MAX_UPLOAD_BYTES:
        raise ValueError("source exceeds 64 KiB")
    if "\x00" in source:
        raise ValueError("binary content rejected")
    analyze(source)  # raises CobolContractError describing the violated contract clause
    d = UPLOAD_DIR / pid
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{pid}.cbl").write_text(source)
    return get_program(pid)


def decimal_from_json(v: Any) -> Decimal:
    return Decimal(str(v))
