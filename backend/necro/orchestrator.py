"""Bounded state-machine orchestrator.

States: INIT -> ARCHAEOLOGY -> SPECIFICATION -> RESURRECTION -> TESTING -> (REPAIR -> TESTING)* -> HELDOUT -> AUDIT
Terminal: VALIDATED | UNRESOLVED | BUDGET_EXHAUSTED | STAGNATED | ERROR

Guards: iteration cap, token budget, wall-clock budget, per-call sandbox timeouts, structured outputs
(screened code only), stagnation detection (identical patch hash), reference immutability checks
(COBOL source SHA-256 before/after every stage), reproducible seeds, complete persisted traces.
Executable evidence decides every transition; no LLM output is trusted without test results.
"""
from __future__ import annotations

import json
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from necro import store
from necro.agents.llm import LLMError, LLMProvider, ReplayProvider, provider_from_env
from necro.agents.roles import (AdversarialTesting, Archaeologist, CodeRejected, Repair, Resurrection, screen_python,
                                sha, unified_diff)
from necro.programs import DATA_DIR, Program, get_program
from necro.reports.builder import build_report
from necro.verification.engine import Executor, SuiteSpec

STAGES = ["LEGACY", "ARCHAEOLOGY", "SPECIFICATION", "RESURRECTION", "TESTING", "REPAIR", "VALIDATION"]


@dataclass
class RunConfig:
    program_id: str
    mode: str = "seeded"  # seeded | reference | kiro | kiro-repair
    seed: int = 1
    heldout_seed: int = 777_001
    max_iterations: int = 4
    max_tokens: int = 200_000
    max_wall_seconds: int = 900
    n_random: int = 1500
    n_boundary: int = 800
    n_sweep: int = 8000
    n_relational: int = 4000
    n_heldout_random: int = 3000
    sandbox: str | None = None


class _Split:
    """Resurrection from one provider (bundled seeded candidate), repair from another (live Kiro)."""
    name = "split"

    def __init__(self, resurrect: LLMProvider, repair: LLMProvider) -> None:
        self.r, self.p = resurrect, repair

    def complete(self, role: str, system: str, prompt: str, max_tokens: int = 4096):
        return (self.r if role == "resurrect" else self.p).complete(role, system, prompt, max_tokens)


class ReferenceChanged(RuntimeError):
    pass


class Orchestrator:
    def __init__(self, cfg: RunConfig, provider: LLMProvider | None = None, run_id: str | None = None) -> None:
        self.cfg = cfg
        self.program: Program = get_program(cfg.program_id)
        self.run_id = run_id or store.new_run(cfg.program_id, cfg.mode, asdict(cfg))
        self.dir = DATA_DIR / "runs" / self.run_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.provider = provider
        self.tokens_in = self.tokens_out = 0
        self.llm_calls: list[dict[str, Any]] = []
        self.t0 = time.perf_counter()
        self.state = "INIT"

    # ----------------------------------------------------------- helpers
    def emit(self, agent: str, etype: str, payload: dict[str, Any] | None = None) -> None:
        store.add_event(self.run_id, agent, etype, payload or {})

    def stage(self, name: str, status: str, **info: Any) -> None:
        self.state = name
        self.emit("orchestrator", "stage", {"stage": name, "status": status, **info})

    def check_budget(self) -> str | None:
        if time.perf_counter() - self.t0 > self.cfg.max_wall_seconds:
            return "wall-clock budget exhausted"
        if self.tokens_in + self.tokens_out > self.cfg.max_tokens:
            return "token budget exhausted"
        return None

    def verify_reference(self, expected_sha: str, where: str) -> None:
        now = self.program.source_sha256
        if now != expected_sha:
            raise ReferenceChanged(f"legacy reference modified ({where}): {expected_sha[:12]} -> {now[:12]}")

    def record_llm(self, role: str, resp) -> None:
        self.llm_calls.append({"role": role, "provider": resp.provider, "model": resp.model, "replayed": resp.replayed,
                               "input_tokens": resp.input_tokens, "output_tokens": resp.output_tokens,
                               "latency_ms": resp.latency_ms, "credits": resp.credits,
                               "session_id": resp.session_id})
        self.tokens_in += resp.input_tokens or 0
        self.tokens_out += resp.output_tokens or 0
        self.emit(role, "llm_call", self.llm_calls[-1])

    def make_provider(self) -> LLMProvider:
        if self.provider:
            return self.provider
        if self.cfg.mode == "seeded":
            sc = self.program.seeded()
            if not sc:
                raise LLMError(f"program '{self.program.id}' has no seeded scenario")
            base = self.program.modern_dir
            return ReplayProvider({
                "resurrect": ["```python\n" + (base / sc["resurrect"]).read_text() + "```"],
                "repair": [f"ROOT_CAUSE: {r['root_cause']}\n```python\n" + (base / r["file"]).read_text() + "```"
                           for r in sc["repairs"]],
            }, label="recorded-seeded-scenario")
        if self.cfg.mode == "reference":
            assert self.program.correct_impl
            return ReplayProvider({"resurrect": ["```python\n" + self.program.correct_impl.read_text() + "```"]},
                                  label="curated-reference-module")
        if self.cfg.mode == "kiro-repair":
            # Seeded defective candidate (bundled, labeled) + LIVE Kiro CLI repairs.
            sc = self.program.seeded()
            if not sc:
                raise LLMError(f"program '{self.program.id}' has no seeded scenario")
            live = provider_from_env()
            seeded = ReplayProvider({"resurrect": ["```python\n" + (self.program.modern_dir / sc["resurrect"]).read_text() + "```"]},
                                    label="seeded-defective-candidate")
            return _Split(seeded, live)
        return provider_from_env()

    def suite(self, seed: int, regression: list[str], heldout: bool = False) -> SuiteSpec:
        c = self.cfg
        return SuiteSpec(seed=seed, n_random=c.n_heldout_random if heldout else c.n_random,
                         n_boundary=c.n_boundary, n_sweep=c.n_sweep, n_relational=c.n_relational,
                         regression=regression)

    # ----------------------------------------------------------- main
    def run(self) -> dict[str, Any]:
        cfg = self.cfg
        outcome, reason = "ERROR", ""
        iterations: list[dict[str, Any]] = []
        repairs: list[dict[str, Any]] = []
        spec: dict[str, Any] = {}
        heldout: dict[str, Any] | None = None
        assumptions: list[str] = []
        final_validation: dict[str, Any] | None = None
        ex: Executor | None = None
        ref_sha = self.program.source_sha256
        self.reference_intact = True
        try:
            self.emit("orchestrator", "run_started", {
                "config": asdict(cfg), "seeded": cfg.mode == "seeded",
                "disclosure": (self.program.seeded() or {}).get("disclosure") if cfg.mode == "seeded" else None})
            ex = Executor(self.program, cfg.sandbox)

            self.stage("LEGACY", "started")
            _ = ex.compiled
            probe = ex.analysis.input.encode({f.name: ("DEP" if f.name.endswith("OP") else "S") if f.kind == "alnum" else 0
                                              for f in ex.analysis.input.fields})
            smoke = ex.run_legacy([probe])
            self.stage("LEGACY", "completed", source_sha256=ref_sha, compiler=ex.compiled.compiler,
                       sandbox=ex.sandbox.name, binary_sha256=sha(ex.compiled.binary.read_bytes()),
                       smoke_input=probe, smoke_output=smoke[0], source_lines=len(self.program.source.splitlines()))

            self.stage("ARCHAEOLOGY", "started")
            spec = Archaeologist().run(self.program)
            self.stage("ARCHAEOLOGY", "completed", n_rules=len(spec["rules"]), n_paragraphs=len(spec["paragraphs"]),
                       n_fields=len(spec["io_contract"]["input"]["fields"]) + len(spec["io_contract"]["output"]["fields"]),
                       reject_codes=spec["reject_codes"])
            store.put_artifact(self.run_id, "spec", spec)
            self.stage("SPECIFICATION", "completed", boundary_literals=len(spec["boundary_literals"]),
                       invariants=len(spec["invariants"]), metamorphic=len(spec["metamorphic_relations"]),
                       rounded_fractions=spec["rounded_fraction_literals"])

            self.stage("RESURRECTION", "started", mode=cfg.mode)
            provider = self.make_provider()
            code, resp, assumptions = Resurrection().run(self.program, spec, provider)
            self.record_llm("resurrection", resp)
            impl = self.dir / "impl_0.py"
            impl.write_text(code)
            store.put_artifact(self.run_id, "impl_0", code)
            self.stage("RESURRECTION", "completed", impl_sha256=sha(code), lines=len(code.splitlines()),
                       replayed=resp.replayed, assumptions=assumptions)

            regression: list[str] = []
            history: list[dict[str, Any]] = []
            seen_hashes = {sha(code)}
            cur_code = code
            for it in range(cfg.max_iterations + 1):
                bud = self.check_budget()
                if bud:
                    outcome, reason = "BUDGET_EXHAUSTED", bud
                    break
                self.stage("TESTING", "started", iteration=it)
                self.verify_reference(ref_sha, f"before testing iteration {it}")
                validation = AdversarialTesting().run(
                    ex, impl, self.suite(cfg.seed + it * 7919, regression),
                    lambda t, p, it=it: self.emit("adversarial-testing", t, {**p, "iteration": it}))
                self.verify_reference(ref_sha, f"after testing iteration {it}")
                final_validation = validation
                reg = [c for c in validation["per_case"] if c["origin"] == "regression"]
                rec = {"iteration": it, "impl_sha256": sha(cur_code), "n_cases": validation["n_cases"],
                       "n_mismatches": validation["n_mismatches"], "passed": validation["passed"],
                       "n_clusters": len(validation["clusters"]), "n_counterexamples": len(validation["counterexamples"]),
                       "regression_cases": len(reg), "regression_failures": sum(1 for c in reg if c["status"] != 0),
                       "seed": validation["suite"]["seed"], "wall_seconds": validation["wall_seconds"],
                       "mismatch_categories": validation["mismatch_categories"]}
                iterations.append(rec)
                store.put_artifact(self.run_id, f"validation_{it}", validation)
                self.stage("TESTING", "completed", **rec)
                if history and history[-1]["mismatches_after"] is None:
                    history[-1]["mismatches_after"] = validation["n_mismatches"]
                    repairs[-1]["mismatches_after"] = validation["n_mismatches"]
                    repairs[-1]["clusters_after"] = len(validation["clusters"])
                    repairs[-1]["passed_after"] = validation["passed"]
                if validation["passed"]:
                    outcome = "DEV_PASSED"
                    break
                if it == cfg.max_iterations:
                    outcome, reason = "UNRESOLVED", f"iteration cap {cfg.max_iterations} reached with failures"
                    break
                for c in validation["counterexamples"]:
                    if c["line"] not in regression:
                        regression.append(c["line"])
                for m in validation["sample_mismatches"]:
                    if m["line"] not in regression and len(regression) < 300:
                        regression.append(m["line"])
                self.stage("REPAIR", "started", iteration=it + 1, failing_clusters=len(validation["clusters"]))
                try:
                    rep = Repair().run(self.program, cur_code, validation, history, provider)
                except (CodeRejected, LLMError) as e:
                    outcome, reason = "UNRESOLVED", f"repair agent failed: {e}"
                    self.stage("REPAIR", "failed", iteration=it + 1, error=str(e))
                    break
                self.record_llm("repair", rep["response"])
                h = sha(rep["code"])
                if h in seen_hashes:
                    outcome, reason = "STAGNATED", "repair produced a previously seen implementation"
                    self.stage("REPAIR", "failed", iteration=it + 1, error=reason)
                    break
                seen_hashes.add(h)
                cur_code = rep["code"]
                impl = self.dir / f"impl_{it + 1}.py"
                impl.write_text(cur_code)
                store.put_artifact(self.run_id, f"impl_{it + 1}", cur_code)
                history.append({"iteration": it + 1, "root_cause": rep["root_cause"],
                                "mismatches_before": validation["n_mismatches"], "mismatches_after": None})
                rr = {"iteration": it + 1, "root_cause": rep["root_cause"], "diff": rep["diff"], "impl_sha256": h,
                      "mismatches_before": validation["n_mismatches"], "mismatches_after": None, "passed_after": None,
                      "clusters_before": len(validation["clusters"]), "clusters_after": None,
                      "counterexamples": validation["counterexamples"][:4], "replayed": rep["response"].replayed}
                repairs.append(rr)
                self.stage("REPAIR", "completed", **{k: v for k, v in rr.items() if k != "counterexamples"})

            if outcome == "DEV_PASSED":
                # Held-out evaluation: seed never used for generation shown to the repair agent.
                self.stage("VALIDATION", "started", heldout_seed=cfg.heldout_seed)
                self.verify_reference(ref_sha, "before held-out validation")
                heldout = AdversarialTesting().run(
                    ex, impl, self.suite(cfg.heldout_seed, [], heldout=True),
                    lambda t, p: self.emit("adversarial-testing", t, {**p, "phase": "heldout"}))
                store.put_artifact(self.run_id, "validation_heldout", heldout)
                self.stage("VALIDATION", "completed", n_cases=heldout["n_cases"], n_mismatches=heldout["n_mismatches"],
                           passed=heldout["passed"])
                outcome = "VALIDATED" if heldout["passed"] else "UNRESOLVED"
                reason = "" if heldout["passed"] else "held-out suite found failures not visible to the repair agent"
            self.verify_reference(ref_sha, "end of run")
            self.emit("orchestrator", "reference_verified", {"source_sha256": ref_sha, "unchanged": True})
        except ReferenceChanged as e:
            self.reference_intact = False
            outcome, reason = "ERROR", str(e)
            self.emit("orchestrator", "reference_modified", {"error": str(e)})
        except Exception as e:  # noqa: BLE001 - explicit failure state with persisted trace
            outcome, reason = "ERROR", f"{type(e).__name__}: {e}"
            self.emit("orchestrator", "error", {"error": reason, "trace": traceback.format_exc()[-1500:]})

        self.state = outcome
        run_info = {
            "run_id": self.run_id, "program_id": cfg.program_id, "mode": cfg.mode, "outcome": outcome, "reason": reason,
            "config": asdict(cfg), "iterations": iterations, "repairs": repairs, "assumptions": assumptions,
            "llm_calls": self.llm_calls, "tokens": {"input": self.tokens_in, "output": self.tokens_out},
            "wall_seconds": round(time.perf_counter() - self.t0, 3),
            "sandbox": ex.sandbox.name if ex else None,
            "exec_records": [r.to_json() for r in ex.records] if ex else [],
            "reference_sha256": ref_sha, "reference_intact": self.reference_intact,
            "seeded_disclosure": ((self.program.seeded() or {}).get("disclosure") if cfg.mode == "seeded" else
                                  "The starting implementation is the bundled seeded candidate with catalogued defects "
                                  "injected on purpose; every repair in this run was generated live by Kiro CLI."
                                  if cfg.mode == "kiro-repair" else None),
            "injected_defects": ((self.program.seeded() or {}).get("injected_defects")
                                 if cfg.mode in ("seeded", "kiro-repair") else None),
        }
        try:
            self.stage("AUDIT", "started")
            report = build_report(self.program, run_info, spec, final_validation, heldout)
            store.put_artifact(self.run_id, "report", report)
            (self.dir / "report.json").write_text(json.dumps(report, indent=2, default=str))
            self.stage("AUDIT", "completed", label=report["status"]["label"])
        except Exception as e:  # noqa: BLE001
            self.emit("auditor", "error", {"error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1500:]})
            report = None
        store.finish_run(self.run_id, outcome, {"outcome": outcome, "reason": reason,
                                                 "iterations": len(iterations), "repairs": len(repairs),
                                                 "wall_seconds": run_info["wall_seconds"]})
        self.emit("orchestrator", "run_finished", {"outcome": outcome, "reason": reason})
        return {"run_id": self.run_id, "outcome": outcome, "reason": reason, "report": report}
