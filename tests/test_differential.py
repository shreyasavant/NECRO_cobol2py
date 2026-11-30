from decimal import Decimal
from pathlib import Path

import pytest

from necro.defects import write_variant
from necro.programs import get_program
from necro.verification.engine import Executor, SuiteSpec, check_invariants, compare, shrink, validate

QUICK = dict(n_random=200, n_boundary=200, n_sweep=1500, n_relational=400)


def test_compare_is_byte_exact(banking, bex):
    line = banking.analysis.input.encode({"IN-OP": "DEP", "IN-CAT": "S", "IN-BAL": Decimal("10.00"), "IN-AMT": Decimal("5.00"), "IN-DAYS": 0})
    leg = bex.run_legacy([line])
    good = bex.run_modern(banking.correct_impl, [line])
    assert not compare(bex, [line], leg, good, ["t"])
    for field, bad in (("bal", Decimal("15.01")), ("reason", "R01"), ("fee", Decimal("0.01"))):
        m = [{**good[0], field: bad}]
        res = compare(bex, [line], leg, m, ["t"])
        assert res and field in res[0].diff_fields
    unrep = compare(bex, [line], leg, [{**good[0], "bal": Decimal("15.001")}], ["t"])
    assert unrep and unrep[0].category == "representation"


def test_crash_is_mismatch(bex, tmp_path):
    f = tmp_path / "crash.py"
    f.write_text("def process(req):\n    raise ValueError('boom')\n")
    r = validate(bex, f, SuiteSpec(seed=3, do_shrink=False, do_metamorphic=False, **QUICK))
    assert not r["passed"] and r["n_mismatches"] == r["n_cases"] and r["mismatch_categories"] == {"crash": r["n_cases"]}


def test_invariant_violation_fails_suite(banking, bex):
    line = banking.analysis.input.encode({"IN-OP": "WDR", "IN-CAT": "S", "IN-BAL": Decimal("10.00"), "IN-AMT": Decimal("5.00"), "IN-DAYS": 0})
    leg = bex.run_legacy([line])
    bad = [{"status": "OK", "reason": "", "bal": Decimal("-3.00"), "fee": Decimal("0.00"), "interest": Decimal("0.00")}]
    stats, violating = check_invariants(bex, [line], leg, bad)
    assert 0 in violating
    assert {s.id for s in stats if s.violated_modern} >= {"INV04", "INV05", "INV06"}
    assert all(s.violated_legacy == 0 for s in stats)


@pytest.mark.slow
@pytest.mark.parametrize("pid", ["banking", "inventory"])
def test_reference_module_passes_all_checks(pid):
    p = get_program(pid)
    r = validate(Executor(p), p.correct_impl, SuiteSpec())
    assert r["passed"] and r["n_mismatches"] == 0 and r["invariant_coverage"]["violated_by_modern"] == 0
    assert r["invariant_coverage"]["reference_violations"] == 0
    assert r["determinism"] == {**r["determinism"], "legacy": True, "modern": True}


@pytest.mark.parametrize("pid", ["banking", "inventory"])
def test_reference_module_matches_cobol(pid):
    p = get_program(pid)
    r = validate(Executor(p), p.correct_impl, SuiteSpec(do_shrink=False, **QUICK))
    assert r["n_mismatches"] == 0 and r["n_cases"] > 1500


@pytest.mark.slow
@pytest.mark.parametrize("pid", ["banking", "inventory"])
def test_every_catalogued_defect_is_detected(pid, tmp_path):
    p = get_program(pid)
    ex = Executor(p)
    missed = []
    for d in p.defects():
        f = write_variant(p.correct_impl, [d], tmp_path / f"{d['id']}.py")
        if validate(ex, f, SuiteSpec(do_shrink=False))["passed"]:
            missed.append(d["id"])
    assert not missed, f"undetected defects: {missed}"


def test_per_case_counts_consistent(banking, bex, tmp_path):
    d = next(x for x in banking.defects() if x["id"] == "D13")
    f = write_variant(banking.correct_impl, [d], tmp_path / "d13.py")
    r = validate(bex, f, SuiteSpec(seed=5, do_shrink=False, **QUICK))
    assert len(r["per_case"]) == r["n_cases"] == sum(r["suite"]["by_origin"].values())
    assert sum(1 for c in r["per_case"] if c["status"] == 1) == r["n_mismatches"] == sum(c["size"] for c in r["clusters"])


def test_shrink_preserves_failure_signature(banking, bex, tmp_path):
    d = next(x for x in banking.defects() if x["id"] == "D04")
    f = write_variant(banking.correct_impl, [d], tmp_path / "d04.py")
    r = validate(bex, f, SuiteSpec(seed=7, do_shrink=True, max_shrink_clusters=2, **QUICK))
    assert r["counterexamples"]
    for ce in r["counterexamples"]:
        assert ce["final_complexity"] <= ce["original_complexity"]
        again = bex.run_modern(f, [ce["line"]])
        assert compare(bex, [ce["line"]], bex.run_legacy([ce["line"]]), again, ["x"])
