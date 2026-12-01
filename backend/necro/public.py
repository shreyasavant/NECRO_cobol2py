"""Public demo mode (PUBLIC_DEMO=true): a bounded, anonymous, hardened slice of NECRO.

What a visitor can do: pick an allow-listed bundled program, execute COBOL and a bundled modern version on the
same validated input, start a verification run (example tests + seeded randomized differential suite), inspect
minimized counterexamples, apply the next PRE-REVIEWED repair, re-run regression + held-out suites, download the
evidence report.

What a visitor cannot do: upload code, choose file paths, run generated code, list other runs, send prompts.

Guarantees:
  * Every displayed result comes from executing the real COBOL binary and the real Python file in the sandbox.
  * Runs are addressed only by an unguessable 192-bit id (capability). There is no listing endpoint.
  * Runs live in memory with a TTL (no reliance on durable disk); a restart loses them and the API says so (404).
  * Global and per-visitor concurrency limits, per-visitor rate limits, wall-clock deadlines, bounded test counts.
    Overload returns 429/503 with a reason, never a fake result.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.base import BaseHTTPMiddleware

from necro.agents.roles import unified_diff
from necro.analysis.cobol import RawText
from necro.programs import ROOT, Program, get_program, list_programs
from necro.reports.builder import LIMITATIONS
from necro.sandbox.runner import get_sandbox, sha256_file
from necro.verification.engine import Executor, JobTimeout, SuiteSpec, compare, jsonable_dict, validate

# ------------------------------------------------------------------ configuration


def _int(name: str, default: int, lo: int, hi: int) -> int:
    try:
        v = int(os.environ.get(name, default))
    except ValueError:
        v = default
    return max(lo, min(hi, v))


@dataclass(frozen=True)
class Settings:
    max_concurrent_jobs: int = field(default_factory=lambda: _int("MAX_CONCURRENT_JOBS", 2, 1, 8))
    max_test_cases: int = field(default_factory=lambda: _int("MAX_TEST_CASES", 4000, 50, 20000))
    job_timeout_s: int = field(default_factory=lambda: _int("JOB_TIMEOUT_S", 60, 5, 600))
    run_ttl_s: int = field(default_factory=lambda: _int("RUN_TTL_S", 3600, 60, 86400))
    max_runs: int = field(default_factory=lambda: _int("MAX_STORED_RUNS", 300, 10, 5000))
    runs_per_minute: int = field(default_factory=lambda: _int("RATE_RUNS_PER_MIN", 6, 1, 600))
    repairs_per_minute: int = field(default_factory=lambda: _int("RATE_REPAIRS_PER_MIN", 10, 1, 600))
    executes_per_minute: int = field(default_factory=lambda: _int("RATE_EXECUTES_PER_MIN", 60, 1, 6000))
    heldout_seed: int = 777_001
    max_body_bytes: int = 16 * 1024


SET = Settings()
DEFAULT_SEED = 1


def reload_settings() -> Settings:
    """Re-read environment (tests)."""
    global SET
    SET = Settings()
    return SET


# ------------------------------------------------------------------ allow-listed versions


@dataclass(frozen=True)
class Version:
    key: str
    path: Path
    label: str
    provenance: str


def state_key(remaining: list[str] | tuple[str, ...]) -> str:
    return "candidate" if remaining is None else ("fixed-all" if not remaining else "remaining-" + "+".join(remaining))


def versions(p: Program) -> dict[str, Version]:
    """The only modern files the public service will ever execute. Paths come from the repository, never the client.
    candidate        = reference module with all seeded defects injected
    remaining-<ids>  = candidate after reviewed fixes for the other defects (only <ids> left)
    fixed-all        = every seeded defect fixed by reviewed patches (identical source to the reference)"""
    out: dict[str, Version] = {}
    if p.correct_impl:
        out["reference"] = Version("reference", p.correct_impl, "Reference modernization",
                                   "Pre-generated modernization artifact, hand-reviewed by NECRO maintainers.")
    sc = p.seeded()
    if sc and p.modern_dir:
        inj = sc["injected_defects"]
        out["candidate"] = Version("candidate", p.modern_dir / sc["resurrect"], "Defective candidate (seeded)",
                                   f"Reference modernization with catalogued defects {', '.join(inj)} injected on "
                                   "purpose. Not a spontaneous model failure.")
        for rem_key, rel in sc.get("states", {}).items():
            rem = [x for x in rem_key.split("+") if x]
            if len(rem) == len(inj):
                continue
            fixed = [d for d in inj if d not in rem]
            k = "fixed-all" if not rem else "remaining-" + "+".join(rem)
            out[k] = Version(k, p.modern_dir / rel,
                             "All seeded defects repaired" if not rem else f"Repaired {', '.join(fixed)}; {', '.join(rem)} remain",
                             f"Candidate with pre-reviewed patch(es) for {', '.join(fixed)} applied. Patches were written and "
                             "reviewed by NECRO maintainers before deployment. Not live AI.")
    return out


def _state_version(p: Program, remaining: list[str]) -> Version:
    vs = versions(p)
    sc = p.seeded() or {}
    if len(remaining) == len(sc.get("injected_defects", [])):
        return vs["candidate"]
    return vs["fixed-all" if not remaining else "remaining-" + "+".join(remaining)]


def public_programs() -> list[Program]:
    return [p for p in list_programs() if p.bundled and p.seeded() and p.correct_impl]


def _program(pid: str) -> Program:
    if not isinstance(pid, str) or len(pid) > 32:
        raise HTTPException(404, "unknown program")
    for p in public_programs():
        if p.id == pid:
            return p
    raise HTTPException(404, f"unknown program '{pid}'")


def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return path.name


# ------------------------------------------------------------------ rate limiting and visitors


class RateLimiter:
    def __init__(self) -> None:
        self.hits: dict[tuple[str, str], deque[float]] = {}
        self.lock = threading.Lock()

    def check(self, visitor: str, bucket: str, per_minute: int) -> None:
        now = time.monotonic()
        with self.lock:
            q = self.hits.setdefault((visitor, bucket), deque())
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= per_minute:
                raise HTTPException(429, f"rate limit: at most {per_minute} {bucket} requests per minute",
                                    headers={"Retry-After": str(int(60 - (now - q[0])) + 1)})
            q.append(now)
            if len(self.hits) > 20000:
                self.hits = {k: v for k, v in self.hits.items() if v and now - v[-1] < 60}


LIMITER = RateLimiter()
_SALT = secrets.token_bytes(16)  # visitor ids are not stable across restarts and never exposed


def visitor_id(request: Request) -> str:
    """Render terminates TLS and sets X-Forwarded-For; the first hop is the client. Hashed, never stored raw."""
    xff = request.headers.get("x-forwarded-for", "")
    ip = xff.split(",")[0].strip() if xff else (request.client.host if request.client else "unknown")
    return hashlib.sha256(_SALT + ip.encode()).hexdigest()[:20]


# ------------------------------------------------------------------ run store


class Busy(Exception):
    pass


@dataclass
class PublicRun:
    id: str
    program_id: str
    visitor: str
    seed: int
    created: float
    status: str = "queued"  # queued|testing|mismatch_found|passed|repairing|validated|unresolved|timeout|error
    stage: str = "queued"
    events: list[dict[str, Any]] = field(default_factory=list)
    current_version: str = "candidate"
    remaining: list[str] = field(default_factory=list)
    applied_repairs: list[dict[str, Any]] = field(default_factory=list)
    validations: list[dict[str, Any]] = field(default_factory=list)
    examples: dict[str, Any] | None = None
    regression_lines: list[str] = field(default_factory=list)
    error: str | None = None
    finished: float | None = None
    busy: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def emit(self, etype: str, payload: dict[str, Any]) -> None:
        with self.lock:
            self.events.append({"seq": len(self.events) + 1, "ts": time.time(), "type": etype, "payload": payload})


class Store:
    def __init__(self) -> None:
        self.runs: dict[str, PublicRun] = {}
        self.lock = threading.Lock()
        self.pool: ThreadPoolExecutor | None = None
        self.active = 0

    def _pool(self) -> ThreadPoolExecutor:
        if self.pool is None:
            self.pool = ThreadPoolExecutor(max_workers=SET.max_concurrent_jobs, thread_name_prefix="necro-public")
        return self.pool

    def sweep(self) -> None:
        now = time.time()
        with self.lock:
            for k in [k for k, r in self.runs.items() if not r.busy and now - r.created > SET.run_ttl_s]:
                del self.runs[k]
            if len(self.runs) > SET.max_runs:
                idle = sorted((r for r in self.runs.values() if not r.busy), key=lambda r: r.created)
                for r in idle[: len(self.runs) - SET.max_runs]:
                    del self.runs[r.id]

    def get(self, rid: str) -> PublicRun:
        if not isinstance(rid, str) or not (20 <= len(rid) <= 64) or not all(c.isalnum() or c in "-_" for c in rid):
            raise HTTPException(404, "unknown or expired run")
        self.sweep()
        r = self.runs.get(rid)
        if r is None:
            raise HTTPException(404, "unknown or expired run (runs are kept in memory for a limited time and are "
                                     "lost on restart)")
        return r

    def submit(self, run: PublicRun, fn) -> None:
        with self.lock:
            if self.active >= SET.max_concurrent_jobs:
                raise Busy()
            self.active += 1
            run.busy = True

        def wrapped() -> None:
            try:
                fn(run)
            finally:
                with self.lock:
                    self.active -= 1
                run.busy = False
                run.emit("idle", {"status": run.status})
        self._pool().submit(wrapped)


STORE = Store()

# ------------------------------------------------------------------ verification jobs


def budget(n: int) -> dict[str, int]:
    """Split the case budget. Systematic sweeps (boundary and rounding-tie grid) and relational edges get most of
    it because they find the seeded defects; random cases keep the search unbiased."""
    a, b, c = int(n * 0.40), int(n * 0.25), int(n * 0.20)
    return {"n_sweep": a, "n_relational": b, "n_boundary": c, "n_random": max(1, n - a - b - c)}


def _executor(p: Program, deadline: float) -> Executor:
    ex = Executor(p)
    ex.deadline = deadline
    return ex


def _example_record(p: Program, e: dict[str, str]) -> dict[str, Any]:
    ik, _ = p.field_keys()
    return {f.name: Decimal(e[ik[f.name]]) if f.kind == "numeric" else e[ik[f.name]] for f in p.analysis.input.fields}


def _run_examples(ex: Executor, p: Program, impl: Path) -> dict[str, Any]:
    lines = [p.analysis.input.encode(_example_record(p, e)) for e in p.examples()]
    if not lines:
        return {"n": 0, "passed": 0, "cases": []}
    leg = ex.run_legacy(lines)
    mod = ex.run_modern(impl, lines)
    mm = {m.index for m in compare(ex, lines, leg, mod, ["example"] * len(lines))}
    cases = []
    for i, (l, lo) in enumerate(zip(lines, leg)):
        ml, err = ex.encode_modern(mod[i])
        cases.append({"input": jsonable_dict(ex.in_api(l)), "input_line": l, "legacy_line": lo, "modern_line": ml,
                      "error": err, "match": i not in mm})
    return {"n": len(lines), "passed": len(lines) - len(mm), "cases": cases}


def _summary(kind: str, r: dict[str, Any], version: str, impl: Path) -> dict[str, Any]:
    by_origin = r["suite"]["by_origin"]
    return {"kind": kind, "version": version, "impl_sha256": sha256_file(impl), "seed": r["suite"]["seed"],
            "n_cases": r["n_cases"], "by_origin": by_origin, "n_mismatches": r["n_mismatches"],
            "n_invariant_violating_cases": r["n_invariant_violating_cases"],
            "mismatch_categories": r["mismatch_categories"], "clusters": r["clusters"],
            "counterexamples": r["counterexamples"], "invariants": r["invariants"], "metamorphic": r["metamorphic"],
            "determinism": r["determinism"], "passed": r["passed"], "wall_seconds": r["wall_seconds"],
            "sandbox": r["sandbox_backend"],
            "regression": {"n": by_origin.get("regression", 0),
                           "failed": sum(1 for c in r["per_case"] if c["origin"] == "regression" and c["status"] != 0)}}


def _guard(run: PublicRun, fn) -> None:
    try:
        fn()
    except JobTimeout as e:
        run.status, run.error = "timeout", f"{e}; the job exceeded its {SET.job_timeout_s} s budget. No result is reported."
        run.emit("timeout", {"error": run.error})
    except Exception as e:  # noqa: BLE001 - explicit failure state; full trace stays in server logs
        run.status, run.error = "error", f"{type(e).__name__}: {str(e)[:300]}"
        run.emit("error", {"error": run.error})
        traceback.print_exc()
    finally:
        run.finished = time.time()
        run.stage = "done"


def _suite(seed: int, regression: list[str] | None = None) -> SuiteSpec:
    return SuiteSpec(seed=seed, regression=list(regression or []), max_shrink_clusters=4, n_metamorphic_base=150,
                     **budget(SET.max_test_cases))


def job_initial(run: PublicRun) -> None:
    def go() -> None:
        p = get_program(run.program_id)
        v = versions(p)["candidate"]
        ex = _executor(p, time.monotonic() + SET.job_timeout_s)
        run.status = run.stage = "testing"
        run.emit("stage", {"stage": "examples", "status": "started", "version": "candidate"})
        run.examples = _run_examples(ex, p, v.path)
        run.emit("stage", {"stage": "examples", "status": "completed", "n": run.examples["n"],
                           "passed": run.examples["passed"]})
        run.emit("stage", {"stage": "differential", "status": "started", "seed": run.seed, "budget": SET.max_test_cases})
        r = validate(ex, v.path, _suite(run.seed), lambda t, pl: run.emit(t, pl))
        s = _summary("development", r, "candidate", v.path)
        run.validations.append(s)
        run.regression_lines += [c["line"] for c in r["counterexamples"]]
        run.emit("stage", {"stage": "differential", "status": "completed", "n_cases": s["n_cases"],
                           "n_mismatches": s["n_mismatches"], "passed": s["passed"]})
        run.status = "passed" if s["passed"] else "mismatch_found"
    _guard(run, go)


def _select_fix(ex: Executor, p: Program, run: PublicRun) -> tuple[str, list[dict[str, Any]]]:
    """Choose which reviewed fix to apply by EXECUTING each one on the current counterexamples (evidence, not order)."""
    ces = [c["line"] for c in run.validations[-1]["counterexamples"]] or run.regression_lines[-4:]
    leg = ex.run_legacy(ces) if ces else []
    scores = []
    for d in run.remaining:
        cand = _state_version(p, [x for x in run.remaining if x != d])
        resolved = 0
        if ces:
            mm = compare(ex, ces, leg, ex.run_modern(cand.path, ces), ["ce"] * len(ces))
            resolved = len(ces) - len(mm)
        scores.append({"defect": d, "version": cand.key, "resolves": resolved, "of": len(ces)})
    best = max(scores, key=lambda s: (s["resolves"], -run.remaining.index(s["defect"])))
    return best["defect"], scores


def job_repair(run: PublicRun) -> None:
    def go() -> None:
        p = get_program(run.program_id)
        sc = p.seeded() or {}
        ex = _executor(p, time.monotonic() + SET.job_timeout_s)
        run.status = run.stage = "repairing"
        run.emit("stage", {"stage": "select_fix", "status": "started", "candidates": list(run.remaining)})
        defect, scores = _select_fix(ex, p, run)
        run.emit("stage", {"stage": "select_fix", "status": "completed", "selected": defect, "scores": scores})
        before = _state_version(p, run.remaining)
        new_remaining = [x for x in run.remaining if x != defect]
        after = _state_version(p, new_remaining)
        fix = sc["fixes"][defect]
        rep = {"version": after.key, "fixes_defect": defect, "kind": "pre-reviewed", "label": fix["title"],
               "provenance": after.provenance, "file": _rel(after.path), "sha256": sha256_file(after.path),
               "root_cause": fix["root_cause"], "root_cause_author": fix["author"],
               "diff": unified_diff(before.path.read_text(), after.path.read_text(), "candidate.py"),
               "selection": scores,
               "addresses_counterexamples": [c["line"] for c in run.validations[-1]["counterexamples"]]}
        run.emit("repair_applied", {x: rep[x] for x in ("version", "fixes_defect", "kind", "label", "sha256", "file")})
        k = len(run.applied_repairs) + 1
        run.emit("stage", {"stage": "regression", "status": "started", "regression_cases": len(run.regression_lines)})
        r1 = validate(ex, after.path, _suite(run.seed + k * 7919, run.regression_lines), lambda t, pl: run.emit(t, pl))
        s1 = _summary("regression+development", r1, after.key, after.path)
        run.emit("stage", {"stage": "regression", "status": "completed", "n_cases": s1["n_cases"],
                           "n_mismatches": s1["n_mismatches"], "regression_failed": s1["regression"]["failed"]})
        hseed = SET.heldout_seed + run.seed
        run.emit("stage", {"stage": "heldout", "status": "started", "seed": hseed})
        r2 = validate(ex, after.path, _suite(hseed), lambda t, pl: run.emit(t, pl))
        s2 = _summary("held-out", r2, after.key, after.path)
        run.emit("stage", {"stage": "heldout", "status": "completed", "n_cases": s2["n_cases"],
                           "n_mismatches": s2["n_mismatches"], "passed": s2["passed"]})
        rep["result"] = {"development_passed": s1["passed"], "heldout_passed": s2["passed"],
                         "development_mismatches": s1["n_mismatches"], "heldout_mismatches": s2["n_mismatches"],
                         "regression_cases": s1["regression"]["n"], "regression_failed": s1["regression"]["failed"]}
        run.applied_repairs.append(rep)
        run.validations += [s1, s2]
        for c in r1["counterexamples"] + r2["counterexamples"]:
            if c["line"] not in run.regression_lines:
                run.regression_lines.append(c["line"])
        run.remaining, run.current_version = new_remaining, after.key
        run.status = "validated" if (s1["passed"] and s2["passed"]) else "unresolved"
    _guard(run, go)


# ------------------------------------------------------------------ views

STATUS_LABELS = {
    "queued": "Queued",
    "testing": "Testing",
    "repairing": "Applying reviewed repair and re-testing",
    "validated": "Behaviorally validated on executed tests",
    "passed": "No discrepancy found on executed tests",
    "mismatch_found": "Behavioral discrepancy found",
    "unresolved": "Unresolved behavioral discrepancies",
    "timeout": "Timed out: no result",
    "error": "Run failed",
}


def _next_repair(run: PublicRun) -> str | None:
    """A reviewed fix is offered only after executed tests found a discrepancy and reviewed fixes remain."""
    if run.busy or run.status not in ("mismatch_found", "unresolved") or not run.remaining:
        return None
    return "reviewed"


def run_view(run: PublicRun) -> dict[str, Any]:
    return {"id": run.id, "program_id": run.program_id, "status": run.status, "label": STATUS_LABELS.get(run.status, run.status),
            "stage": run.stage, "busy": run.busy, "seed": run.seed, "current_version": run.current_version,
            "next_repair": _next_repair(run), "examples": run.examples, "validations": run.validations,
            "repairs": run.applied_repairs, "error": run.error, "created": run.created, "finished": run.finished,
            "expires_at": run.created + SET.run_ttl_s, "n_events": len(run.events)}


def build_report(run: PublicRun) -> dict[str, Any]:
    p = get_program(run.program_id)
    vs = versions(p)
    used = {"candidate", run.current_version} | {r["version"] for r in run.applied_repairs}
    return {
        "schema": "necro.public-report/1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": {"code": run.status, "label": STATUS_LABELS.get(run.status, run.status),
                   "claim": "Empirical behavioral validation on the executed tests listed below. Not a proof of equivalence."},
        "program": {"id": p.id, "title": p.title, "cobol_file": _rel(p.cobol_path), "cobol_sha256": p.source_sha256,
                    "legacy_immutable": True},
        "versions": {k: {"label": v.label, "provenance": v.provenance, "file": _rel(v.path), "sha256": sha256_file(v.path)}
                     for k, v in vs.items() if k in used},
        "seeds": {"development": run.seed, "heldout": SET.heldout_seed + run.seed},
        "budget": {"max_test_cases_per_suite": SET.max_test_cases, "job_timeout_s": SET.job_timeout_s},
        "sandbox": run.validations[0]["sandbox"] if run.validations else None,
        "totals": {"executed_cases": sum(v["n_cases"] for v in run.validations) + (run.examples or {}).get("n", 0),
                   "suites": len(run.validations),
                   "mismatches_initial": run.validations[0]["n_mismatches"] if run.validations else None,
                   "minimized_counterexamples": sum(len(v["counterexamples"]) for v in run.validations)},
        "example_tests": run.examples,
        "suites": run.validations,
        "repairs": run.applied_repairs,
        "live_ai": None,
        "error": run.error,
        "limitations": LIMITATIONS + [
            "Public mode executes only allow-listed, maintainer-reviewed programs; repairs are pre-reviewed patches, not live AI.",
            "Hosted public mode may use the local process sandbox (resource limits, timeouts) rather than Docker isolation; "
            "the 'sandbox' field records which one ran.",
        ],
    }


# ------------------------------------------------------------------ request models


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateRun(StrictModel):
    program_id: str = Field(max_length=32)
    seed: int = Field(DEFAULT_SEED, ge=0, le=1_000_000)


class RepairBody(StrictModel):
    kind: Literal["reviewed", "kiro"] = "reviewed"


class ExecuteBody(StrictModel):
    program_id: str = Field(max_length=32)
    version: str = Field("candidate", max_length=16)
    input: dict[str, str] = Field(max_length=16)


def record_from_input(p: Program, inp: dict[str, str]) -> dict[str, Any]:
    ik, _ = p.field_keys()
    extra = set(inp) - set(ik.values())
    if extra:
        raise HTTPException(422, f"unknown fields: {sorted(extra)}")
    rec: dict[str, Any] = {}
    for f in p.analysis.input.fields:
        key = ik[f.name]
        raw = inp.get(key)
        if raw is None:
            raise HTTPException(422, f"missing field '{key}'")
        if len(raw) > max(f.length, 24) or not raw.isascii() or not raw.isprintable():
            raise HTTPException(422, f"'{key}' must be printable ASCII within its PIC length")
        if f.kind == "numeric":
            try:
                d = Decimal(raw)
                if d.is_finite() and d == d.quantize(f.unit) and abs(d) <= f.max_value and (d >= 0 or f.signed):
                    rec[f.name] = d
                    continue
            except InvalidOperation:
                pass
            rec[f.name] = RawText(raw[: f.length])  # invalid numerics are legal test input (COBOL rejects with R07)
        else:
            if len(raw) > f.length:
                raise HTTPException(422, f"'{key}' longer than {f.length}")
            rec[f.name] = raw
    return rec


# ------------------------------------------------------------------ middleware


class Hardening(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        cl = request.headers.get("content-length")
        if cl and (not cl.isdigit() or int(cl) > SET.max_body_bytes):
            return JSONResponse({"detail": "request body too large"}, status_code=413)
        resp = await call_next(request)
        h = resp.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        h.setdefault("Content-Security-Policy",
                     "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
                     "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if request.url.path.startswith("/api/runs"):
            h.setdefault("Cache-Control", "no-store")
        return resp


# ------------------------------------------------------------------ routes

router = APIRouter()
READY: dict[str, Any] = {"ready": False, "detail": "starting"}


def public_suites(p: Program, seed: int = DEFAULT_SEED) -> list[SuiteSpec]:
    """Every suite the guided demo can request for `seed`: development, one per possible repair, held-out."""
    n = len((p.seeded() or {}).get("injected_defects", []))
    return [_suite(seed)] + [_suite(seed + k * 7919) for k in range(1, n + 1)] + [_suite(SET.heldout_seed + seed)]


def prepare_suites() -> int:
    """Generate (or load) the guided-demo suites. Run at image build time with NECRO_SUITE_CACHE writable."""
    from necro.verification.engine import generated_cases
    n = 0
    for p in public_programs():
        ex = Executor(p)
        for spec in public_suites(p):
            generated_cases(ex, spec)
            n += 1
    return n


def warmup() -> None:
    """Compile every public program and load the precomputed demo suites so /readyz reflects a usable service."""
    try:
        sb = get_sandbox()
        for p in public_programs():
            Executor(p).compiled  # noqa: B018
        READY["suites"] = prepare_suites()
        READY.update(ready=True, detail="ok", sandbox=sb.name, programs=[p.id for p in public_programs()])
    except Exception as e:  # noqa: BLE001
        READY.update(ready=False, detail=f"{type(e).__name__}: {e}")


@router.get("/healthz", include_in_schema=False)
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", include_in_schema=False)
def readyz() -> JSONResponse:
    return JSONResponse(READY, status_code=200 if READY.get("ready") else 503)


@router.get("/api/config")
def config() -> dict[str, Any]:
    from necro.agents.llm import live_kiro_enabled
    return {"public_demo": True, "live_kiro_enabled": live_kiro_enabled(), "live_kiro_public": False,
            "max_test_cases": SET.max_test_cases, "max_concurrent_jobs": SET.max_concurrent_jobs,
            "job_timeout_s": SET.job_timeout_s, "run_ttl_s": SET.run_ttl_s, "sandbox": READY.get("sandbox"),
            "programs": [p.id for p in public_programs()]}


@router.get("/api/health")
def health() -> dict[str, Any]:
    sb = READY.get("sandbox")
    return {"status": "ok" if READY.get("ready") else "starting", "sandbox": sb, "public_demo": True,
            "sandbox_note": ("Docker isolation" if sb == "docker" else
                             "Process sandbox: resource limits and timeouts; only allow-listed reviewed programs run.")}


@router.get("/api/programs")
def programs() -> list[dict[str, Any]]:
    return [p.summary() for p in public_programs()]


@router.get("/api/programs/{pid}")
def program_detail(pid: str) -> dict[str, Any]:
    from necro.agents.roles import Archaeologist
    p = _program(pid)
    sc = p.seeded() or {}
    return {**p.summary(), "source": p.source, "spec": Archaeologist().run(p),
            "defects": [{k: d[k] for k in ("id", "category", "title", "description")} for d in p.defects()
                        if d["id"] in sc.get("injected_defects", [])],
            "seeded": {"label": sc.get("label"), "disclosure": sc.get("disclosure"),
                       "injected_defects": sc.get("injected_defects")}}


@router.get("/api/programs/{pid}/versions")
def program_versions(pid: str) -> list[dict[str, Any]]:
    p = _program(pid)
    return [{"key": v.key, "label": v.label, "provenance": v.provenance, "file": _rel(v.path),
             "sha256": sha256_file(v.path), "source": v.path.read_text()} for v in versions(p).values()]


@router.post("/api/execute")
def execute(body: ExecuteBody, request: Request) -> dict[str, Any]:
    LIMITER.check(visitor_id(request), "execute", SET.executes_per_minute)
    p = _program(body.program_id)
    vs = versions(p)
    if body.version not in vs:
        raise HTTPException(404, f"unknown version; allowed: {sorted(vs)}")
    ex = _executor(p, time.monotonic() + 15)
    line = p.analysis.input.encode(record_from_input(p, body.input))
    try:
        leg = ex.run_legacy([line])
        mod = ex.run_modern(vs[body.version].path, [line])
    except JobTimeout:
        raise HTTPException(504, "execution timed out")
    mm = compare(ex, [line], leg, mod, ["manual"])
    mline, err = ex.encode_modern(mod[0])
    return {"input_line": line, "legacy": {"line": leg[0], "fields": jsonable_dict(ex.out_api(leg[0]))},
            "modern": {"line": mline, "error": err,
                       "fields": jsonable_dict({k: v for k, v in mod[0].items() if not k.startswith("__")})},
            "match": not mm, "mismatch": mm[0].to_json() if mm else None, "version": body.version,
            "version_label": vs[body.version].label, "sandbox": ex.sandbox.name}


@router.post("/api/runs", status_code=202)
def create_run(body: CreateRun, request: Request) -> dict[str, Any]:
    vis = visitor_id(request)
    LIMITER.check(vis, "run", SET.runs_per_minute)
    p = _program(body.program_id)
    STORE.sweep()
    with STORE.lock:
        if any(r.visitor == vis and r.busy for r in STORE.runs.values()):
            raise HTTPException(429, "you already have a run in progress; wait for it to finish")
    run = PublicRun(id=secrets.token_urlsafe(24), program_id=p.id, visitor=vis, seed=body.seed, created=time.time(),
                    remaining=list((p.seeded() or {}).get("injected_defects", [])))
    run.emit("run_started", {"program_id": p.id, "seed": run.seed, "budget": SET.max_test_cases})
    with STORE.lock:
        STORE.runs[run.id] = run
    try:
        STORE.submit(run, job_initial)
    except Busy:
        with STORE.lock:
            STORE.runs.pop(run.id, None)
        raise HTTPException(503, "all verification workers are busy; retry in a few seconds", headers={"Retry-After": "5"})
    return {"run_id": run.id, "status": run.status}


@router.get("/api/runs/{rid}")
def get_run(rid: str) -> dict[str, Any]:
    return run_view(STORE.get(rid))


@router.post("/api/runs/{rid}/repair", status_code=202)
def repair(rid: str, request: Request, body: RepairBody | None = None) -> dict[str, Any]:
    LIMITER.check(visitor_id(request), "repair", SET.repairs_per_minute)
    run = STORE.get(rid)
    if (body or RepairBody()).kind == "kiro":
        raise HTTPException(403, "live Kiro repair is not offered in the public demo; it runs only in a private, "
                                 "authorized worker. Use the pre-reviewed repair.")
    if run.busy:
        raise HTTPException(409, "run is busy")
    if _next_repair(run) is None:
        raise HTTPException(409, f"no reviewed repair applicable (status {run.status})")
    try:
        STORE.submit(run, job_repair)
    except Busy:
        raise HTTPException(503, "all verification workers are busy; retry in a few seconds", headers={"Retry-After": "5"})
    return {"run_id": run.id, "status": "repairing"}


@router.get("/api/runs/{rid}/events")
async def events(rid: str, request: Request, after: int = 0, format: str = "sse"):
    import asyncio

    run = STORE.get(rid)
    last = request.headers.get("last-event-id")
    if last and last.isdigit():
        after = max(after, int(last))
    after = max(0, after)
    if format == "json":
        return run.events[after:]

    async def gen():
        sent, idle = after, 0
        while True:
            evs = run.events[sent:]
            for e in evs:
                sent = e["seq"]
                yield f"id: {e['seq']}\nevent: {e['type']}\ndata: {json.dumps(e, default=str)}\n\n"
            if not run.busy and sent >= len(run.events):
                yield f"event: end\ndata: {json.dumps({'status': run.status})}\n\n"
                return
            idle = 0 if evs else idle + 1
            if idle and idle % 60 == 0:
                yield ": keep-alive\n\n"
            if idle > 2400 or await request.is_disconnected():
                return
            await asyncio.sleep(0.25)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.get("/api/runs/{rid}/report")
def report(rid: str) -> JSONResponse:
    run = STORE.get(rid)
    if run.busy or run.status in ("queued", "testing", "repairing"):
        raise HTTPException(409, "run in progress; the report is available when it finishes")
    return JSONResponse(build_report(run),
                        headers={"Content-Disposition": f'attachment; filename="necro-evidence-{run.program_id}.json"'})


def install_public(app: FastAPI, shared: APIRouter) -> None:
    app.add_middleware(Hardening)
    app.include_router(router)
    for r in shared.routes:  # read-only shared routes that are safe to expose
        if getattr(r, "path", "") in ("/api/programs/{pid}/contract", "/api/benchmarks"):
            app.router.routes.append(r)
    threading.Thread(target=warmup, daemon=True).start()
