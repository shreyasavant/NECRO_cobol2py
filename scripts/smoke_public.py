#!/usr/bin/env python3
"""End-to-end smoke test of a running NECRO public deployment (stdlib only).

usage: scripts/smoke_public.py https://<host>     (or http://localhost:8000)

Checks: health/ready, config (public mode, live Kiro off), dual execution of COBOL vs Python on one input,
a verification run that finds a discrepancy, reviewed repairs until validated, the downloadable report, and
that development-only routes are absent. Exits non-zero on the first failure.
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")


def call(method, path, body=None, expect=(200,)):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    if status not in expect:
        sys.exit(f"FAIL {method} {path}: HTTP {status} {raw[:300]!r}")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw.decode("utf-8", "replace")


def wait_run(rid, limit=600):
    t = time.time()
    while time.time() - t < limit:
        v = call("GET", f"/api/runs/{rid}")
        if not v["busy"] and v["status"] not in ("queued", "testing", "repairing"):
            return v
        time.sleep(1)
    sys.exit("FAIL run did not finish in time")


def main() -> None:
    t0 = time.time()
    for _ in range(120):
        try:
            if call("GET", "/readyz", expect=(200, 503)).get("ready"):
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)
    print("ready:", call("GET", "/readyz"))
    cfg = call("GET", "/api/config")
    assert cfg["public_demo"] is True and cfg["live_kiro_enabled"] is False, cfg
    assert set(cfg["programs"]) >= {"banking"}, cfg
    for path, method in (("/api/runs", "GET"), ("/api/programs", "POST")):
        call(method, path, {} if method == "POST" else None, expect=(404, 405, 422))
    inp = {"op": "WDR", "cat": "P", "bal": "670.00", "amt": "1000.00", "days": "0"}
    cand = call("POST", "/api/execute", {"program_id": "banking", "version": "candidate", "input": inp})
    ref = call("POST", "/api/execute", {"program_id": "banking", "version": "reference", "input": inp})
    assert cand["legacy"]["fields"]["fee"] == "0.83" and cand["modern"]["fields"]["fee"] == "0.82" and not cand["match"], cand
    assert ref["match"], ref
    print(f"dual execution ok (sandbox {cand['sandbox']}): COBOL fee 0.83, seeded Python 0.82, reference 0.83")
    rid = call("POST", "/api/runs", {"program_id": "banking"}, expect=(202,))["run_id"]
    v = wait_run(rid)
    assert v["status"] == "mismatch_found", (v["status"], v.get("error"))
    dev = v["validations"][0]
    print(f"run: {dev['n_cases']} cases, {dev['n_mismatches']} mismatches, counterexamples "
          f"{[c['line'] for c in dev['counterexamples']]} in {dev['wall_seconds']} s")
    while v["next_repair"]:
        call("POST", f"/api/runs/{rid}/repair", {}, expect=(202,))
        v = wait_run(rid)
        r = v["repairs"][-1]
        print(f"reviewed fix {r['fixes_defect']} -> {v['status']} {r['result']}")
    assert v["status"] == "validated", (v["status"], v.get("error"))
    rep = call("GET", f"/api/runs/{rid}/report")
    assert rep["status"]["label"] == "Behaviorally validated on executed tests" and rep["seeds"] and rep["program"]["cobol_sha256"]
    print(f"report ok: {rep['totals']} ; total smoke time {time.time() - t0:.1f} s")
    html = call("GET", "/")
    assert "<div id=\"root\"" in html or "id=root" in html, "SPA not served"
    print("SMOKE PASS")


if __name__ == "__main__":
    main()
