"""NECRO REST API. Serves the dashboard, starts bounded orchestrated runs, streams persisted events
(SSE), executes dual (legacy vs modern) comparisons, and exposes the typed API of the resurrected
application. Generated code only ever executes inside the sandbox."""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field, create_model

from necro import store
from necro.analysis.cobol import CobolContractError, RawText
from necro.orchestrator import Orchestrator, RunConfig
from necro.programs import DATA_DIR, ROOT, Program, get_program, list_programs, register_upload
from necro.reports.builder import to_markdown
from necro.sandbox.runner import DockerSandbox, SandboxError, get_sandbox
from necro.verification.engine import Executor, compare, jsonable_dict

shared = APIRouter()  # routes available in both local and public mode
dev = APIRouter()     # local development only: uploads, orchestrated runs, run listing, artifact access
pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="necro-run")
RUN_ID_RE = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")


def _program(pid: str) -> Program:
    try:
        return get_program(pid)
    except KeyError:
        raise HTTPException(404, f"unknown program '{pid}'")


@shared.get("/api/health")
def health() -> dict[str, Any]:
    sb = get_sandbox()
    cobc = shutil.which("cobc")
    ver = subprocess.run([cobc, "--version"], capture_output=True, text=True).stdout.splitlines()[0] if cobc else None
    return {"status": "ok", "sandbox": sb.name, "docker_image_available": DockerSandbox.available(),
            "cobc": ver, "sandbox_note": ("Docker: network none, read-only rootfs, caps dropped, non-root, memory/pids limits"
                                          if sb.name == "docker" else
                                          "Local fallback sandbox (rlimits + macOS seatbelt where available). Weaker than Docker.")}


# ---------------------------------------------------------------- programs

@shared.get("/api/programs")
def programs() -> list[dict[str, Any]]:
    return [p.summary() for p in list_programs()]


@shared.get("/api/programs/{pid}")
def program_detail(pid: str) -> dict[str, Any]:
    p = _program(pid)
    from necro.agents.roles import Archaeologist
    try:
        spec = Archaeologist().run(p)
    except CobolContractError as e:
        raise HTTPException(422, str(e))
    return {**p.summary(), "source": p.source, "spec": spec,
            "defects": [{k: d[k] for k in ("id", "category", "title", "description")} for d in p.defects()],
            "seeded": ({"label": p.seeded()["label"], "disclosure": p.seeded()["disclosure"],
                        "injected_defects": p.seeded()["injected_defects"]} if p.seeded() else None)}


class UploadBody(BaseModel):
    id: str
    source: str = Field(max_length=65536)


@dev.post("/api/programs", status_code=201)
def upload(body: UploadBody) -> dict[str, Any]:
    try:
        p = register_upload(body.id, body.source)
    except CobolContractError as e:
        raise HTTPException(422, f"I/O contract violation: {e}")
    except ValueError as e:
        raise HTTPException(400, str(e))
    try:
        Executor(p).compiled  # compile in the sandbox to reject non-compiling programs early
    except SandboxError as e:
        shutil.rmtree(DATA_DIR / "uploads" / body.id, ignore_errors=True)
        raise HTTPException(422, f"compilation failed: {str(e)[:600]}")
    return p.summary()


def _contract_models(p: Program):
    ik, ok = p.field_keys()
    req_f: dict[str, Any] = {}
    res_f: dict[str, Any] = {}
    for f in p.analysis.input.fields:
        req_f[ik[f.name]] = (str, Field(description=f"COBOL {f.name} PIC {f.pic}" + (f" (decimal string, scale {f.scale})" if f.kind == "numeric" else "")))
    for f in p.analysis.output.fields:
        res_f[ok[f.name]] = (str, Field(description=f"COBOL {f.name} PIC {f.pic}"))
    return create_model(f"{p.id.title()}Request", **req_f), create_model(f"{p.id.title()}Response", **res_f)


@shared.get("/api/programs/{pid}/contract")
def api_contract(pid: str) -> dict[str, Any]:
    p = _program(pid)
    req, res = _contract_models(p)
    return {"endpoint": f"POST /api/modern/{pid}/process", "request": req.model_json_schema(), "response": res.model_json_schema(),
            "notes": ["Numeric values are decimal strings; binary floats are never used.",
                      "Non-numeric content in a numeric field is rejected exactly like COBOL IS NOT NUMERIC."]}


# ---------------------------------------------------------------- implementations & execution

def resolve_impl(p: Program, spec: str) -> Path:
    if spec == "reference":
        if not p.correct_impl:
            raise HTTPException(404, "no reference modern implementation for this program")
        return p.correct_impl
    if spec == "seeded":
        sc = p.seeded()
        if not sc:
            raise HTTPException(404, "no seeded scenario")
        return p.modern_dir / sc["resurrect"]  # type: ignore[operator]
    m = re.fullmatch(r"run:([0-9a-f-]+):(\d+)", spec)
    if m and RUN_ID_RE.match(m.group(1)):
        f = DATA_DIR / "runs" / m.group(1) / f"impl_{int(m.group(2))}.py"
        if f.exists():
            return f
    raise HTTPException(404, f"unknown implementation '{spec}'")


class ExecBody(BaseModel):
    program_id: str
    input: dict[str, str]
    implementation: str = "reference"


def _record_from_input(p: Program, inp: dict[str, str]) -> dict[str, Any]:
    ik, _ = p.field_keys()
    rec: dict[str, Any] = {}
    for f in p.analysis.input.fields:
        raw = inp.get(ik[f.name])
        if raw is None:
            raise HTTPException(422, f"missing field '{ik[f.name]}'")
        if f.kind == "numeric":
            try:
                d = Decimal(raw)
                if d == d.quantize(f.unit) and abs(d) <= f.max_value and (d >= 0 or f.signed):
                    rec[f.name] = d
                    continue
            except InvalidOperation:
                pass
            rec[f.name] = RawText(raw[: f.length])  # invalid numerics are legal test input (COBOL rejects with R07)
        else:
            if len(raw) > f.length:
                raise HTTPException(422, f"'{ik[f.name]}' longer than {f.length}")
            rec[f.name] = raw
    return rec


@dev.post("/api/execute")
def execute(body: ExecBody) -> dict[str, Any]:
    p = _program(body.program_id)
    impl = resolve_impl(p, body.implementation)
    ex = Executor(p)
    line = p.analysis.input.encode(_record_from_input(p, body.input))
    leg = ex.run_legacy([line])
    mod = ex.run_modern(impl, [line])
    mm = compare(ex, [line], leg, mod, ["manual"])
    mline, err = ex.encode_modern(mod[0])
    return {"input_line": line, "legacy": {"line": leg[0], "fields": jsonable_dict(ex.out_api(leg[0]))},
            "modern": {"line": mline, "error": err, "fields": jsonable_dict({k: v for k, v in mod[0].items() if not k.startswith("__")})},
            "match": not mm, "mismatch": mm[0].to_json() if mm else None, "implementation": body.implementation,
            "sandbox": ex.sandbox.name}


@dev.post("/api/modern/{pid}/process")
def modern_process(pid: str, body: dict[str, str], impl: str = "reference") -> dict[str, Any]:
    """The resurrected application endpoint. Executes the selected implementation inside the sandbox."""
    p = _program(pid)
    req_model, _ = _contract_models(p)
    try:
        req_model(**body)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, str(e))
    out = execute(ExecBody(program_id=pid, input=body, implementation=impl))
    if out["modern"]["error"]:
        raise HTTPException(500, out["modern"]["error"])
    return out["modern"]["fields"]


# ---------------------------------------------------------------- runs

class RunBody(BaseModel):
    program_id: str
    mode: Literal["seeded", "reference", "kiro"] = "seeded"
    seed: int = Field(1, ge=0, le=2**31)
    max_iterations: int = Field(4, ge=0, le=8)


def _run_job(rid: str, cfg: RunConfig) -> None:
    Orchestrator(cfg, run_id=rid).run()


@dev.post("/api/runs", status_code=202)
def start_run(body: RunBody) -> dict[str, Any]:
    p = _program(body.program_id)
    if body.mode == "seeded" and not p.seeded():
        raise HTTPException(400, "program has no seeded scenario; use mode=kiro")
    if body.mode == "reference" and not p.correct_impl:
        raise HTTPException(400, "program has no reference modern implementation")
    cfg = RunConfig(program_id=body.program_id, mode=body.mode, seed=body.seed, max_iterations=body.max_iterations)
    rid = store.new_run(cfg.program_id, cfg.mode, asdict(cfg))
    pool.submit(_run_job, rid, cfg)
    return {"run_id": rid}


@dev.get("/api/runs")
def runs() -> list[dict[str, Any]]:
    return store.list_runs()


def _run(rid: str) -> dict[str, Any]:
    if not RUN_ID_RE.match(rid):
        raise HTTPException(400, "bad run id")
    r = store.get_run(rid)
    if not r:
        raise HTTPException(404, "unknown run")
    return r


@dev.get("/api/runs/{rid}")
def run_detail(rid: str) -> dict[str, Any]:
    r = _run(rid)
    r["artifacts"] = store.list_artifacts(rid)
    return r


@dev.get("/api/runs/{rid}/events")
def run_events(rid: str, after: int = 0) -> list[dict[str, Any]]:
    _run(rid)
    return store.events_since(rid, after)


@dev.get("/api/runs/{rid}/stream")
async def run_stream(rid: str, after: int = 0) -> StreamingResponse:
    _run(rid)

    async def gen():
        last = after
        idle = 0
        while True:
            evs = store.events_since(rid, last)
            for e in evs:
                last = e["seq"]
                yield f"id: {e['seq']}\nevent: {e['type']}\ndata: {json.dumps(e, default=str)}\n\n"
                if e["type"] == "run_finished":
                    return
            idle = 0 if evs else idle + 1
            if idle > 4800:  # ~20 min
                return
            await asyncio.sleep(0.25)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@dev.get("/api/runs/{rid}/artifacts/{name}")
def run_artifact(rid: str, name: str, view: str = "full") -> Any:
    _run(rid)
    a = store.get_artifact(rid, name)
    if a is None:
        raise HTTPException(404, "no such artifact")
    if view == "ghost" and isinstance(a, dict) and "per_case" in a:
        r = _run(rid)
        p = _program(r["program_id"])
        ex = Executor(p)
        keys = [ex.in_keys[f.name] for f in p.analysis.input.fields]
        rows = []
        for c in a["per_case"]:
            d = ex.in_api(c["line"])
            rows.append([c["origin"], c["status"], c["cluster"]] + [str(d[k]) if not isinstance(d[k], RawText) else "?" for k in keys])
        return {"columns": ["origin", "status", "cluster"] + keys, "rows": rows, "suite": a["suite"],
                "clusters": a["clusters"], "counterexamples": a["counterexamples"], "invariants": a["invariants"],
                "metamorphic": a["metamorphic"], "mismatch_categories": a["mismatch_categories"],
                "n_cases": a["n_cases"], "n_mismatches": a["n_mismatches"], "passed": a["passed"]}
    if isinstance(a, dict) and "per_case" in a and view != "full-with-cases":
        a = {k: v for k, v in a.items() if k != "per_case"}
    return a


@dev.get("/api/runs/{rid}/report")
def run_report(rid: str) -> Any:
    _run(rid)
    r = store.get_artifact(rid, "report")
    if r is None:
        raise HTTPException(404, "report not available (run still in progress or failed)")
    return JSONResponse(r, headers={"Content-Disposition": f'attachment; filename="necro-report-{rid}.json"'})


@dev.get("/api/runs/{rid}/report.md", response_class=PlainTextResponse)
def run_report_md(rid: str) -> str:
    _run(rid)
    r = store.get_artifact(rid, "report")
    if r is None:
        raise HTTPException(404, "report not available")
    return to_markdown(r)


# ---------------------------------------------------------------- benchmarks

@shared.get("/api/benchmarks")
def benchmarks() -> dict[str, Any]:
    d = ROOT / "benchmarks" / "results"
    out: dict[str, Any] = {}
    if d.exists():
        for f in sorted(d.glob("*.json")):
            out[f.stem] = json.loads(f.read_text())
    return out


# ---------------------------------------------------------------- static frontend (production build)

DIST = ROOT / "frontend" / "dist"


def _mount_spa(app: FastAPI) -> None:
    if not DIST.exists():
        return
    from fastapi.staticfiles import StaticFiles

    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith("api/") or path == "api":
            raise HTTPException(404, "no such API route")
        f = (DIST / path).resolve()
        return FileResponse(f if path and f.is_file() and DIST.resolve() in f.parents else DIST / "index.html")


def build_app(public: bool) -> FastAPI:
    """public=True: the hardened public demo (allow-listed programs, no uploads, no run listing, bounded jobs).
    public=False: the local laboratory with the orchestrator, uploads and full run history."""
    app = FastAPI(title="NECRO", version="0.2.0", docs_url=None if public else "/docs", redoc_url=None,
                  description="Verified software resurrection: legacy COBOL, modern Python, independent differential validation.")
    if public:
        from necro.public import install_public

        install_public(app, shared)
    else:
        app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                           allow_methods=["*"], allow_headers=["*"])
        app.include_router(shared)
        app.include_router(dev)

        @app.get("/healthz", include_in_schema=False)
        def healthz() -> dict[str, str]:
            return {"status": "ok"}
    _mount_spa(app)
    return app


def public_demo() -> bool:
    import os
    return os.environ.get("PUBLIC_DEMO", "false").strip().lower() in ("1", "true", "yes")


app = build_app(public_demo())
