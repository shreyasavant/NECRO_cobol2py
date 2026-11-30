import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _server():
    spec = importlib.util.spec_from_file_location("necro_mcp", ROOT / "mcp-server" / "server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_generate_report_matches_api(seeded_run):
    from fastapi.testclient import TestClient
    from necro.api.app import app
    o, _ = seeded_run
    m = _server()
    via_mcp = json.loads(m.generate_report(o.run_id))
    via_api = TestClient(app).get(f"/api/runs/{o.run_id}/report").json()
    assert via_mcp == json.loads(json.dumps(via_api))
    assert "Resurrection Report" in m.generate_report(o.run_id, "markdown")


def test_tools_registered_and_errors_are_structured():
    import asyncio
    m = _server()
    names = {t.name for t in asyncio.run(m.mcp.list_tools())}
    assert names == {"compile_cobol", "execute_legacy", "execute_modern", "run_differential_tests",
                     "get_counterexamples", "inspect_specification", "get_execution_trace", "generate_report"}
    assert "error" in json.loads(m.inspect_specification("nope"))
    assert json.loads(m.execute_legacy("banking", {"op": "DEP", "cat": "S", "bal": "1.00", "amt": "2.00", "days": "0"}))["legacy"]["fields"]["bal"] == "3.00"
