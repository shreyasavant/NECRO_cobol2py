"""Agent roles. Each agent has a narrow contract: declared inputs, structured output, and the
resources it may NOT touch (see .kiro/steering/agent-contracts.md).

  Archaeologist      in: legacy source            out: behavioral spec          (deterministic; no LLM)
  Resurrection       in: spec + legacy source     out: modern module + contract (LLM or replay)
  AdversarialTesting in: spec only (never sees any modern code)   out: test suite + results
  Repair             in: failing counterexamples + modern source + legacy excerpt   out: patched module
  Auditor            in: persisted artifacts only                  out: report     (deterministic; no LLM)

Authority: executable evidence. No agent output is accepted on its own say-so.
"""
from __future__ import annotations

import ast
import difflib
import hashlib
import re
from pathlib import Path
from typing import Any

from necro.agents.llm import LLMError, LLMProvider, LLMResponse
from necro.programs import Program
from necro.verification.cases import rounding_fractions

ALLOWED_IMPORTS = {"decimal", "math", "typing", "dataclasses", "enum", "functools", "fractions", "__future__"}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "input", "globals", "locals", "getattr", "setattr"}


class CodeRejected(ValueError):
    """Generated code failed static screening. The sandbox remains the real security boundary."""


def screen_python(src: str) -> None:
    if len(src) > 60_000:
        raise CodeRejected("module too large")
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        raise CodeRejected(f"syntax error: {e}") from e
    has_process = False
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    raise CodeRejected(f"import of '{a.name}' not allowed")
        elif isinstance(n, ast.ImportFrom):
            if (n.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                raise CodeRejected(f"import from '{n.module}' not allowed")
        elif isinstance(n, ast.Name) and n.id in FORBIDDEN_NAMES:
            raise CodeRejected(f"use of '{n.id}' not allowed")
        elif isinstance(n, ast.Attribute) and n.attr.startswith("__"):
            raise CodeRejected(f"dunder attribute '{n.attr}' not allowed")
        elif isinstance(n, ast.FunctionDef) and n.name == "process":
            has_process = True
    if not has_process:
        raise CodeRejected("module must define process(req: dict) -> dict")


def extract_code(text: str) -> str:
    m = re.findall(r"```(?:python)?\n(.*?)```", text, re.S)
    if not m:
        raise CodeRejected("response contained no fenced python block")
    return max(m, key=len).strip() + "\n"


def unified_diff(old: str, new: str, name: str = "impl.py") -> str:
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{name}", f"b/{name}", n=2))


def sha(s: str | bytes) -> str:
    return hashlib.sha256(s if isinstance(s, bytes) else s.encode()).hexdigest()


# ------------------------------------------------------------------ Archaeologist

class Archaeologist:
    name = "archaeologist"

    def run(self, program: Program) -> dict[str, Any]:
        a = program.analysis
        j = a.to_json()
        invs, mrs = program.invariants()
        keys_in, keys_out = program.field_keys()
        spec = {
            "program_id": a.program_id,
            "source_sha256": program.source_sha256,
            "io_contract": {"input": j["input"], "output": j["output"],
                            "api_keys": {"input": keys_in, "output": keys_out}},
            "operations": j["operations"],
            "reject_codes": j["reject_codes"],
            "paragraphs": j["paragraphs"],
            "rules": j["rules"],
            "boundary_literals": j["numeric_literals"],
            "rounded_fraction_literals": [str(x) for x in rounding_fractions(a)],
            "working_storage": j["working_fields"],
            "invariants": [{"id": i[0], "description": i[1]} for i in invs],
            "metamorphic_relations": [{"id": m[0], "description": m[1]} for m in mrs],
            "numeric_semantics": [
                "COBOL ROUNDED (default) rounds half away from zero: use decimal.ROUND_HALF_UP",
                "Fixed-point fields: PIC 9(n)V9(m) has exactly m fractional digits; never use float",
                "Values that do not fit the destination PIC are a discrepancy, not silently truncated",
            ],
            "limitations": ["Static analysis covers IF/EVALUATE/COMPUTE/MOVE; PERFORM loops, tables, REDEFINES and file I/O "
                            "beyond the stdin/stdout contract are out of scope."],
        }
        return spec


# ------------------------------------------------------------------ Resurrection

RESURRECT_SYSTEM = (
    "You are a software modernization engineer. Translate the given COBOL program into a single self-contained "
    "Python 3.11 module. Reply with ONE ```python fenced block and nothing else."
)


def contract_text(program: Program) -> str:
    ik, ok = program.field_keys()
    a = program.analysis
    def d(f, k): return f"  - {k!r}: {'Decimal, scale ' + str(f.scale) if f.kind == 'numeric' else 'str (trailing spaces stripped)'}  [COBOL {f.name} PIC {f.pic}]"
    return ("REQUEST dict keys:\n" + "\n".join(d(f, ik[f.name]) for f in a.input.fields) +
            "\n(if a numeric COBOL field contains non-numeric bytes, its value is a plain str, mirroring IS NOT NUMERIC)\n"
            "RESPONSE dict keys (all required):\n" + "\n".join(d(f, ok[f.name]) for f in a.output.fields))


class Resurrection:
    name = "resurrection"

    def run(self, program: Program, spec: dict[str, Any], provider: LLMProvider) -> tuple[str, LLMResponse, list[str]]:
        prompt = (
            f"COBOL source ({program.cobol_path.name}):\n```cobol\n{program.source}\n```\n\n"
            f"Write `def process(req: dict) -> dict` implementing exactly the observable behavior of the COBOL "
            f"program for ONE record.\n{contract_text(program)}\n\n"
            "Rules: use only the `decimal` module for money; preserve COBOL rounding semantics (ROUNDED = half-up); "
            "preserve rejection codes and their precedence; do not read files or use the network; no I/O.\n")
        resp = provider.complete("resurrect", RESURRECT_SYSTEM, prompt)
        code = extract_code(resp.text)
        screen_python(code)
        assumptions = [
            "Record I/O is handled by the NECRO harness; the module implements one-record semantics only.",
            "Non-numeric numeric fields arrive as str and must be rejected like COBOL IS NOT NUMERIC.",
        ]
        return code, resp, assumptions


# ------------------------------------------------------------------ Adversarial testing

class AdversarialTesting:
    """Generates and executes tests. By construction it receives only the Program (legacy side) and an
    implementation *path* to execute; it never reads modern source, so test design cannot be
    contaminated by (or tuned to) the code under test."""
    name = "adversarial-testing"

    def run(self, executor, impl: Path, spec_cfg, progress) -> dict[str, Any]:
        from necro.verification.engine import validate
        return validate(executor, impl, spec_cfg, progress)


# ------------------------------------------------------------------ Repair

REPAIR_SYSTEM = (
    "You are a debugging engineer. A modern Python implementation disagrees with a COBOL oracle on concrete "
    "inputs. Diagnose the root cause from the evidence and return the COMPLETE corrected module. Format:\n"
    "ROOT_CAUSE: <one paragraph>\n```python\n<full module>\n```\n"
    "Never special-case the failing inputs; fix the general behavior. Do not weaken validation."
)


class Repair:
    name = "repair"

    def run(self, program: Program, impl_src: str, validation: dict[str, Any], history: list[dict[str, Any]],
            provider: LLMProvider) -> dict[str, Any]:
        ces = validation["counterexamples"][:6]
        ev = []
        for c in ces:
            ev.append(f"- input record {c['line']!r}\n  input={c['input']}\n  COBOL oracle={c['legacy']}\n"
                      f"  modern={c['modern']} error={c['error']}\n  differing fields={c['diff_fields']} "
                      f"(category {c['category']}, {c['cluster_size']} similar failures)")
        inv = [i for i in validation["invariants"] if i["violated_modern"]]
        prior = "\n".join(f"- attempt {h['iteration']}: {h['root_cause'][:200]} -> {h['mismatches_after']} mismatches remained"
                          for h in history) or "none"
        relevant = self._legacy_excerpt(program, ces)
        prompt = (f"Counterexamples (minimized, executed against the real COBOL binary):\n" + "\n".join(ev) +
                  f"\n\nViolated business invariants: {[i['id'] + ': ' + i['description'] for i in inv] or 'none'}\n"
                  f"Previous repair attempts: {prior}\n\nRelevant COBOL excerpt:\n```cobol\n{relevant}\n```\n\n"
                  f"Current modern module:\n```python\n{impl_src}\n```\n\n{contract_text(program)}")
        resp = provider.complete("repair", REPAIR_SYSTEM, prompt)
        m = re.search(r"ROOT_CAUSE:\s*(.+?)(?:\n```|\Z)", resp.text, re.S)
        root = m.group(1).strip() if m else "(no root cause provided)"
        code = extract_code(resp.text)
        screen_python(code)
        return {"root_cause": root, "code": code, "diff": unified_diff(impl_src, code), "response": resp}

    @staticmethod
    def _legacy_excerpt(program: Program, ces: list[dict[str, Any]]) -> str:
        """The legacy program is small enough to include in full (capped); the failing record and
        the paragraph structure are already in the evidence above."""
        return program.source[:12000]
