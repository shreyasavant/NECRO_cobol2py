"""Public demo mode (PUBLIC_DEMO=true) acceptance tests. Every result comes from real execution."""
import hashlib
import json
import time

import pytest
from fastapi.testclient import TestClient

from necro import public
from necro.api.app import build_app
from necro.programs import ROOT


@pytest.fixture()
def pub(monkeypatch):
    """Fresh public app with a fresh in-memory store; settings re-read from the environment."""
    def make(**env):
        for k, v in env.items():
            monkeypatch.setenv(k, str(v))
        public.reload_settings()
        monkeypatch.setattr(public, "STORE", public.Store())
        monkeypatch.setattr(public, "LIMITER", public.RateLimiter())
        c = TestClient(build_app(True))
        for _ in range(200):
            if c.get("/readyz").status_code == 200:
                break
            time.sleep(0.1)
        return c
    yield make
    public.reload_settings()


def wait(c, rid, timeout=120):
    t = time.time()
    while time.time() - t < timeout:
        v = c.get(f"/api/runs/{rid}").json()
        if not v["busy"] and v["status"] not in ("queued", "testing", "repairing"):
            return v
        time.sleep(0.2)
    raise AssertionError("run did not finish")


def ip(n):
    return {"X-Forwarded-For": f"203.0.113.{n}"}


def test_health_ready_config_and_dev_routes_absent(pub):
    c = pub()
    assert c.get("/healthz").json() == {"status": "ok"}
    r = c.get("/readyz").json()
    assert r["ready"] and set(r["programs"]) == {"banking", "inventory"}
    cfg = c.get("/api/config").json()
    assert cfg["public_demo"] and cfg["live_kiro_enabled"] is False and cfg["max_test_cases"] == 4000
    assert c.get("/api/runs").status_code in (404, 405)          # no run listing
    assert c.post("/api/programs", json={"id": "x", "source": "y"}).status_code in (404, 405)  # no uploads
    assert c.get("/api/runs/20261130-000000-abcdef/artifacts/spec").status_code == 404
    assert c.get("/api/no/such").status_code == 404


def test_guided_flow_real_execution_reviewed_repair_and_report(pub):
    """Acceptance 1-5: no credentials; real COBOL+Python outputs; discrepancy found and minimized; reviewed patch
    selected by execution and applied; independent re-tests; report with inputs, outputs, hashes, seeds, counts."""
    c = pub()
    rid = c.post("/api/runs", json={"program_id": "banking"}, headers=ip(1)).json()["run_id"]
    assert len(rid) >= 32
    v = wait(c, rid)
    assert v["status"] == "mismatch_found" and v["examples"]["n"] == 15
    dev = v["validations"][0]
    assert dev["n_cases"] > 3000 and dev["n_mismatches"] > 0 and dev["counterexamples"]
    ce = dev["counterexamples"][0]
    assert ce["legacy_line"] != ce["modern_line"] and ce["final_complexity"] <= ce["original_complexity"]
    # the shown counterexample really fails: re-execute it through the public execute endpoint
    ex = c.post("/api/execute", json={"program_id": "banking", "version": "candidate", "input": ce["input"]}, headers=ip(1)).json()
    assert ex["match"] is False and ex["legacy"]["line"] == ce["legacy_line"]
    steps = 0
    while v["next_repair"]:
        assert c.post(f"/api/runs/{rid}/repair", json={}, headers=ip(1)).status_code == 202
        v = wait(c, rid)
        rep = v["repairs"][-1]
        assert rep["kind"] == "pre-reviewed" and "Not live AI" in rep["provenance"]
        best = max(s["resolves"] for s in rep["selection"])
        assert next(s for s in rep["selection"] if s["defect"] == rep["fixes_defect"])["resolves"] == best
        assert rep["diff"].startswith("--- a/candidate.py")
        steps += 1
    assert v["status"] == "validated" and steps == 2
    kinds = [s["kind"] for s in v["validations"]]
    assert kinds == ["development", "regression+development", "held-out", "regression+development", "held-out"]
    assert all(s["regression"]["failed"] == 0 for s in v["validations"][-2:])
    r = c.get(f"/api/runs/{rid}/report")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    j = r.json()
    assert j["status"]["label"] == "Behaviorally validated on executed tests" and "Not a proof" in j["status"]["claim"]
    assert j["seeds"] == {"development": 1, "heldout": 777002}
    assert j["program"]["cobol_sha256"] == hashlib.sha256((ROOT / j["program"]["cobol_file"]).read_bytes()).hexdigest()
    for k, ver in j["versions"].items():
        assert ver["sha256"] == hashlib.sha256((ROOT / ver["file"]).read_bytes()).hexdigest(), k
    assert j["totals"]["executed_cases"] == sum(s["n_cases"] for s in j["suites"]) + 15
    assert j["suites"][0]["counterexamples"][0]["input"] and j["suites"][0]["counterexamples"][0]["legacy_line"]
    assert j["live_ai"] is None and j["limitations"]


def test_execute_validation_and_allowlist(pub):
    c = pub()
    base = {"op": "DEP", "cat": "S", "bal": "100.00", "amt": "5.00", "days": "0"}
    ok = c.post("/api/execute", json={"program_id": "banking", "version": "reference", "input": base}).json()
    assert ok["match"] and ok["legacy"]["fields"]["bal"] == "105.00" and ok["modern"]["fields"]["bal"] == "105.00"
    bad_num = c.post("/api/execute", json={"program_id": "banking", "version": "reference", "input": {**base, "bal": "abc"}}).json()
    assert bad_num["legacy"]["fields"]["reason"] == "R07" and bad_num["match"]
    for bad in ({"version": "../../etc/passwd"}, {"version": "seeded"}, {"program_id": "uploaded_prog"}):
        assert c.post("/api/execute", json={"program_id": "banking", "version": "reference", "input": base, **bad}).status_code == 404
    for inp in ({**base, "extra": "1"}, {**base, "op": "DEPX"}, {**base, "cat": "é"}, {**base, "bal": "1" * 40},
                {k: v for k, v in base.items() if k != "amt"}):
        assert c.post("/api/execute", json={"program_id": "banking", "version": "reference", "input": inp}).status_code == 422
    assert c.post("/api/execute", json={"program_id": "banking", "version": "reference", "input": base, "shell": "ls"}).status_code == 422


def test_run_ids_are_capabilities(pub):
    c = pub()
    for rid in ("x", "..%2F..%2Fetc", "a" * 100, "A" * 32, "%00" * 12):
        r = c.get(f"/api/runs/{rid}")
        assert r.status_code == 404 and "status" not in r.text
    a = c.post("/api/runs", json={"program_id": "inventory"}, headers=ip(2)).json()["run_id"]
    wait(c, a)
    b = c.post("/api/runs", json={"program_id": "inventory"}, headers=ip(3)).json()["run_id"]
    assert a != b and len(set(a) - set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")) == 0
    wait(c, b)


def test_one_run_per_visitor_and_global_busy(pub):
    c = pub(MAX_CONCURRENT_JOBS=1)
    a = c.post("/api/runs", json={"program_id": "banking"}, headers=ip(10))
    assert a.status_code == 202
    again = c.post("/api/runs", json={"program_id": "banking"}, headers=ip(10))
    assert again.status_code == 429 and "in progress" in again.json()["detail"]
    other = c.post("/api/runs", json={"program_id": "banking"}, headers=ip(11))
    assert other.status_code == 503 and other.headers.get("retry-after")
    wait(c, a.json()["run_id"])


def test_rate_limits_are_separate(pub):
    c = pub(RATE_RUNS_PER_MIN=1, RATE_EXECUTES_PER_MIN=2)
    rid = c.post("/api/runs", json={"program_id": "inventory"}, headers=ip(20)).json()["run_id"]
    wait(c, rid)
    assert c.post("/api/runs", json={"program_id": "inventory"}, headers=ip(20)).status_code == 429
    body = {"program_id": "inventory", "version": "reference",
            "input": {"op": "ADJ", "onhand": "1", "reserved": "0", "qty": "1", "reorder": "0", "price": "0.00", "dest": "0"}}
    assert [c.post("/api/execute", json=body, headers=ip(20)).status_code for _ in range(3)] == [200, 200, 429]
    assert c.post(f"/api/runs/{rid}/repair", json={}, headers=ip(20)).status_code in (202, 409)  # repair bucket independent


def test_repair_guards(pub):
    c = pub()
    rid = c.post("/api/runs", json={"program_id": "inventory"}, headers=ip(30)).json()["run_id"]
    wait(c, rid)
    assert c.post(f"/api/runs/{rid}/repair", json={"kind": "kiro"}, headers=ip(30)).status_code == 403
    assert c.post(f"/api/runs/{rid}/repair", json={"kind": "shell"}, headers=ip(30)).status_code == 422


def test_timeout_is_explicit(pub, monkeypatch):
    c = pub()
    from necro.verification import engine

    def boom(self, default=30.0):
        raise engine.JobTimeout("job wall-clock budget exhausted")
    monkeypatch.setattr(engine.Executor, "timeout", boom)
    rid = c.post("/api/runs", json={"program_id": "banking"}, headers=ip(40)).json()["run_id"]
    v = wait(c, rid)
    assert v["status"] == "timeout" and v["validations"] == [] and "No result" in v["error"]
    assert v["label"] == "Timed out: no result" and v["next_repair"] is None
    assert c.get(f"/api/runs/{rid}/report").json()["status"]["code"] == "timeout"


def test_body_limit_and_security_headers(pub):
    c = pub()
    r = c.post("/api/runs", content=b"{" + b" " * 20000 + b"}", headers={"content-type": "application/json"})
    assert r.status_code == 413
    h = c.get("/api/config").headers
    assert h["x-content-type-options"] == "nosniff" and "frame-ancestors 'none'" in h["content-security-policy"]


def test_no_secrets_in_public_responses(pub, monkeypatch):
    monkeypatch.setenv("KIRO_API_KEY", "ksk-public-SECRET-987654")
    c = pub()
    rid = c.post("/api/runs", json={"program_id": "inventory"}, headers=ip(50)).json()["run_id"]
    wait(c, rid)
    blob = "".join(c.get(u).text for u in ("/api/config", "/api/health", "/readyz", "/api/programs", "/api/programs/banking",
                                           f"/api/runs/{rid}", f"/api/runs/{rid}/report", f"/api/runs/{rid}/events?format=json"))
    assert "SECRET-987654" not in blob and "/Users/" not in blob and "/private/var" not in blob


def test_sse_reconnect_and_final_state(pub):
    c = pub()
    rid = c.post("/api/runs", json={"program_id": "inventory"}, headers=ip(60)).json()["run_id"]
    wait(c, rid)
    full = c.get(f"/api/runs/{rid}/events").text
    ids = [int(l[4:]) for l in full.splitlines() if l.startswith("id: ")]
    assert ids == list(range(1, len(ids) + 1)) and "event: end" in full
    tail = c.get(f"/api/runs/{rid}/events", headers={"Last-Event-ID": str(ids[-3])}).text
    assert [int(l[4:]) for l in tail.splitlines() if l.startswith("id: ")] == ids[-2:]
    assert json.loads(full.strip().splitlines()[-1][6:])["status"] == c.get(f"/api/runs/{rid}").json()["status"]
