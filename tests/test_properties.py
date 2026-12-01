"""Executable correctness properties from .kiro/specs/*/design.md."""
import ast
import inspect
import json
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from necro.agents.roles import CodeRejected, extract_code, screen_python
from necro.defects import DefectError, apply_defects
from necro.programs import get_program
from necro.verification import engine
from necro.verification.cases import generate, record_strategy
from necro.verification.engine import Executor, SuiteSpec, build_suite, from_wire, to_wire

ROOT = Path(__file__).resolve().parents[1]
PIDS = ["banking", "inventory"]


@pytest.mark.parametrize("pid", PIDS)
def test_invariants_hold_on_cobol_reference(pid):
    p = get_program(pid)
    ex = Executor(p)
    lines = [p.analysis.input.encode(r) for r in generate(p.analysis, 11, 800)]
    lines += [p.analysis.input.encode(r) for r in generate(p.analysis, 12, 800, boundary_only=True)]
    out = ex.run_legacy(lines)
    invs, _ = p.invariants()
    for l, o in zip(lines, out):
        i, ov = ex.in_api(l), ex.out_api(o)
        for iid, desc, applies, holds in invs:
            if applies(i, ov):
                assert holds(i, ov), f"{iid} violated by COBOL on {l!r} -> {o!r}"


@pytest.mark.parametrize("pid", PIDS)
def test_relations_hold_on_cobol(pid):
    p = get_program(pid)
    ex = Executor(p)
    _, mrs = p.invariants()
    lines = [p.analysis.input.encode(r) for r in generate(p.analysis, 21, 600, boundary_only=True)]
    inv = {v: k for k, v in ex.in_keys.items()}
    for mid, desc, applies, derive, rel in mrs:
        n = 0
        for l in lines:
            i = ex.in_api(l)
            if applies(i):
                l2 = p.analysis.input.encode({inv[k]: v for k, v in derive(i).items()})
                a, b = ex.run_legacy([l, l2])
                assert rel(ex.out_api(a), ex.out_api(b)), f"{mid} violated by COBOL: {l} {l2}"
                n += 1
        assert n > 0, f"{mid} never applicable"


@pytest.mark.parametrize("pid", PIDS)
def test_defects_apply_exactly_once(pid):
    p = get_program(pid)
    src = p.correct_impl.read_text()
    for d in p.defects():
        assert apply_defects(src, [d]) != src
        ast.parse(apply_defects(src, [d]))
    with pytest.raises(DefectError):
        apply_defects(src, [{"id": "X", "find": "no such text", "replace": "y"}])


def test_extract_code_longest_block():
    t = "```python\nx=1\n```\ntext\n```python\nprint('longer block')\ny=2\n```"
    assert "longer block" in extract_code(t)
    with pytest.raises(CodeRejected):
        extract_code("no code here")


def test_kiro_agent_denies_legacy_writes():
    cfg = json.loads((ROOT / ".kiro" / "agents" / "necro.json").read_text())
    blob = json.dumps(cfg)
    assert "legacy" in blob and ("deniedPaths" in blob or "deny" in blob.lower())


@pytest.mark.parametrize("pid", PIDS)
def test_reference_modules_use_decimal_only(pid):
    tree = ast.parse(get_program(pid).correct_impl.read_text())
    for n in ast.walk(tree):
        assert not (isinstance(n, ast.Constant) and isinstance(n.value, float))
        assert not (isinstance(n, ast.Name) and n.id == "float")


@pytest.mark.parametrize("src", [
    "import os\ndef process(r): return {}",
    "import subprocess\ndef process(r): return {}",
    "def process(r):\n    return open('/etc/passwd').read()",
    "def process(r):\n    return eval('1')",
    "def process(r):\n    return r.__class__",
    "def process(r):\n    return getattr(r, 'x')",
    "x = 1",
    "def process(r:\n",
])
def test_screening_rejects_forbidden_constructs(src):
    with pytest.raises(CodeRejected):
        screen_python(src)


def test_screening_accepts_reference(banking):
    screen_python(banking.correct_impl.read_text())


@pytest.mark.parametrize("pid", PIDS)
def test_suite_generation_is_seed_deterministic(pid):
    p = get_program(pid)
    ex = Executor(p)
    spec = SuiteSpec(seed=9, n_random=100, n_boundary=100, n_sweep=300, n_relational=100)
    a, b = build_suite(ex, spec), build_suite(ex, spec)
    assert a == b
    assert build_suite(ex, SuiteSpec(seed=10, n_random=100, n_boundary=100, n_sweep=300, n_relational=100)) != a


def test_suite_independent_of_implementation():
    assert "impl" not in inspect.signature(build_suite).parameters
    assert "impl" not in inspect.signature(engine.generate).parameters


def test_tester_does_not_read_modern_source():
    src = Path(engine.__file__).read_text()
    assert "import ast" not in src and "impl.read_text" not in src
    from necro.agents import roles
    body = inspect.getsource(roles.AdversarialTesting)
    assert "read_text" not in body and "ast." not in body


@settings(max_examples=60, deadline=None, database=None, suppress_health_check=list(HealthCheck))
@given(st.data())
def test_property_modern_equals_cobol_in_process(data, ):
    """Hypothesis-native differential property: in-process reference module vs real COBOL (per example)."""
    import importlib.util
    p = get_program("banking")
    ex = _EX
    rec = data.draw(record_strategy(p.analysis.input, p.analysis, False))
    line = p.analysis.input.encode(rec)
    leg = ex.out_api(ex.run_legacy([line])[0])
    out = _MOD.process(ex.in_api(line))
    mline, err = ex.encode_modern(out)
    assert err is None and ex.out_api(mline) == leg


def _load():
    import importlib.util
    p = get_program("banking")
    spec = importlib.util.spec_from_file_location("ref_mod", p.correct_impl)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return Executor(p), m


_EX, _MOD = _load()


def test_wire_roundtrip():
    d = {"a": Decimal("1.50"), "b": "x"}
    assert from_wire(to_wire(d)) == {"a": Decimal("1.50"), "b": "x"}


def test_suite_generation_thread_safe():
    """Regression: concurrent suite builds must equal the serial build (Hypothesis is not thread-safe)."""
    from concurrent.futures import ThreadPoolExecutor
    p = get_program("inventory")
    ex = Executor(p)
    spec = SuiteSpec(seed=1, n_random=600, n_boundary=200, n_sweep=300, n_relational=100)
    ref = build_suite(ex, spec)
    with ThreadPoolExecutor(4) as pool:
        outs = list(pool.map(lambda s: build_suite(ex, SuiteSpec(seed=s, n_random=600, n_boundary=200, n_sweep=300, n_relational=100)),
                             [1, 2, 1, 3, 1, 4]))
    assert outs[0] == ref and outs[2] == ref and outs[4] == ref


def test_suite_independent_of_import_context():
    """Regression: the seeded suite must not depend on which modules are loaded (Hypothesis local constants)."""
    import subprocess, sys
    code = ("{imp}\nimport hashlib\nfrom necro.programs import get_program\nfrom necro.verification.engine import Executor, SuiteSpec, build_suite\n"
            "p=get_program('inventory'); l,_=build_suite(Executor(p), SuiteSpec(seed=1, n_random=800, n_sweep=200, n_relational=100, n_boundary=200))\n"
            "print(hashlib.sha256(''.join(l).encode()).hexdigest())")
    outs = {subprocess.run([sys.executable, "-c", code.format(imp=imp)], capture_output=True, text=True,
                           cwd=str(ROOT / "backend")).stdout.strip()
            for imp in ("", "import necro.orchestrator", "import necro.api.app")}
    assert len(outs) == 1 and len(next(iter(outs))) == 64, outs


def test_suite_stable_after_unrelated_hypothesis_use():
    """Regression: Hypothesis's CONSTANTS_CACHE must not leak local constants into NECRO suites."""
    from hypothesis import given, settings, strategies as st2
    p = get_program("inventory")
    ex = Executor(p)
    spec = SuiteSpec(seed=1, n_random=600, n_boundary=200, n_sweep=300, n_relational=100)
    before = build_suite(ex, spec)

    @settings(max_examples=200, database=None)
    @given(st2.integers(), st2.text(), st2.decimals(allow_nan=False))
    def other(a, b, c):
        pass
    other()
    assert build_suite(ex, spec) == before


def test_suite_cache_is_exact(tmp_path, monkeypatch):
    """A cached suite must be byte-identical to fresh generation, and the key must change with any parameter."""
    from necro.verification import engine
    p = get_program("banking")
    ex = Executor(p)
    spec = SuiteSpec(seed=5, n_random=300, n_boundary=100, n_sweep=300, n_relational=100)
    engine._SUITE_MEMO.clear()
    fresh = build_suite(ex, spec)
    monkeypatch.setenv("NECRO_SUITE_CACHE", str(tmp_path))
    engine._SUITE_MEMO.clear()
    assert build_suite(ex, spec) == fresh and len(list(tmp_path.glob("*.json"))) == 1
    engine._SUITE_MEMO.clear()
    assert build_suite(ex, spec) == fresh            # served from the file
    assert engine.suite_key(ex, spec) != engine.suite_key(ex, SuiteSpec(seed=6, n_random=300, n_boundary=100, n_sweep=300, n_relational=100))
    assert engine.suite_key(ex, spec) != engine.suite_key(ex, SuiteSpec(seed=5, n_random=301, n_boundary=100, n_sweep=300, n_relational=100))
    with_reg = build_suite(ex, SuiteSpec(seed=5, n_random=300, n_boundary=100, n_sweep=300, n_relational=100, regression=["X" * 30]))
    assert with_reg[0][-1] == "X" * 30 and with_reg[1][-1] == "regression"
    engine._SUITE_MEMO.clear()
