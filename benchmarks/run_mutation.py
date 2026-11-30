#!/usr/bin/env python3
"""Mutation-test the validation suite. Writes benchmarks/results/mutation_<program>.json."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
from necro.programs import get_program
from necro.verification.mutation import run_mutation
for pid in sys.argv[1:] or ["banking", "inventory"]:
    r = run_mutation(get_program(pid))
    (ROOT / "benchmarks" / "results" / f"mutation_{pid}.json").write_text(json.dumps(r, indent=1))
    s = r["summary"]; b = r["baseline_examples"]
    print(f"{pid}: NECRO killed {s['killed']}/{s['total']} (catalog {s['catalog_killed']}/{s['catalog_total']}, auto {s['auto_killed']}/{s['auto_total']}); example-based baseline killed {b['killed']}/{b['total']}")
