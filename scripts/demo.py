#!/usr/bin/env python3
"""Run the seeded demonstration scenario end to end and print the evidence.
usage: demo.py [program_id] [--report-only]"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
from necro import store
from necro.orchestrator import Orchestrator, RunConfig
from necro.reports.builder import to_markdown

args = [a for a in sys.argv[1:] if not a.startswith("--")]
pid = args[0] if args else "banking"
if "--report-only" in sys.argv:
    runs = [r for r in store.list_runs(200) if r["program_id"] == pid and r["status"] == "VALIDATED"]
    if not runs: sys.exit("no validated run found; run `make demo` first")
    rep = store.get_artifact(runs[0]["id"], "report")
else:
    print(f"SEEDED DEMONSTRATION SCENARIO ({pid}): injected defects, recorded repairs, live execution against real COBOL\n")
    o = Orchestrator(RunConfig(pid, "seeded"))
    res = o.run()
    for e in store.events_since(o.run_id):
        p = e["payload"]
        if e["type"] == "stage" and p["status"] == "completed":
            extra = f" mismatches={p['n_mismatches']}/{p['n_cases']}" if p["stage"] == "TESTING" else ""
            print(f"  [{p['stage']:<13}]{extra}")
        elif e["type"] == "counterexample":
            print(f"      counterexample {p['line']!r} ({p['category']}, cluster of {p['cluster_size']}, {p['shrink_steps']} shrink steps)")
    rep = res["report"]
    print(f"\nOutcome: {res['outcome']}  run={o.run_id}\n")
if rep:
    out = ROOT / "data" / f"latest-report-{pid}.md"
    out.write_text(to_markdown(rep)); print(to_markdown(rep)); print(f"(saved to {out})")
