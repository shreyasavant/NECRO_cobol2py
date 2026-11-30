"""Mutation testing of the validation suite.

Mutants are (a) the curated defect catalog (modern/<id>/defects.json) and (b) automatic AST mutants of
the correct modern module. A mutant is KILLED when the suite reports any mismatch, invariant violation or
metamorphic violation. Surviving auto mutants may be semantically equivalent to the original; NECRO does not
attempt equivalence analysis, so the rate is a lower bound on suite strength, reported as is.
"""
from __future__ import annotations

import ast
import copy
import random
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from necro.defects import apply_defects
from necro.programs import Program
from necro.verification.engine import Executor, SuiteSpec, compare, validate

CMP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
ARITH = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div}
ROUND = {"ROUND_HALF_UP": "ROUND_DOWN", "ROUND_HALF_EVEN": "ROUND_HALF_UP"}


class _Sites(ast.NodeVisitor):
    def __init__(self) -> None:
        self.sites: list[tuple[str, ast.AST]] = []

    def visit_Compare(self, n):
        if len(n.ops) == 1 and type(n.ops[0]) in CMP:
            self.sites.append(("compare", n))
        self.generic_visit(n)

    def visit_BinOp(self, n):
        if type(n.op) in ARITH:
            self.sites.append(("arith", n))
        self.generic_visit(n)

    def visit_Constant(self, n):
        self.sites.append(("const", n)) if isinstance(n.value, (int, str)) and not isinstance(n.value, bool) else None

    def visit_Name(self, n):
        if n.id in ROUND:
            self.sites.append(("round", n))

    def visit_BoolOp(self, n):
        self.sites.append(("boolop", n))
        self.generic_visit(n)


def _mutate(tree: ast.Module, idx: int) -> tuple[str, str] | None:
    t = copy.deepcopy(tree)
    v = _Sites()
    v.visit(t)
    kind, n = v.sites[idx]
    if kind == "compare":
        old = type(n.ops[0]).__name__
        n.ops[0] = CMP[type(n.ops[0])]()
        desc = f"comparison {old} -> {type(n.ops[0]).__name__}"
    elif kind == "arith":
        old = type(n.op).__name__
        n.op = ARITH[type(n.op)]()
        desc = f"arithmetic {old} -> {type(n.op).__name__}"
    elif kind == "const":
        val = n.value
        if isinstance(val, int):
            n.value = val + 1
        elif val.replace(".", "").replace("-", "").isdigit() and val:
            ds = list(val)
            for i in range(len(ds) - 1, -1, -1):
                if ds[i].isdigit():
                    ds[i] = str((int(ds[i]) + 1) % 10)
                    break
            n.value = "".join(ds)
        elif len(val) == 3 and val[0] == "R" and val[1:].isdigit():
            n.value = "R%02d" % ((int(val[1:]) % 99) + 1)
        else:
            return None
        desc = f"constant {val!r} -> {n.value!r}"
    elif kind == "round":
        desc = f"rounding {n.id} -> {ROUND[n.id]}"
        n.id = ROUND[n.id]
    else:
        n.op = ast.Or() if isinstance(n.op, ast.And) else ast.And()
        desc = "boolean and/or swapped"
    ast.fix_missing_locations(t)
    src = ast.unparse(t)
    if "ROUND_DOWN" in src and "import" in src and "ROUND_DOWN" not in src.split("\n\n")[0]:
        src = "from decimal import ROUND_DOWN, ROUND_HALF_EVEN\n" + src
    return src, f"line {getattr(n, 'lineno', '?')}: {desc}"


def auto_mutants(source: str, limit: int, seed: int = 1) -> list[tuple[str, str]]:
    tree = ast.parse(source)
    v = _Sites()
    v.visit(tree)
    idxs = list(range(len(v.sites)))
    random.Random(seed).shuffle(idxs)
    out: list[tuple[str, str]] = []
    orig = ast.unparse(tree)
    for i in idxs:
        try:
            m = _mutate(tree, i)
        except Exception:  # noqa: BLE001
            continue
        if m and m[0] != orig:
            out.append(m)
        if len(out) >= limit:
            break
    return out


def run_mutation(program: Program, auto_limit: int = 60, workers: int = 4, seed: int = 1) -> dict[str, Any]:
    assert program.correct_impl
    ex = Executor(program)
    correct = program.correct_impl.read_text()
    spec = SuiteSpec(seed=seed, do_shrink=False)
    tmp = Path(tempfile.mkdtemp(prefix="necro-mut-"))
    jobs: list[dict[str, Any]] = []
    for d in program.defects():
        jobs.append({"id": d["id"], "source": "catalog", "category": d["category"], "description": d["title"],
                     "code": apply_defects(correct, [d])})
    for n, (code, desc) in enumerate(auto_mutants(correct, auto_limit, seed), 1):
        jobs.append({"id": f"A{n:03d}", "source": "auto", "category": "ast-mutation", "description": desc, "code": code})
    ex_lines = [program.analysis.input.encode(_example_record(program, e)) for e in program.examples()]

    def work(j: dict[str, Any]) -> dict[str, Any]:
        f = tmp / f"{j['id']}.py"
        f.write_text(j["code"])
        r = validate(ex, f, spec)
        base_killed = None
        if ex_lines:
            leg = ex.run_legacy(ex_lines)
            base_killed = bool(compare(ex, ex_lines, leg, ex.run_modern(f, ex_lines), [""] * len(ex_lines)))
        first = next((c for c in r["per_case"] if c["status"] == 1), None)
        return {"id": j["id"], "source": j["source"], "category": j["category"], "description": j["description"],
                "killed": not r["passed"], "n_mismatches": r["n_mismatches"],
                "killed_by_invariant_or_metamorphic": (r["n_mismatches"] == 0 and not r["passed"]),
                "killed_by_examples": base_killed, "first_counterexample": first["line"] if first else None}

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(work, jobs))
    def rate(rs): return round(sum(r["killed"] for r in rs) / len(rs), 4) if rs else None
    cat = [r for r in results if r["source"] == "catalog"]
    auto = [r for r in results if r["source"] == "auto"]
    ex_res = [r for r in results if r["killed_by_examples"] is not None]
    return {
        "program": program.id, "generated_at": __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime()),
        "suite": {"seed": seed, "kind": "NECRO property-based differential suite (boundary+sweep+relational+random)"},
        "summary": {"total": len(results), "killed": sum(r["killed"] for r in results),
                    "survived": sum(not r["killed"] for r in results), "detection_rate": rate(results),
                    "catalog_total": len(cat), "catalog_killed": sum(r["killed"] for r in cat), "catalog_rate": rate(cat),
                    "auto_total": len(auto), "auto_killed": sum(r["killed"] for r in auto), "auto_rate": rate(auto),
                    "note": "Surviving auto mutants may be semantically equivalent to the original module; equivalence is not analysed."},
        "baseline_examples": {"total": len(ex_res), "killed": sum(bool(r["killed_by_examples"]) for r in ex_res),
                              "detection_rate": round(sum(bool(r["killed_by_examples"]) for r in ex_res) / len(ex_res), 4) if ex_res else None,
                              "n_example_cases": len(ex_lines)},
        "mutants": results,
    }


def _example_record(program: Program, e: dict[str, str]) -> dict[str, Any]:
    from decimal import Decimal
    ik, _ = program.field_keys()
    rec = {}
    for f in program.analysis.input.fields:
        v = e[ik[f.name]]
        rec[f.name] = Decimal(v) if f.kind == "numeric" else v
    return rec
