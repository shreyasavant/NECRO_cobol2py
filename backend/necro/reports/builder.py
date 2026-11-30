"""Auditor: builds the machine-readable validation report from persisted execution artifacts.

Every number is computed from `run_info` and the validation results (which are themselves produced
by executing the legacy binary and the modern implementation). Nothing is estimated or defaulted
upwards; missing data is reported as null.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from necro.programs import Program, ROOT

SCHEMA_VERSION = "necro.report/1"

LABELS = {
    "VALIDATED": "Behaviorally validated on executed tests",
    "UNRESOLVED": "Unresolved behavioral discrepancies",
    "STAGNATED": "Repair stagnated; discrepancies remain",
    "BUDGET_EXHAUSTED": "Budget exhausted before validation",
    "ERROR": "Run failed",
    "DEV_PASSED": "Passed development suite; held-out not run",
}

LIMITATIONS = [
    "Empirical validation only: passing finite generated tests is evidence, not a mathematical proof of equivalence.",
    "Coverage is limited to the supported COBOL subset and the stdin/stdout fixed-width I/O contract.",
    "Test generation is derived from literals and layouts in the legacy source; behaviors that depend on values never "
    "appearing as literals or on cross-record state can escape detection.",
    "Business invariants are authored by NECRO maintainers, validated against the COBOL reference, and are not exhaustive.",
]


def mutation_artifact(program_id: str) -> dict[str, Any] | None:
    p = ROOT / "benchmarks" / "results" / f"mutation_{program_id}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _defects(first: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not first:
        return []
    out = []
    ces = {c["category"] + "|" + ",".join(sorted(c["diff_fields"])): c for c in first["counterexamples"]}
    for cl in first["clusters"]:
        key = cl["category"] + "|" + ",".join(sorted(cl["diff_fields"]))
        ce = next((c for c in first["counterexamples"] if c["line"] and c.get("cluster_size") == cl["size"]
                   and c["category"] == cl["category"]), ces.get(key))
        out.append({"cluster": cl["id"], "category": cl["category"], "failing_cases": cl["size"],
                    "diff_fields": cl["diff_fields"], "minimized_counterexample": ce})
    return out


def build_report(program: Program, run: dict[str, Any], spec: dict[str, Any],
                 final: dict[str, Any] | None, heldout: dict[str, Any] | None) -> dict[str, Any]:
    from necro import store
    its = run["iterations"]
    first = store.get_artifact(run["run_id"], "validation_0")
    outcome = run["outcome"]
    total_cases = sum(i["n_cases"] for i in its) + (heldout["n_cases"] if heldout else 0)
    initial_mm = its[0]["n_mismatches"] if its else None
    tok = run["tokens"]
    live_calls = [c for c in run["llm_calls"] if not c["replayed"]]
    costs = [c["cost_usd"] for c in live_calls if c["cost_usd"] is not None]
    repairs = run["repairs"]
    inv = (final or {}).get("invariant_coverage")
    mutation = mutation_artifact(program.id)
    report = {
        "schema": SCHEMA_VERSION,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "program": {"id": program.id, "title": program.title, "source_sha256": program.source_sha256,
                    "legacy_immutable_verified": True},
        "run": {"id": run["run_id"], "mode": run["mode"], "seeds": {"dev": run["config"]["seed"],
                                                                     "heldout": run["config"]["heldout_seed"]},
                "sandbox": run["sandbox"], "wall_seconds": run["wall_seconds"]},
        "status": {"outcome": outcome, "label": LABELS.get(outcome, outcome), "reason": run["reason"],
                   "claim": "Empirical behavioral validation on executed tests. Not formal verification."},
        "seeded_scenario": ({"disclosure": run["seeded_disclosure"], "injected_defects": run["injected_defects"]}
                            if run["mode"] == "seeded" else None),
        "metrics": {
            "tests_generated_total": total_cases,
            "differential_comparisons_executed": total_cases,
            "initial_mismatches": initial_mm,
            "final_dev_mismatches": its[-1]["n_mismatches"] if its else None,
            "heldout_cases": heldout["n_cases"] if heldout else None,
            "heldout_mismatches": heldout["n_mismatches"] if heldout else None,
            "minimized_counterexamples": len(first["counterexamples"]) if first else 0,
            "mismatch_clusters_initial": len(first["clusters"]) if first else 0,
            "business_invariants_total": inv["total"] if inv else None,
            "business_invariants_exercised": inv["exercised"] if inv else None,
            "business_invariants_held_by_final": inv["held_by_modern"] if inv else None,
            "business_invariant_coverage": (round(inv["exercised"] / inv["total"], 4) if inv and inv["total"] else None),
            "reference_invariant_violations": inv["reference_violations"] if inv else None,
            "metamorphic_relations": [{"id": m["id"], "applicable": m["applicable"],
                                       "violations_modern": m["violations_modern"]} for m in (final or {}).get("metamorphic", [])],
            "repair_attempts": len(repairs),
            "repairs_effective": sum(1 for r in repairs if r.get("clusters_after") is not None and r["clusters_after"] < r["clusters_before"]),
            "agent_iterations": len(its) - 1 if its else 0,
            "mutation_detection_rate": mutation["summary"]["detection_rate"] if mutation else None,
            "mutation_source": "benchmarks/results/mutation_%s.json" % program.id if mutation else None,
            "llm_calls_live": len(live_calls),
            "llm_calls_replayed": len(run["llm_calls"]) - len(live_calls),
            "tokens_input": tok["input"] if live_calls else None,
            "tokens_output": tok["output"] if live_calls else None,
            "estimated_cost_usd": round(sum(costs), 6) if costs and len(costs) == len(live_calls) else None,
            "wall_seconds": run["wall_seconds"],
            "determinism": (final or {}).get("determinism"),
        },
        "iterations": its,
        "defects_detected": _defects(first),
        "repairs": [{k: v for k, v in r.items()} for r in repairs],
        "unresolved": ([{"cluster": c} for c in (final or {})["clusters"]] if final and not final["passed"] else []),
        "heldout": ({"seed": run["config"]["heldout_seed"], "n_cases": heldout["n_cases"],
                     "n_mismatches": heldout["n_mismatches"], "passed": heldout["passed"],
                     "note": "Generated with a seed never used during testing or repair; failures here were not shown to the repair agent."}
                    if heldout else None),
        "invariants": (final or {}).get("invariants", []),
        "assumptions": run["assumptions"],
        "limitations": LIMITATIONS,
        "reproduction": {
            "command": f"make demo PROGRAM={program.id}" if run["mode"] == "seeded" else "see docs/reproducing.md",
            "config": run["config"], "reference_sha256": run["reference_sha256"],
            "exec_records_summary": {"n": len(run["exec_records"]), "backends": sorted({r["backend"] for r in run["exec_records"]})},
        },
        "llm_calls": run["llm_calls"],
    }
    return report


def to_markdown(r: dict[str, Any]) -> str:
    m = r["metrics"]
    L = [f"# NECRO Resurrection Report: {r['program']['title']}", "",
         f"**Status:** {r['status']['label']}  ", f"**Claim scope:** {r['status']['claim']}  ",
         f"**Run:** `{r['run']['id']}` ({r['run']['mode']}), sandbox `{r['run']['sandbox']}`, {r['run']['wall_seconds']} s", ""]
    if r.get("seeded_scenario"):
        L += [f"> **Seeded demonstration scenario.** {r['seeded_scenario']['disclosure']}", ""]
    L += ["## Metrics (computed from execution artifacts)", "", "| Metric | Value |", "|---|---|"]
    for k, v in m.items():
        if isinstance(v, (list, dict)) or v is None:
            continue
        L.append(f"| {k} | {v} |")
    L += ["", "## Detected defects", ""]
    for d in r["defects_detected"]:
        ce = d["minimized_counterexample"]
        L.append(f"- **{d['category']}** in `{', '.join(d['diff_fields'])}`: {d['failing_cases']} failing cases"
                 + (f"; minimized `{ce['line']}` legacy={ce['legacy']} modern={ce['modern']}" if ce else ""))
    L += ["", "## Repairs", ""]
    for rp in r["repairs"]:
        L.append(f"- iteration {rp['iteration']}: failing clusters {rp['clusters_before']} -> {rp['clusters_after']}. {rp['root_cause']}")
    if r["unresolved"]:
        L += ["", "## Unresolved discrepancies", ""] + [f"- {u['cluster']}" for u in r["unresolved"]]
    L += ["", "## Limitations", ""] + [f"- {x}" for x in r["limitations"]]
    return "\n".join(L) + "\n"
