#!/usr/bin/env python3
"""Run one live Kiro-mode resurrection (Kiro CLI translates and repairs; NECRO validates against COBOL).

usage: LIVE_KIRO_ENABLED=true scripts/kiro_live_run.py [program_id] [max_iterations] [kiro|kiro-repair]
Spends Kiro credits from the active `kiro-cli` login (or KIRO_API_KEY).
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from necro.orchestrator import Orchestrator, RunConfig  # noqa: E402

pid = sys.argv[1] if len(sys.argv) > 1 else "banking"
iters = int(sys.argv[2]) if len(sys.argv) > 2 else 3
t = time.time()
mode = sys.argv[3] if len(sys.argv) > 3 else "kiro"
o = Orchestrator(RunConfig(pid, mode, max_iterations=iters))
r = o.run()
rep = r["report"] or {}
print("RUN", o.run_id, r["outcome"], r["reason"], round(time.time() - t, 1), "s", flush=True)
print("ITER", json.dumps([(i["iteration"], i["n_cases"], i["n_mismatches"], i["n_clusters"]) for i in rep.get("iterations", [])]))
print("LLM", json.dumps(rep.get("llm_calls", [])))
for rp in rep.get("repairs", []):
    print("REPAIR", rp["iteration"], "clusters", rp.get("clusters_before"), "->", rp.get("clusters_after"),
          "| root cause:", rp["root_cause"][:300].replace("\n", " "))
    print(rp["diff"][:1500])
m = rep.get("metrics", {})
print("METRICS", json.dumps({k: m.get(k) for k in ("initial_mismatches", "heldout_mismatches", "repair_attempts", "llm_calls_live", "kiro_credits")}))
