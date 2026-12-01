"""Differential verification engine.

The legacy COBOL binary is the executable oracle. A modern implementation is correct *on a test
set* only if, for every record, its output encodes to exactly the same fixed-width bytes as the
COBOL output. Everything here is deterministic given seeds. No LLM is involved.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from necro.analysis.cobol import Layout, RawText
from necro.programs import Program
from necro.sandbox.runner import CompiledProgram, ExecRecord, SandboxError, get_sandbox
from necro.verification.cases import alnum_pool, generate, numeric_pool, relational_cases, sweep_cases

Json = dict[str, Any]


def jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, RawText):
        return {"raw": str(v)}
    return v


def to_wire(d: dict[str, Any]) -> dict[str, Any]:
    return {k: ({"__d": str(v)} if isinstance(v, Decimal) else str(v)) for k, v in d.items()}


def from_wire(d: dict[str, Any]) -> dict[str, Any]:
    return {k: (Decimal(v["__d"]) if isinstance(v, dict) and "__d" in v else v) for k, v in d.items()}


class JobTimeout(RuntimeError):
    """The job's wall-clock deadline passed. Reported as an explicit timeout, never as a result."""


LEGACY_CACHE_MAX = 250_000


class Executor:
    """Binds a program to a sandbox; caches the (deterministic) legacy outputs by input line.
    `deadline` (time.monotonic() value) bounds every sandbox call made through this executor."""

    _legacy_cache: dict[tuple[str, str], str] = {}
    deadline: float | None = None

    def timeout(self, default: float = 30.0) -> float:
        if self.deadline is None:
            return default
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise JobTimeout("job wall-clock budget exhausted")
        return max(0.5, min(default, left))

    def __init__(self, program: Program, sandbox_mode: str | None = None) -> None:
        self.program = program
        self.sandbox = get_sandbox(sandbox_mode)
        self.analysis = program.analysis
        self.in_keys, self.out_keys = program.field_keys()
        self.records: list[ExecRecord] = []
        self._compiled: CompiledProgram | None = None
        self.legacy_runs = 0

    @property
    def compiled(self) -> CompiledProgram:
        if self._compiled is None:
            self._compiled = self.sandbox.compile_cobol(self.program.cobol_path)
            if self._compiled.record:
                self.records.append(self._compiled.record)
        return self._compiled

    def in_api(self, line: str) -> Json:
        d = self.analysis.input.decode(line)
        return {self.in_keys[k]: v for k, v in d.items()}

    def out_api(self, line: str) -> Json:
        d = self.analysis.output.decode(line)
        return {self.out_keys[k]: v for k, v in d.items()}

    def run_legacy(self, lines: list[str]) -> list[str]:
        key = self.compiled.source_sha256
        fresh: dict[str, str] = {}
        missing = [l for l in dict.fromkeys(lines) if (key, l) not in self._legacy_cache]
        if missing:
            for chunk_start in range(0, len(missing), 20000):
                chunk = missing[chunk_start: chunk_start + 20000]
                if len(self._legacy_cache) > LEGACY_CACHE_MAX:
                    self._legacy_cache.clear()  # bounded memory; entries are recomputable
                res = self.sandbox.run_cobol(self.compiled, chunk, self.timeout())
                self.records.append(res.record)
                self.legacy_runs += 1
                if res.record.timed_out and self.deadline is not None and time.monotonic() >= self.deadline - 0.5:
                    raise JobTimeout("legacy execution hit the job deadline")
                if res.record.timed_out or res.record.returncode not in (0, None) or len(res.lines) != len(chunk):
                    raise SandboxError(
                        f"legacy execution failed: rc={res.record.returncode} timeout={res.record.timed_out} "
                        f"got {len(res.lines)}/{len(chunk)} lines; stderr={res.record.stderr[:300]}")
                fresh.update(zip(chunk, res.lines))
                for l, o in zip(chunk, res.lines):
                    self._legacy_cache[(key, l)] = o
        return [self._legacy_cache.get((key, l)) or fresh[l] for l in lines]

    def run_modern(self, impl: Path, lines: list[str]) -> list[Json]:
        """Returns per-line dict with API keys, or {'__error__': ...}. Raises SandboxError on harness failure."""
        reqs = [to_wire(self.in_api(l)) for l in lines]
        res = self.sandbox.run_python(impl, reqs, self.timeout())
        self.records.append(res.record)
        if res.record.timed_out and self.deadline is not None and time.monotonic() >= self.deadline - 0.5:
            raise JobTimeout("modern execution hit the job deadline")
        if res.lines and res.lines[0].startswith('{"__fatal__"'):
            msg = json.loads(res.lines[0])["__fatal__"]
            return [{"__error__": f"module load failed: {msg}"} for _ in lines]
        if res.record.timed_out:
            return [{"__error__": "timeout"} for _ in lines]
        out: list[Json] = []
        for i in range(len(lines)):
            if i < len(res.lines):
                try:
                    out.append(from_wire(json.loads(res.lines[i])))
                except json.JSONDecodeError:
                    out.append({"__error__": f"non-JSON output: {res.lines[i][:80]}"})
            else:
                out.append({"__error__": f"no output (rc={res.record.returncode}): {res.record.stderr[-200:]}"})
        return out

    def encode_modern(self, out: Json) -> tuple[str | None, str | None]:
        """Encode a modern result to the OUT-REC byte format. Returns (line, error)."""
        if "__error__" in out:
            return None, out["__error__"]
        vals = {}
        try:
            for cname, key in self.out_keys.items():
                if key not in out:
                    return None, f"missing output field '{key}'"
                vals[cname] = out[key]
            return self.analysis.output.encode(vals), None
        except (ValueError, ArithmeticError, TypeError) as e:
            return None, f"unrepresentable output: {e}"


# ---------------------------------------------------------------- comparison

@dataclass
class Mismatch:
    index: int
    line: str
    input: Json
    legacy_line: str
    legacy: Json
    modern: Json
    modern_line: str | None
    error: str | None
    diff_fields: list[str]
    category: str
    origin: str = ""

    @property
    def signature(self) -> tuple:
        return (self.category, tuple(sorted(self.diff_fields)), self.legacy.get("status"), self.legacy.get("reason"),
                self.modern.get("status") if not self.error else "ERR",
                self.modern.get("reason") if not self.error else "ERR",
                self.input.get("op"), self.input.get("cat"))

    def to_json(self) -> Json:
        return {"index": self.index, "line": self.line, "input": jsonable_dict(self.input),
                "legacy_line": self.legacy_line, "legacy": jsonable_dict(self.legacy),
                "modern": jsonable_dict(self.modern), "modern_line": self.modern_line, "error": self.error,
                "diff_fields": self.diff_fields, "category": self.category, "origin": self.origin}


def jsonable_dict(d: Json) -> Json:
    return {k: jsonable(v) for k, v in d.items()}


def classify(legacy: Json, modern: Json, error: str | None, diff: list[str]) -> str:
    if error:
        return "crash" if error.split(":")[0] in ("TypeError", "KeyError", "ValueError", "InvalidOperation",
                                                 "AttributeError", "ZeroDivisionError", "timeout") or "module load" in error \
            else "representation"
    if "status" in diff or "reason" in diff:
        return "decision"  # accept/reject or reason differs
    nums = [k for k in diff if isinstance(legacy.get(k), Decimal)]
    if nums and all(abs(legacy[k] - modern[k]) <= Decimal("0.01") for k in nums):
        return "rounding"
    return "numeric"


def compare(ex: Executor, lines: list[str], legacy_lines: list[str], modern: list[Json], origins: list[str]) -> list[Mismatch]:
    res = []
    for i, (l, ll, m) in enumerate(zip(lines, legacy_lines, modern)):
        mline, err = ex.encode_modern(m)
        if mline == ll:
            continue
        legacy = ex.out_api(ll)
        inp = ex.in_api(l)
        if mline is not None:
            mdec = ex.out_api(mline)
            diff = [k for k in legacy if legacy[k] != mdec.get(k)]
        else:
            mdec, diff = ({k: v for k, v in m.items() if not k.startswith("__")}, ["<error>"])
        res.append(Mismatch(i, l, inp, ll, legacy, mdec, mline, err, diff, classify(legacy, mdec, err, diff), origins[i]))
    return res


# ---------------------------------------------------------------- invariants

@dataclass
class InvStat:
    id: str
    description: str
    applicable_legacy: int = 0
    violated_legacy: int = 0
    applicable_modern: int = 0
    violated_modern: int = 0
    example: Json | None = None

    def to_json(self) -> Json:
        return self.__dict__.copy()


def check_invariants(ex: Executor, lines: list[str], legacy_lines: list[str], modern: list[Json]) -> tuple[list[InvStat], set[int]]:
    invs, _ = ex.program.invariants()
    stats = [InvStat(i[0], i[1]) for i in invs]
    violating: set[int] = set()
    for idx, (l, ll, m) in enumerate(zip(lines, legacy_lines, modern)):
        inp = ex.in_api(l)
        leg = ex.out_api(ll)
        mline, err = ex.encode_modern(m)
        mod = ex.out_api(mline) if mline else None
        for st, (iid, _d, applies, holds) in zip(stats, invs):
            for who, out in (("legacy", leg), ("modern", mod)):
                if out is None:
                    continue
                try:
                    if not applies(inp, out):
                        continue
                    ok = bool(holds(inp, out))
                except Exception:  # noqa: BLE001 - an invariant that cannot be evaluated is a violation
                    ok = False
                setattr(st, f"applicable_{who}", getattr(st, f"applicable_{who}") + 1)
                if not ok:
                    setattr(st, f"violated_{who}", getattr(st, f"violated_{who}") + 1)
                    if who == "modern":
                        violating.add(idx)
                        if st.example is None:
                            st.example = {"input": jsonable_dict(inp), "output": jsonable_dict(out)}
    return stats, violating


def run_metamorphic(ex: Executor, impl: Path, base_lines: list[str], cap: int = 300) -> list[Json]:
    _, mrs = ex.program.invariants()
    results = []
    for mid, desc, applies, derive, relation in mrs:
        pairs = []
        for l in base_lines:
            inp = ex.in_api(l)
            try:
                if applies(inp):
                    d2 = derive(inp)
                    # back to COBOL field names for encoding
                    inv = {v: k for k, v in ex.in_keys.items()}
                    line2 = ex.analysis.input.encode({inv[k]: v for k, v in d2.items()})
                    pairs.append((l, line2))
            except Exception:  # noqa: BLE001
                continue
            if len(pairs) >= cap:
                break
        if not pairs:
            results.append({"id": mid, "description": desc, "applicable": 0, "violations_modern": 0,
                            "violations_legacy": 0, "example": None})
            continue
        all_lines = [x for p in pairs for x in p]
        leg = ex.run_legacy(all_lines)
        mod = ex.run_modern(impl, all_lines)
        vm = vl = 0
        example = None
        for k, (a, b) in enumerate(pairs):
            lo = [ex.out_api(leg[2 * k]), ex.out_api(leg[2 * k + 1])]
            ma, mb = ex.encode_modern(mod[2 * k])[0], ex.encode_modern(mod[2 * k + 1])[0]
            if not relation(lo[0], lo[1]):
                vl += 1
            if ma is None or mb is None or not relation(ex.out_api(ma), ex.out_api(mb)):
                vm += 1
                if example is None:
                    example = {"a": a, "b": b}
        results.append({"id": mid, "description": desc, "applicable": len(pairs), "violations_modern": vm,
                        "violations_legacy": vl, "example": example})
    return results


# ---------------------------------------------------------------- shrinking

def _complexity(ex: Executor, rec: dict[str, Any], pools: dict[str, list[Any]]) -> int:
    score = 0
    for f in ex.analysis.input.fields:
        v = rec[f.name]
        if f.kind == "numeric":
            score += 100 if isinstance(v, RawText) else len(str(abs(int(Decimal(v).scaleb(f.scale))))) * 3 + (1 if Decimal(v) < 0 else 0)
        else:
            sv = str(v)
            score += (pools[f.name].index(sv) + 1) if sv in pools[f.name] else 50
    return score


def _candidates(ex: Executor, rec: dict[str, Any], pools: dict[str, list[Any]]) -> list[dict[str, Any]]:
    out = []
    for f in ex.analysis.input.fields:
        v = rec[f.name]
        alts: list[Any] = []
        if f.kind == "numeric":
            if isinstance(v, RawText):
                alts = [Decimal(0)]
            else:
                d = Decimal(v)
                alts = [Decimal(0), f.unit, d.copy_abs(), (d / 2).quantize(f.unit), (d // 1), (d / 10).quantize(f.unit),
                        d - f.unit if d > 0 else d + f.unit]
                alts += [p for p in pools[f.name] if abs(p) < abs(d)]
                alts += [p for p in pools[f.name] if abs(p) == abs(d) and p >= 0 and d < 0]
                # round d towards the nearest boundary values (keeps counterexamples on meaningful edges)
                alts += [p for p in pools[f.name] if abs(p - d) <= f.unit * 3]
        else:
            alts = list(pools[f.name])[:6]
        for a in dict.fromkeys(alts):
            if a == v:
                continue
            try:
                ex.analysis.input.encode({**rec, f.name: a})
            except ValueError:
                continue
            out.append({**rec, f.name: a})
    return out


def shrink(ex: Executor, impl: Path, mm: Mismatch, max_rounds: int = 60) -> Json:
    """Greedy field-wise minimization. A candidate is accepted only if it fails with the same
    signature and has strictly lower complexity. Each round is evaluated as one batch."""
    inv_in = {v: k for k, v in ex.in_keys.items()}
    rec = {inv_in[k]: v for k, v in mm.input.items()}
    lits = sorted({Decimal(x) for x in ex.analysis.to_json()["numeric_literals"]})
    pools = {f.name: (numeric_pool(f, lits) if f.kind == "numeric" else alnum_pool(f, ex.analysis))
             for f in ex.analysis.input.fields}
    cur, cur_c, steps, runs = rec, _complexity(ex, rec, pools), 0, 0
    sig = mm.signature
    for _ in range(max_rounds):
        if ex.deadline is not None and time.monotonic() >= ex.deadline:
            raise JobTimeout("shrinking hit the job deadline")
        cands = [c for c in _candidates(ex, cur, pools) if _complexity(ex, c, pools) < cur_c]
        if not cands:
            break
        lines = [ex.analysis.input.encode(c) for c in cands]
        leg = ex.run_legacy(lines)
        mod = ex.run_modern(impl, lines)
        runs += len(lines)
        fails = compare(ex, lines, leg, mod, [""] * len(lines))
        best = None
        for f in fails:
            if f.signature == sig:
                c = cands[f.index]
                cc = _complexity(ex, c, pools)
                if best is None or cc < best[1]:
                    best = (c, cc, f)
        if not best:
            break
        cur, cur_c = best[0], best[1]
        steps += 1
    line = ex.analysis.input.encode(cur)
    final = compare(ex, [line], ex.run_legacy([line]), ex.run_modern(impl, [line]), ["shrunk"])
    assert final, "shrunk input must still fail"
    out = final[0].to_json()
    out.update({"original_line": mm.line, "shrink_steps": steps, "shrink_candidates_run": runs,
                "original_complexity": _complexity(ex, rec, pools), "final_complexity": cur_c})
    return out


def cluster(mismatches: list[Mismatch]) -> list[list[Mismatch]]:
    groups: dict[tuple, list[Mismatch]] = defaultdict(list)
    for m in mismatches:
        groups[m.signature].append(m)
    return sorted(groups.values(), key=lambda g: -len(g))


# ---------------------------------------------------------------- validation

@dataclass
class SuiteSpec:
    seed: int = 1
    n_random: int = 1500
    n_boundary: int = 800
    n_sweep: int = 8000
    n_relational: int = 4000
    n_metamorphic_base: int = 300
    regression: list[str] = field(default_factory=list)
    extra_lines: list[tuple[str, str]] = field(default_factory=list)  # (line, origin)
    max_shrink_clusters: int = 6
    do_shrink: bool = True
    do_metamorphic: bool = True


_SUITE_MEMO: dict[str, tuple[list[str], list[str]]] = {}
_SUITE_MEMO_MAX = 64


def suite_key(ex: Executor, spec: SuiteSpec) -> str:
    """Content key of the generated part of a suite: COBOL source hash, every generation parameter and the
    Hypothesis version. Same key => byte-identical generated cases (generation is deterministic per seed)."""
    import hypothesis
    raw = json.dumps([ex.program.source_sha256, spec.seed, spec.n_boundary, spec.n_sweep, spec.n_relational,
                      spec.n_random, hypothesis.__version__, 2])
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _suite_cache_dir() -> Path | None:
    import os
    d = os.environ.get("NECRO_SUITE_CACHE")
    return Path(d) if d else None


def generated_cases(ex: Executor, spec: SuiteSpec) -> tuple[list[str], list[str]]:
    key = suite_key(ex, spec)
    if key in _SUITE_MEMO:
        return _SUITE_MEMO[key]
    d = _suite_cache_dir()
    f = d / f"{key}.json" if d else None
    if f is not None and f.exists():
        j = json.loads(f.read_text())
        res = (j["lines"], j["origins"])
    else:
        a = ex.analysis
        lines: list[str] = []
        origins: list[str] = []
        for recs, origin in ((generate(a, spec.seed, spec.n_boundary, boundary_only=True), "boundary"),
                             (sweep_cases(a, spec.seed, spec.n_sweep), "sweep"),
                             (relational_cases(a, spec.seed, spec.n_relational), "relational"),
                             (generate(a, spec.seed + 1_000_003, spec.n_random), "random")):
            for r in recs:
                lines.append(a.input.encode(r))
                origins.append(origin)
        res = (lines, origins)
        if f is not None:
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps({"lines": lines, "origins": origins}))
            except OSError:
                pass  # read-only cache in production; memo still applies
    if len(_SUITE_MEMO) >= _SUITE_MEMO_MAX:
        _SUITE_MEMO.pop(next(iter(_SUITE_MEMO)))
    _SUITE_MEMO[key] = res
    return res


def build_suite(ex: Executor, spec: SuiteSpec) -> tuple[list[str], list[str]]:
    gl, go = generated_cases(ex, spec)
    lines: list[str] = list(gl)
    origins: list[str] = list(go)
    for l in spec.regression:
        lines.append(l)
        origins.append("regression")
    for l, o in spec.extra_lines:
        lines.append(l)
        origins.append(o)
    seen: dict[str, str] = {}
    for l, o in zip(lines, origins):
        seen.setdefault(l, o)
    return list(seen.keys()), list(seen.values())


def validate(ex: Executor, impl: Path, spec: SuiteSpec, progress: Callable[[str, Json], None] | None = None) -> Json:
    """Run the full empirical validation of `impl` against the legacy oracle."""
    emit = progress or (lambda *_: None)
    t0 = time.perf_counter()
    lines, origins = build_suite(ex, spec)
    emit("suite_built", {"n_cases": len(lines), "by_origin": dict(Counter(origins)), "seed": spec.seed})
    leg1 = ex.run_legacy(lines)
    emit("legacy_executed", {"n": len(lines)})
    mod1 = ex.run_modern(impl, lines)
    mod2 = ex.run_modern(impl, lines)
    mod_det = mod1 == mod2
    # determinism of the reference: re-run bypassing the cache on a sample
    sample = lines[:: max(1, len(lines) // 300)]
    res = ex.sandbox.run_cobol(ex.compiled, sample, ex.timeout())
    ex.records.append(res.record)
    leg_det = res.lines == [ex._legacy_cache[(ex.compiled.source_sha256, l)] for l in sample]
    mms = compare(ex, lines, leg1, mod1, origins)
    emit("differential_done", {"n_cases": len(lines), "n_mismatches": len(mms)})
    stats, violating = check_invariants(ex, lines, leg1, mod1)
    meta = run_metamorphic(ex, impl, lines, cap=spec.n_metamorphic_base) if spec.do_metamorphic else []
    groups = cluster(mms)
    counterexamples = []
    if spec.do_shrink:
        for ci, g in enumerate(groups[: spec.max_shrink_clusters]):
            ce = shrink(ex, impl, g[0])
            ce["cluster_size"] = len(g)
            ce["cluster"] = ci
            counterexamples.append(ce)
            emit("counterexample", {"category": ce["category"], "line": ce["line"], "cluster_size": len(g),
                                    "shrink_steps": ce["shrink_steps"]})
    mm_idx = {m.index: m for m in mms}
    cluster_of = {}
    for ci, g in enumerate(groups):
        for m in g:
            cluster_of[m.index] = ci
    per_case = [{"line": l, "origin": o,
                 "status": 1 if i in mm_idx else (2 if i in violating else 0),
                 "cluster": cluster_of.get(i)} for i, (l, o) in enumerate(zip(lines, origins))]
    invs_total = len(stats)
    exercised = sum(1 for s in stats if s.applicable_legacy > 0)
    wall = time.perf_counter() - t0
    result = {
        "program": ex.program.id,
        "impl_sha256": hashlib.sha256(impl.read_bytes()).hexdigest(),
        "legacy_sha256": ex.program.source_sha256,
        "suite": {"seed": spec.seed, "n_cases": len(lines), "by_origin": dict(Counter(origins))},
        "n_cases": len(lines),
        "n_mismatches": len(mms),
        "n_invariant_violating_cases": len(violating),
        "mismatch_categories": dict(Counter(m.category for m in mms)),
        "clusters": [{"id": ci, "size": len(g), "category": g[0].category, "diff_fields": g[0].diff_fields,
                      "example_line": g[0].line} for ci, g in enumerate(groups)],
        "counterexamples": counterexamples,
        "sample_mismatches": [m.to_json() for m in mms[:20]],
        "invariants": [s.to_json() for s in stats],
        "invariant_coverage": {"total": invs_total, "exercised": exercised,
                               "held_by_modern": sum(1 for s in stats if s.applicable_modern and not s.violated_modern),
                               "violated_by_modern": sum(1 for s in stats if s.violated_modern),
                               "reference_violations": sum(s.violated_legacy for s in stats)},
        "metamorphic": meta,
        "determinism": {"legacy": leg_det, "modern": mod_det, "legacy_sample": len(sample)},
        "passed": len(mms) == 0 and not violating and all(m["violations_modern"] == 0 for m in meta),
        "per_case": per_case,
        "wall_seconds": round(wall, 3),
        "sandbox_backend": ex.sandbox.name,
    }
    emit("validation_done", {"n_cases": len(lines), "n_mismatches": len(mms), "passed": result["passed"]})
    return result
