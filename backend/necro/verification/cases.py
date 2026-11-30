"""Test-case generation derived from the COBOL source analysis.

Generation is independent of any modern implementation: it sees only the legacy program's
record layouts and the literals appearing in its rules (boundary-value analysis).
Hypothesis supplies the strategies; `@seed` makes every suite reproducible.
"""
from __future__ import annotations

import random
import threading
from decimal import Decimal
from typing import Any

from hypothesis import HealthCheck, Phase, given, seed as hyp_seed, settings
from hypothesis import strategies as st

from necro.analysis.cobol import Field, Layout, ProgramAnalysis, RawText

# Hypothesis is not thread-safe: concurrent @given runs perturb each other's seeded generation.
# All generation is serialized so a seed always yields the same suite (found by the evaluation harness).
_HYPOTHESIS_LOCK = threading.Lock()


def _isolated_constants():
    """Hypothesis >= 6.131 biases generation with literals mined from every *loaded local module*
    (hypothesis.internal.conjecture.providers._get_local_constants). That makes a seeded suite depend on
    which modules happen to be imported. NECRO pins that pool to empty during generation so a seed
    alone determines the suite. Internal API: if it moves, tests/test_properties.py::
    test_suite_independent_of_import_context fails loudly."""
    import contextlib

    try:
        from hypothesis.internal.conjecture import providers as _prov
    except ImportError:  # pragma: no cover
        return contextlib.nullcontext()
    if not hasattr(_prov, "_get_local_constants"):
        return contextlib.nullcontext()

    @contextlib.contextmanager
    def cm():
        orig = _prov._get_local_constants
        orig_cache = getattr(_prov, "CONSTANTS_CACHE", None)
        empty = _prov.Constants()
        _prov._get_local_constants = lambda: empty
        if orig_cache is not None:
            # the per-choice-type cache may already hold local constants from earlier Hypothesis use
            _prov.CONSTANTS_CACHE = type(orig_cache)(1024)
        try:
            yield
        finally:
            _prov._get_local_constants = orig
            if orig_cache is not None:
                _prov.CONSTANTS_CACHE = orig_cache
    return cm()

INVALID_NUMERIC = ["ABC", "   ", "1.5", "+-1", "99X"]


def numeric_pool(f: Field, literals: list[Decimal]) -> list[Decimal]:
    """Boundary values for a numeric field: each literal L contributes L-u, L, L+u; plus range edges."""
    u, mx = f.unit, f.max_value
    lo = -mx if f.signed else Decimal(0)
    pool: set[Decimal] = {Decimal(0), u, mx, mx - u, mx / 2 // u * u}
    if f.signed:
        pool |= {-u, -mx, -mx + u}
    for lit in literals:
        for sgn in (1, -1) if f.signed else (1,):
            for d in (-u, Decimal(0), u):
                v = sgn * lit + d
                if lo <= v <= mx:
                    q = v.quantize(u)
                    if q == v:
                        pool.add(v)
    return sorted(pool)


def alnum_pool(f: Field, analysis: ProgramAnalysis) -> list[str]:
    vals: set[str] = set(f.conditions)
    for r in analysis.rules:
        if f.name in r.fields and r.kind in ("condition", "when"):
            for lit in r.literals:
                if lit.replace(".", "").replace("-", "").isdigit():
                    continue
                if len(lit) <= f.length:
                    vals.add(lit)
    valid = sorted(vals)
    invalid = ["", "?", "x" * f.length, "Z" * f.length]
    for v in valid:
        invalid.append(v.lower())
        if len(v) > 1:
            invalid.append(v[:-1])
    return valid + [i for i in dict.fromkeys(invalid) if i not in vals]


def field_strategy(f: Field, analysis: ProgramAnalysis, boundary_only: bool):
    if f.kind == "alnum":
        pool = alnum_pool(f, analysis)
        valid = [p for p in pool if p in set(f.conditions) | {l for r in analysis.rules if f.name in r.fields for l in r.literals}]
        if boundary_only:
            vs = st.sampled_from(valid) if valid else st.sampled_from(pool)
            return st.one_of(vs, vs, st.sampled_from(pool))
        if not valid:
            return st.sampled_from(pool)
        return st.one_of(st.sampled_from(valid).map(str), st.sampled_from(pool))
    lits = sorted({Decimal(x) for x in analysis.to_json()["numeric_literals"]})
    pool = numeric_pool(f, lits)
    bpool = st.sampled_from(pool)
    ties = tie_values(f, analysis) + half_grid(f)
    if ties:
        bpool = st.one_of(bpool, st.sampled_from(ties))
    if boundary_only:
        return bpool
    scale, digits = f.scale, f.digits
    sign = st.sampled_from([1, -1]) if f.signed else st.just(1)

    def mk(e: int, whole: bool, s: int) -> st.SearchStrategy[Decimal]:
        cap = 10 ** min(e, digits) - 1
        base = st.integers(0, max(cap, 0)).map(lambda n: Decimal(n).scaleb(-scale) * s)
        if whole and scale:
            base = st.integers(0, max(cap // 10 ** scale, 0)).map(lambda n: Decimal(n) * s)
        return base

    magnitude = st.builds(mk, st.integers(1, digits), st.booleans(), sign).flatmap(lambda x: x)
    bad = st.sampled_from(INVALID_NUMERIC).map(RawText)
    # ~25% boundary values, ~65% magnitude-diverse values, ~10% non-numeric bytes
    return st.one_of(bpool, bpool, magnitude, magnitude, magnitude, magnitude, magnitude, magnitude, magnitude, bad)


def record_strategy(layout: Layout, analysis: ProgramAnalysis, boundary_only: bool):
    return st.fixed_dictionaries({f.name: field_strategy(f, analysis, boundary_only) for f in layout.fields})


def generate(analysis: ProgramAnalysis, seed: int, n: int, boundary_only: bool = False) -> list[dict[str, Any]]:
    """Deterministically generate n distinct records using Hypothesis seeded with `seed`."""
    strat = record_strategy(analysis.input, analysis, boundary_only)
    seen: dict[str, dict[str, Any]] = {}

    @hyp_seed(seed)
    @settings(max_examples=n * 3, database=None, deadline=None, phases=[Phase.generate],
              suppress_health_check=list(HealthCheck))
    @given(strat)
    def collect(rec: dict[str, Any]) -> None:
        line = analysis.input.encode(rec)
        if line not in seen and len(seen) < n:
            seen[line] = rec

    with _HYPOTHESIS_LOCK, _isolated_constants():
        collect()
    return list(seen.values())


def rounding_fractions(analysis: ProgramAnalysis) -> list[Decimal]:
    """Fractional literals (0<L<1) used inside ROUNDED COMPUTE statements."""
    out: set[Decimal] = set()
    for r in analysis.rules:
        if r.kind == "compute" and "ROUNDED" in r.text.upper():
            for lit in r.literals:
                try:
                    d = Decimal(lit)
                except Exception:  # noqa: BLE001
                    continue
                if 0 < d < 1:
                    out.add(d)
    return sorted(out)


def half_grid(f: Field) -> list[Decimal]:
    """Generic rounding-sensitive values for scaled fields: small magnitudes ending in .05/.25/.45/.50/.75/.95.
    Products and quotients of such values land exactly on half-unit ties far more often than random values,
    which exposes ROUNDED-vs-truncation/half-even differences in multi-variable COMPUTE statements."""
    if f.kind != "numeric" or f.scale < 2:
        return []
    out = []
    for whole in (0, 1, 2, 3, 7, 12, 19, 99):
        for frac in ("05", "25", "45", "50", "75", "95"):
            v = Decimal(f"{whole}.{frac}")
            if v <= f.max_value:
                out.append(v.quantize(f.unit))
    return out


def tie_values(f: Field, analysis: ProgramAnalysis) -> list[Decimal]:
    """Values v on the field grid for which v*L lies exactly halfway between two representable
    results (rounding ties), for each ROUNDED fractional literal L. These expose half-up vs
    half-even / truncation differences that random inputs almost never hit."""
    if f.kind != "numeric":
        return []
    vals: set[Decimal] = set()
    for lit in rounding_fractions(analysis):
        for mult in (1, 10, 100, 1000):
            for k in range(0, 12):
                v = (Decimal(2 * k + 1) * mult * f.unit) / (2 * lit)
                if v == v.quantize(f.unit) and 0 < v <= f.max_value:
                    vals.add(v.quantize(f.unit))
    return sorted(vals)


def _valid_alnum(f: Field, analysis: ProgramAnalysis) -> list[str]:
    vs = set(f.conditions)
    for r in analysis.rules:
        if f.name in r.fields and r.kind in ("condition", "when"):
            vs |= {l for l in r.literals if len(l) <= f.length and not l.replace(".", "").replace("-", "").isdigit()}
    return sorted(vs)


def sweep_cases(analysis: ProgramAnalysis, seed: int, limit: int, reps: int = 3) -> list[dict[str, Any]]:
    """Systematic sweeps. For every combination of valid selector values (e.g. operation x category)
    and every numeric field, vary that field over its full boundary+tie pool while the remaining
    numeric fields are drawn from their boundary pools. Seeded and deterministic."""
    import itertools
    rng = random.Random(seed)
    lits = sorted({Decimal(x) for x in analysis.to_json()["numeric_literals"]})
    sel = [f for f in analysis.input.fields if f.kind == "alnum" and _valid_alnum(f, analysis)]
    nums = [f for f in analysis.input.fields if f.kind == "numeric"]
    pools = {f.name: numeric_pool(f, lits) for f in nums}
    sweep_pools = {f.name: sorted(set(pools[f.name]) | set(tie_values(f, analysis)) | set(half_grid(f))) for f in nums}
    combos = list(itertools.product(*[_valid_alnum(f, analysis) for f in sel])) or [()]
    out: list[dict[str, Any]] = []
    for combo in combos[:64]:
        sels = {f.name: v for f, v in zip(sel, combo)}
        for f in nums:
            for _ in range(reps):
                base: dict[str, Any] = dict(sels)
                for g in nums:
                    base[g.name] = rng.choice(pools[g.name])
                for f2 in analysis.input.fields:
                    base.setdefault(f2.name, "")
                for v in sweep_pools[f.name]:
                    r = dict(base)
                    r[f.name] = v
                    out.append(r)
    rng.shuffle(out)
    return out[:limit]


def relational_cases(analysis: ProgramAnalysis, seed: int, limit: int) -> list[dict[str, Any]]:
    """Make the difference of two numeric fields land on (or one unit around) a literal threshold,
    optionally shifted by a small constant used in the program (e.g. a flat fee). This reaches
    limits such as `balance - amount < floor` that independent random values hit only by luck."""
    import itertools
    rng = random.Random(seed)
    lits = sorted({Decimal(x) for x in analysis.to_json()["numeric_literals"]})
    sel = [f for f in analysis.input.fields if f.kind == "alnum" and _valid_alnum(f, analysis)]
    all_nums = [f for f in analysis.input.fields if f.kind == "numeric"]
    nums = [f for f in all_nums if f.scale > 0] if sum(f.scale > 0 for f in all_nums) >= 2 else all_nums
    if len(nums) < 2:
        return []
    shifts = {Decimal(0)} | {s * l for l in lits if 0 < l <= 100 and l == l.quantize(nums[0].unit) for s in (1, -1)}
    targets = sorted({sgn * l for l in lits for sgn in (1, -1) if abs(l) >= nums[0].unit})
    pools = {f.name: numeric_pool(f, lits) for f in analysis.input.fields if f.kind == "numeric"}
    out = []
    combos = list(itertools.product(*[_valid_alnum(f, analysis) for f in sel])) or [()]
    perms = list(itertools.permutations(nums, 2))
    attempts = 0
    while len(out) < limit and attempts < limit * 40:
        attempts += 1
        a, b = rng.choice(perms)
        combo = rng.choice(combos[:64])
        t = rng.choice(targets)
        c = rng.choice(sorted(shifts))
        d = rng.choice([-a.unit, Decimal(0), a.unit])
        av = rng.choice(pools[a.name])
        bv = av - (t + c + d)  # a - b == t + c + d
        lo = -b.max_value if b.signed else Decimal(0)
        if not (lo <= bv <= b.max_value) or bv != bv.quantize(b.unit):
            continue
        r: dict[str, Any] = {f.name: v for f, v in zip(sel, combo)}
        for g in analysis.input.fields:
            if g.name not in r:
                r[g.name] = rng.choice(pools[g.name]) if g.kind == "numeric" else ""
        r[a.name], r[b.name] = av, bv
        # every third case: a three-field relation a == b + c + t (e.g. on-hand == reserved + quantity)
        others = [g for g in all_nums if g.name not in (a.name, b.name) and g.scale == a.scale == b.scale]
        if others and attempts % 3 == 0:
            cf = rng.choice(others)
            cv = rng.choice(pools[cf.name])
            av3 = bv + cv + t + d
            if (-a.max_value if a.signed else Decimal(0)) <= av3 <= a.max_value and (cv >= 0 or cf.signed):
                r[cf.name], r[a.name] = cv, av3
        out.append(r)
    rng.shuffle(out)
    return out[:limit]
