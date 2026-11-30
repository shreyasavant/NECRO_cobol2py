#!/usr/bin/env python3
"""Regenerate seeded demonstration scenarios from the correct modern module + catalogued defects.

The seeded initial implementation is `correct.py` with the listed defects injected. Recorded repairs
are the same module with one defect fewer. Nothing here is hidden: the scenario is an injected,
documented defect set, not a spontaneous model failure.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from necro.defects import apply_defects  # noqa: E402

DISCLOSURE = ("The initial implementation is the curated correct module with two defects injected by NECRO's defect "
              "catalog. These are NOT spontaneous model failures. Resurrection and Repair responses are recorded "
              "(replayed) so the demo needs no API key; every test, counterexample and validation result is executed "
              "live against the real COBOL binary.")

SCENARIOS = {
    "banking": {
        "defects": ["D01", "D05"],
        "repairs": [
            ("D05", "The fee quantization in _q() uses ROUND_HALF_EVEN. COBOL ROUNDED rounds half away from zero, so exact "
                    "half-cent ties must round up: a premium overdraft of 330.00 gives 330.00 * 0.0025 = 0.825, which COBOL "
                    "stores as 0.83 and ROUND_HALF_EVEN gives 0.82. "
                    "Fix: quantize with ROUND_HALF_UP."),
            (None, "The savings interest tier check uses bal > 10000.00 but the COBOL source (IF IN-BAL >= 10000.00) applies the "
                   "3.25% rate at exactly 10000.00. Fix: use >= so the boundary value belongs to the higher tier."),
        ],
    },
    "inventory": {
        "defects": ["I01", "I03"],
        "repairs": [
            ("I03", "The order total is quantized with ROUND_HALF_EVEN. COBOL COMPUTE ... ROUNDED is half-up, so an "
                    "exact half-cent total such as 1 x 0.05 x 90 / 100 = 0.045 must become 0.05, not 0.04. Fix: quantize with ROUND_HALF_UP."),
            (None, "The 10% volume discount uses qty > 100 but the COBOL EVALUATE tests WS-QTY-ABS >= 100. "
                   "Fix: use >= so exactly 100 units earns the 10% tier."),
        ],
    },
}

for pid, sc in SCENARIOS.items():
    base = ROOT / "modern" / pid
    correct = (base / "correct.py").read_text()
    defs = {d["id"]: d for d in json.loads((base / "defects.json").read_text())["defects"]}
    sd = base / "seeded"
    sd.mkdir(exist_ok=True)
    (sd / "initial.py").write_text(apply_defects(correct, [defs[i] for i in sc["defects"]]))
    repairs = []
    for n, (remaining, cause) in enumerate(sc["repairs"], 1):
        src = apply_defects(correct, [defs[remaining]]) if remaining else correct
        (sd / f"recorded_repair_{n}.py").write_text(src)
        repairs.append({"file": f"seeded/recorded_repair_{n}.py", "root_cause": cause})
    (base / "seeded.json").write_text(json.dumps({
        "label": "SEEDED DEMONSTRATION SCENARIO", "disclosure": DISCLOSURE, "injected_defects": sc["defects"],
        "resurrect": "seeded/initial.py", "repairs": repairs}, indent=1))
    print(f"{pid}: seeded scenario written ({', '.join(sc['defects'])})")
