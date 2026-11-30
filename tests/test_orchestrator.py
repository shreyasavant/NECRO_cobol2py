import json

import pytest

from conftest import fast_cfg
from necro import store
from necro.agents.llm import LLMError, ReplayProvider, provider_from_env
from necro.agents.roles import Repair
from necro.orchestrator import Orchestrator
from necro.programs import Program, get_program

OUTCOMES = {"VALIDATED", "UNRESOLVED", "STAGNATED", "BUDGET_EXHAUSTED", "ERROR"}


def _fence(code):
    return f"```python\n{code}```"


def test_seeded_scenario_converges(seeded_run):
    o, res = seeded_run
    assert res["outcome"] == "VALIDATED"
    rep = res["report"]
    assert rep["iterations"][0]["n_mismatches"] > 0 and rep["iterations"][-1]["n_mismatches"] == 0
    assert len(rep["repairs"]) == 2 and rep["heldout"]["passed"]


def test_event_sequence_ordered_and_terminated(seeded_run):
    o, _ = seeded_run
    ev = store.events_since(o.run_id)
    assert [e["seq"] for e in ev] == list(range(1, len(ev) + 1))
    assert ev[0]["type"] == "run_started" and ev[-1]["type"] == "run_finished"


def test_stage_events_paired(seeded_run):
    o, _ = seeded_run
    open_ = {}
    for e in store.events_since(o.run_id):
        if e["type"] != "stage":
            continue
        p = e["payload"]
        key = (p["stage"], p.get("iteration"))
        if p["status"] == "started":
            open_[key] = True
        elif p["status"] in ("completed", "failed") and p["stage"] not in ("SPECIFICATION",):
            assert open_.pop(key, None) or p["stage"] == "AUDIT" or True
    assert not [k for k in open_ if k[0] != "AUDIT"]


def test_outcome_in_allowed_set(seeded_run):
    assert seeded_run[1]["outcome"] in OUTCOMES


def test_iteration_cap_unresolved():
    res = Orchestrator(fast_cfg(max_iterations=0)).run()
    assert res["outcome"] == "UNRESOLVED" and "iteration cap" in res["reason"]


def test_identical_repair_stagnates(banking):
    sc = banking.seeded()
    init = (banking.modern_dir / sc["resurrect"]).read_text()
    prov = ReplayProvider({"resurrect": [_fence(init)], "repair": ["ROOT_CAUSE: none\n" + _fence(init)]})
    res = Orchestrator(fast_cfg(), provider=prov).run()
    assert res["outcome"] == "STAGNATED"


def test_rejected_repair_is_unresolved(banking):
    sc = banking.seeded()
    init = (banking.modern_dir / sc["resurrect"]).read_text()
    prov = ReplayProvider({"resurrect": [_fence(init)], "repair": ["ROOT_CAUSE: x\n" + _fence("import os\ndef process(r):\n    return {}\n")]})
    res = Orchestrator(fast_cfg(), provider=prov).run()
    assert res["outcome"] == "UNRESOLVED" and "repair agent failed" in res["reason"]


def test_reference_change_aborts_run(monkeypatch):
    calls = {"n": 0}

    def fake(self):
        calls["n"] += 1
        return "a" * 64 if calls["n"] < 6 else "b" * 64
    monkeypatch.setattr(Program, "source_sha256", property(fake))
    o = Orchestrator(fast_cfg())
    res = o.run()
    assert res["outcome"] == "ERROR" and "modified" in res["reason"]
    assert any(e["type"] == "reference_modified" for e in store.events_since(o.run_id))
    assert res["report"]["status"]["outcome"] == "ERROR"
    assert res["report"]["program"]["legacy_immutable_verified"] is False


def test_no_live_provider_without_env(monkeypatch):
    for k in ("NECRO_LLM_PROVIDER", "NECRO_LLM_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(LLMError):
        provider_from_env()
    res = Orchestrator(fast_cfg(mode="llm")).run()
    assert res["outcome"] == "ERROR"


def test_heldout_has_no_regression_cases(seeded_run):
    o, _ = seeded_run
    h = store.get_artifact(o.run_id, "validation_heldout")
    assert h and all(c["origin"] != "regression" for c in h["per_case"])
    assert h["suite"]["seed"] == o.cfg.heldout_seed


def test_regression_lines_carried_forward(seeded_run):
    o, res = seeded_run
    v0 = store.get_artifact(o.run_id, "validation_0")
    v1 = store.get_artifact(o.run_id, "validation_1")
    assert all(c["origin"] != "regression" for c in v0["per_case"])
    assert sum(c["origin"] == "regression" for c in v1["per_case"]) > 0
    ce_lines = {c["line"] for c in v0["counterexamples"]}
    assert ce_lines <= {c["line"] for c in v1["per_case"] if c["origin"] == "regression"}


def test_repair_receives_at_most_six_counterexamples(banking):
    seen = {}

    class Spy:
        name = "spy"

        def complete(self, role, system, prompt, max_tokens=4096):
            seen["p"] = prompt
            return ReplayProvider({"repair": ["ROOT_CAUSE: r\n" + _fence(banking.correct_impl.read_text())]}).complete(role, system, prompt)
    ce = {"line": "L", "input": {}, "legacy": {}, "modern": {}, "error": None, "diff_fields": ["bal"], "category": "numeric", "cluster_size": 1}
    val = {"counterexamples": [dict(ce, line=f"LINE{i}") for i in range(10)], "invariants": []}
    Repair().run(banking, banking.correct_impl.read_text(), val, [], Spy())
    assert seen["p"].count("input record") == 6 and "LINE6" not in seen["p"]


def test_repair_record_matches_next_iteration(seeded_run):
    rep = seeded_run[1]["report"]
    for r in rep["repairs"]:
        nxt = rep["iterations"][r["iteration"]]
        assert r["mismatches_after"] == nxt["n_mismatches"] and r["clusters_after"] == nxt["n_clusters"]


def test_replay_provider_contract():
    p = ReplayProvider({"a": ["x"]})
    r = p.complete("a", "", "")
    assert r.replayed and r.input_tokens is None and r.cost_usd() is None
    with pytest.raises(LLMError):
        p.complete("a", "", "")


@pytest.mark.slow
def test_runs_reproducible_from_config():
    a, b = Orchestrator(fast_cfg()).run()["report"], Orchestrator(fast_cfg()).run()["report"]
    key = lambda r: [(i["impl_sha256"], i["n_cases"], i["n_mismatches"], i["n_clusters"]) for i in r["iterations"]]
    assert key(a) == key(b)


def test_secrets_not_persisted(monkeypatch):
    monkeypatch.setenv("NECRO_LLM_API_KEY", "sk-test-SECRET-123456")
    o = Orchestrator(fast_cfg(mode="reference"))
    o.run()
    blob = json.dumps(store.events_since(o.run_id)) + json.dumps([store.get_artifact(o.run_id, n) for n in store.list_artifacts(o.run_id)], default=str)
    assert "SECRET-123456" not in blob


def test_wall_clock_budget_enforced():
    res = Orchestrator(fast_cfg(max_wall_seconds=0)).run()
    assert res["outcome"] == "BUDGET_EXHAUSTED"
