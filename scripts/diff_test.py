#!/usr/bin/env python3
"""Differential regression of every bundled reference modern module against its COBOL oracle."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
from necro.programs import list_programs
from necro.verification.engine import Executor, SuiteSpec, validate
bad = 0
for p in list_programs():
    if not p.correct_impl: continue
    r = validate(Executor(p), p.correct_impl, SuiteSpec(do_shrink=True))
    print(f"{p.id}: {r['n_cases']} cases, {r['n_mismatches']} mismatches, passed={r['passed']}")
    bad += 0 if r["passed"] else 1
sys.exit(1 if bad else 0)
