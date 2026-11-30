import pytest
from fastapi.testclient import TestClient

from necro.api.app import app

c = TestClient(app)


def test_ui_endpoints_exist(seeded_run):
    o, _ = seeded_run
    assert c.get("/api/health").json()["status"] == "ok"
    assert {p["id"] for p in c.get("/api/programs").json()} >= {"banking", "inventory"}
    d = c.get("/api/programs/banking").json()
    assert d["spec"]["io_contract"]["input"]["width"] == 30 and d["seeded"]["injected_defects"] == ["D01", "D05"]
    for path in (f"/api/runs/{o.run_id}", f"/api/runs/{o.run_id}/events", f"/api/runs/{o.run_id}/report",
                 f"/api/runs/{o.run_id}/report.md", f"/api/runs/{o.run_id}/artifacts/validation_0?view=ghost",
                 "/api/runs", "/api/benchmarks"):
        assert c.get(path).status_code == 200, path
    g = c.get(f"/api/runs/{o.run_id}/artifacts/validation_0?view=ghost").json()
    assert len(g["rows"]) == g["n_cases"] and g["columns"][:3] == ["origin", "status", "cluster"]


def test_contract_endpoint():
    j = c.get("/api/programs/banking/contract").json()
    assert j["request"]["required"] == ["op", "cat", "bal", "amt", "days"]
    assert set(j["response"]["required"]) == {"status", "reason", "bal", "fee", "interest"}


def test_dual_execution_and_modern_endpoint():
    inp = {"op": "WDR", "cat": "P", "bal": "2.00", "amt": "300.00", "days": "0"}
    seeded = c.post("/api/execute", json={"program_id": "banking", "input": inp, "implementation": "seeded"}).json()
    assert not seeded["match"] and "fee" in seeded["mismatch"]["diff_fields"]
    ref = c.post("/api/execute", json={"program_id": "banking", "input": inp, "implementation": "reference"}).json()
    assert ref["match"] and ref["legacy"]["fields"]["fee"] == "0.75"
    assert c.post("/api/modern/banking/process", json=inp).json()["fee"] == "0.75"


def test_run_id_and_impl_selector_validation():
    assert c.get("/api/no/such/route").status_code == 404
    assert c.get("/api/runs/not-a-run").status_code == 400
    body = {"program_id": "banking", "input": {"op": "DEP", "cat": "S", "bal": "1", "amt": "1", "days": "0"}}
    for bad in ("../../etc/passwd", "run:../x:0", "run:20250101-000000-abcdef:9", "other"):
        assert c.post("/api/execute", json={**body, "implementation": bad}).status_code == 404


def test_run_start_validation():
    assert c.post("/api/runs", json={"program_id": "nope"}).status_code == 404
    assert c.post("/api/runs", json={"program_id": "banking", "mode": "bogus"}).status_code == 422
    assert c.post("/api/runs", json={"program_id": "banking", "max_iterations": 99}).status_code == 422


def test_upload_validation():
    assert c.post("/api/programs", json={"id": "Bad Id!", "source": "x"}).status_code == 400
    r = c.post("/api/programs", json={"id": "badprog", "source": "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. X.\n"})
    assert r.status_code == 422 and "contract" in r.json()["detail"].lower()
    assert c.post("/api/programs", json={"id": "banking", "source": "x"}).status_code == 400


def test_events_after_filter(seeded_run):
    o, _ = seeded_run
    all_ev = c.get(f"/api/runs/{o.run_id}/events").json()
    tail = c.get(f"/api/runs/{o.run_id}/events", params={"after": 10}).json()
    assert tail == [e for e in all_ev if e["seq"] > 10]


def test_stream_frames_ordered(seeded_run):
    o, _ = seeded_run
    with c.stream("GET", f"/api/runs/{o.run_id}/stream") as r:
        text = "".join(r.iter_text())
    ids = [int(l[4:]) for l in text.splitlines() if l.startswith("id: ")]
    assert ids == sorted(ids) and ids[0] == 1 and "event: run_finished" in text
