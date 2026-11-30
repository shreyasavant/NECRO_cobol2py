#!/usr/bin/env python3
"""NECRO MCP server (stdio). Exposes the verification pipeline to Kiro and other MCP clients.

Run: backend/.venv/bin/python mcp-server/server.py
All execution goes through the same sandboxed Executor as the API. Tool results are JSON text.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi import HTTPException  # noqa: E402
from mcp.server.fastmcp import FastMCP  # noqa: E402

from necro import store  # noqa: E402
from necro.agents.roles import Archaeologist  # noqa: E402
from necro.api.app import ExecBody, execute, resolve_impl  # noqa: E402
from necro.programs import get_program  # noqa: E402
from necro.reports.builder import to_markdown  # noqa: E402
from necro.verification.engine import Executor, SuiteSpec, validate  # noqa: E402

mcp = FastMCP("necro")


def _j(x) -> str:
    return json.dumps(x, indent=1, default=str)


import functools  # noqa: E402


def _guard(fn):
    @functools.wraps(fn)
    def wrap(*a, **k):
        try:
            return fn(*a, **k)
        except HTTPException as e:
            return _j({"error": e.detail, "status": e.status_code})
        except (KeyError, ValueError) as e:
            return _j({"error": str(e)})
    return wrap


@mcp.tool()
@_guard
def compile_cobol(program_id: str) -> str:
    """Compile the program's COBOL source in the sandbox (content-addressed cache). Returns hash, compiler, backend."""
    ex = Executor(get_program(program_id))
    c = ex.compiled
    return _j({"program_id": program_id, "source_sha256": c.source_sha256, "compiler": c.compiler, "sandbox": c.backend})


@mcp.tool()
@_guard
def execute_legacy(program_id: str, record: dict[str, str]) -> str:
    """Run one record (API-key fields, decimal strings) through the real COBOL binary."""
    r = execute(ExecBody(program_id=program_id, input=record, implementation="reference"))
    return _j({"input_line": r["input_line"], "legacy": r["legacy"], "sandbox": r["sandbox"]})


@mcp.tool()
@_guard
def execute_modern(program_id: str, implementation: str, record: dict[str, str]) -> str:
    """Run one record through a modern implementation ('reference', 'seeded', or 'run:<run_id>:<n>') and compare with COBOL."""
    return _j(execute(ExecBody(program_id=program_id, input=record, implementation=implementation)))


@mcp.tool()
@_guard
def run_differential_tests(program_id: str, implementation: str = "reference", seed: int = 1, quick: bool = True) -> str:
    """Run the differential suite against COBOL. quick=true uses a reduced suite. Returns counts, clusters, minimized counterexamples."""
    p = get_program(program_id)
    impl = resolve_impl(p, implementation)
    spec = SuiteSpec(seed=seed, **({"n_random": 300, "n_boundary": 200, "n_sweep": 1500, "n_relational": 500} if quick else {}))
    r = validate(Executor(p), impl, spec)
    r.pop("per_case")
    return _j(r)


@mcp.tool()
@_guard
def get_counterexamples(run_id: str, iteration: int | None = None) -> str:
    """Minimized counterexamples recorded in a run (all iterations, or one)."""
    out = []
    for n in range(0, 12):
        if iteration is not None and n != iteration:
            continue
        a = store.get_artifact(run_id, f"validation_{n}")
        if a:
            out.append({"iteration": n, "n_mismatches": a["n_mismatches"], "counterexamples": a["counterexamples"]})
    return _j(out or {"error": "no validation artifacts for run"})


@mcp.tool()
@_guard
def inspect_specification(program_id: str) -> str:
    """Behavioral specification extracted by the Archaeologist: layouts, rules with line references, invariants."""
    return _j(Archaeologist().run(get_program(program_id)))


@mcp.tool()
@_guard
def get_execution_trace(run_id: str, after: int = 0) -> str:
    """Persisted orchestrator/agent events of a run with seq > after."""
    return _j(store.events_since(run_id, after))


@mcp.tool()
@_guard
def generate_report(run_id: str, format: str = "json") -> str:
    """Validation report for a finished run (format: json | markdown)."""
    r = store.get_artifact(run_id, "report")
    if r is None:
        return _j({"error": "report not available"})
    return to_markdown(r) if format == "markdown" else _j(r)


if __name__ == "__main__":
    mcp.run()
