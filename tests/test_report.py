import json

from necro import store
from necro.reports.builder import LABELS, LIMITATIONS, mutation_artifact, to_markdown


def test_limitations_always_present(seeded_run, reference_run):
    for _, res in (seeded_run, reference_run):
        assert res["report"]["limitations"] == LIMITATIONS and len(LIMITATIONS) >= 3


def test_status_labels_fixed(seeded_run):
    r = seeded_run[1]["report"]
    assert r["status"]["label"] == "Behaviorally validated on executed tests" == LABELS["VALIDATED"]
    assert "formal" in r["status"]["claim"].lower() and "not formal verification" in r["status"]["claim"].lower()


def test_no_formal_proof_claims(seeded_run):
    text = (json.dumps(seeded_run[1]["report"]) + to_markdown(seeded_run[1]["report"])).lower()
    for bad in ("formally verified", "proven correct", "mathematically proven", "provably"):
        assert bad not in text


def test_seeded_runs_are_disclosed(seeded_run):
    s = seeded_run[1]["report"]["seeded_scenario"]
    assert s and "NOT spontaneous" in s["disclosure"] and s["injected_defects"] == ["D01", "D05"]
    assert "Seeded demonstration" in to_markdown(seeded_run[1]["report"])


def test_seeded_disclosure_only_when_seeded(reference_run):
    assert reference_run[1]["report"]["seeded_scenario"] is None


def test_total_tests_is_sum_of_artifacts(seeded_run):
    o, res = seeded_run
    total = sum(store.get_artifact(o.run_id, f"validation_{i['iteration']}")["n_cases"] for i in res["report"]["iterations"])
    total += store.get_artifact(o.run_id, "validation_heldout")["n_cases"]
    assert res["report"]["metrics"]["tests_generated_total"] == total


def test_replayed_calls_report_no_tokens(seeded_run):
    m = seeded_run[1]["report"]["metrics"]
    assert m["llm_calls_live"] == 0 and m["llm_calls_replayed"] == 3
    assert m["tokens_input"] is None and m["tokens_output"] is None and m["estimated_cost_usd"] is None


def test_missing_mutation_artifact_is_null():
    assert mutation_artifact("no_such_program") is None


def test_disk_and_store_reports_match(seeded_run):
    from necro.programs import DATA_DIR
    o, res = seeded_run
    disk = json.loads((DATA_DIR / "runs" / o.run_id / "report.json").read_text())
    assert disk == json.loads(json.dumps(store.get_artifact(o.run_id, "report"), default=str))


def test_reference_change_never_validated(monkeypatch):
    from conftest import fast_cfg
    from necro.orchestrator import Orchestrator
    from necro.programs import Program
    n = {"c": 0}

    def fake(self):
        n["c"] += 1
        return "a" * 64 if n["c"] < 4 else "c" * 64
    monkeypatch.setattr(Program, "source_sha256", property(fake))
    res = Orchestrator(fast_cfg(mode="reference")).run()
    assert res["report"]["status"]["outcome"] != "VALIDATED"
