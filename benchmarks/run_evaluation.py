#!/usr/bin/env python3
"""Evaluation harness: four configurations over the same legacy programs and the same predefined
defect scenarios (one catalogued defect per scenario).

 1 direct      AI translation shipped without independent validation.
 2 unit        Translation + conventional example-based unit tests (examples.json, expected values from COBOL).
               Failing examples trigger repair; passing examples ship.
 3 necro_detect NECRO property-based differential suite; flags defects, no repair.
 4 necro_repair Full NECRO loop: differential testing, bounded counterexample-driven repair, held-out gate.

Yardstick: an EVALUATION suite with seed 424242, distinct from the dev seeds (1, 7920, ...) and the held-out
gate seed (777001) and never shown to any repair step. A delivered implementation 'passes' if it has zero
mismatches/violations on that suite.

IMPORTANT, what repair means here: no API key is assumed. Repairs are RECORDED PATCHES (the correct module) replayed
by the Repair agent, so `repair_rate` measures whether each configuration's validation machinery detects the
defect and accepts a correct fix, NOT an LLM's debugging ability. Run with --live (needs LIVE_KIRO_ENABLED=true and a Kiro CLI login) for a live
repair agent.
"""
import json, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
from necro.agents.llm import ReplayProvider, provider_from_env
from necro.defects import apply_defects
from necro.orchestrator import Orchestrator, RunConfig
from necro.programs import get_program
from necro.verification.engine import Executor, SuiteSpec, compare, validate
from necro.verification.mutation import _example_record

EVAL_SEED = 424242
CONFIGS = [
    {"id": "direct", "name": "Direct AI translation", "description": "Translation shipped with no independent validation."},
    {"id": "unit", "name": "AI + example-based unit tests", "description": "15 hand-written ordinary-transaction examples (expected values from COBOL); failures trigger repair."},
    {"id": "necro_detect", "name": "NECRO differential testing", "description": "Property-based differential suite; flags defects, no repair."},
    {"id": "necro_repair", "name": "NECRO + bounded repair", "description": "Differential testing, counterexample-driven repair, held-out gate."},
]
LIVE = "--live" in sys.argv
_cache = {}
def eval_impl(ex, f):
    h = f.read_text()
    if h not in _cache:
        r = validate(ex, f, SuiteSpec(seed=EVAL_SEED, n_random=2000, do_shrink=False))
        _cache[h] = (r["n_mismatches"] + r["n_invariant_violating_cases"], r["passed"])
    return _cache[h]

def scenario(pid, d):
    p = get_program(pid); ex = Executor(p)
    correct = p.correct_impl.read_text(); bad = apply_defects(correct, [d])
    tmp = Path(tempfile.mkdtemp(prefix="necro-eval-")); fb = tmp / "bad.py"; fb.write_text(bad)
    fc = tmp / "good.py"; fc.write_text(correct)
    base = {"program": pid, "defect_id": d["id"], "category": d["category"]}
    out = []
    bad_mm, bad_ok = eval_impl(ex, fb)
    # 1 direct
    out.append({**base, "config": "direct", "detected": False, "delivered": True, "eval_mismatches": bad_mm, "repaired": None, "iterations": 0})
    # 2 unit tests
    lines = [p.analysis.input.encode(_example_record(p, e)) for e in p.examples()]
    det = bool(compare(ex, lines, ex.run_legacy(lines), ex.run_modern(fb, lines), [""] * len(lines)))
    if det:
        fixed_ok = not compare(ex, lines, ex.run_legacy(lines), ex.run_modern(fc, lines), [""] * len(lines))
        mm = eval_impl(ex, fc)[0] if fixed_ok else bad_mm
        out.append({**base, "config": "unit", "detected": True, "delivered": fixed_ok, "eval_mismatches": mm, "repaired": fixed_ok and mm == 0, "iterations": 1})
    else:
        out.append({**base, "config": "unit", "detected": False, "delivered": True, "eval_mismatches": bad_mm, "repaired": None, "iterations": 0})
    # 3 necro detect only
    r = validate(ex, fb, SuiteSpec(seed=1, do_shrink=False))
    det3 = not r["passed"]
    out.append({**base, "config": "necro_detect", "detected": det3, "delivered": not det3, "eval_mismatches": None if det3 else bad_mm,
                "repaired": None, "iterations": 0, "dev_mismatches": r["n_mismatches"]})
    # 4 necro + repair
    prov = provider_from_env() if LIVE else ReplayProvider({"resurrect": [f"```python\n{bad}```"], "repair": [f"ROOT_CAUSE: recorded patch\n```python\n{correct}```"]}, "bench-recorded")
    res = Orchestrator(RunConfig(pid, "bench", n_heldout_random=2000), provider=prov).run()
    rep = res["report"]; its = rep["iterations"]
    delivered = res["outcome"] == "VALIDATED"
    final = ROOT / "data" / "runs" / res["run_id"] / f"impl_{max(0, len(rep['repairs']))}.py"
    mm = eval_impl(ex, final)[0] if final.exists() else None
    out.append({**base, "config": "necro_repair", "detected": its[0]["n_mismatches"] > 0 or not its[0]["passed"] or res["outcome"] == "UNRESOLVED",
                "delivered": delivered, "eval_mismatches": mm if delivered else None,
                "repaired": delivered and bool(rep["repairs"]) and mm == 0, "iterations": len(rep["repairs"]), "outcome": res["outcome"], "run_id": res["run_id"]})
    print(f"  {pid}/{d['id']}: unit={out[1]['detected']} necro={det3} repaired={out[3]['repaired']}", flush=True)
    return out

import os
ONLY = set(filter(None, os.environ.get("EVAL_ONLY", "").split(",")))
OUT = Path(os.environ.get("EVAL_OUT", ROOT / "benchmarks" / "results" / "evaluation.json"))
WORKERS = int(os.environ.get("EVAL_WORKERS", "3"))
jobs = [(pid, d) for pid in ("banking", "inventory") for d in get_program(pid).defects() if not ONLY or d["id"] in ONLY]
t0 = time.time()
with ThreadPoolExecutor(WORKERS) as pool:
    results = [r for rs in pool.map(lambda a: scenario(*a), jobs) for r in rs]
summary = {}
for c in CONFIGS:
    rs = [r for r in results if r["config"] == c["id"]]; n = len(rs)
    det = [r for r in rs if r["detected"]]
    delivered_clean = [r for r in rs if r["delivered"] and r["eval_mismatches"] == 0]
    escaped = [r for r in rs if r["delivered"] and (r["eval_mismatches"] or 0) > 0]
    summary[c["id"]] = {
        "scenarios": n, "detected_rate": round(len(det) / n, 4),
        "escape_rate": round(len(escaped) / n, 4),
        "heldout_pass_rate": round(len(delivered_clean) / n, 4),
        "repair_rate": (round(sum(bool(r["repaired"]) for r in det) / len(det), 4) if det and c["id"] in ("unit", "necro_repair") else None),
        "mean_iterations": round(sum(r["iterations"] for r in rs) / n, 3),
    }
out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "repair_mode": "live-llm" if LIVE else "recorded-patch-replay",
       "eval_seed": EVAL_SEED, "wall_seconds": round(time.time() - t0, 1), "configs": CONFIGS, "results": results, "summary": summary,
       "notes": ["Defect scenarios are catalogued injected defects (modern/<id>/defects.json), one per scenario; they are not spontaneous model failures.",
                 "Repairs are recorded patches unless repair_mode is live-llm: repair_rate measures detection + acceptance of a correct fix, not LLM debugging skill.",
                 "escape_rate: delivered implementations that fail the independent evaluation suite (seed 424242). heldout_pass_rate: delivered implementations passing it; blocked/unrepaired scenarios count as not delivered.",
                 "The evaluation suite is generated by the same generators as NECRO's dev suite but with a different seed; it shares generator blind spots (see known limitations)."]}
OUT.write_text(json.dumps(out, indent=1))
for k, v in summary.items(): print(k, v)
