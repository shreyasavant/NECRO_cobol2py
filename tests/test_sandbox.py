import json
import textwrap

from necro.sandbox.runner import DockerSandbox, LocalSandbox, MAX_OUTPUT_BYTES


def _impl(tmp_path, body):
    f = tmp_path / "impl.py"
    f.write_text("from decimal import Decimal\n" + textwrap.dedent(body))
    return f


def test_exec_records_name_backend(tmp_path):
    sb = LocalSandbox()
    r = sb.run_python(_impl(tmp_path, "def process(req):\n    return {'x': 1}\n"), [{"a": "1"}])
    assert r.record.backend == "local" and r.record.kind == "python" and r.record.returncode == 0
    assert json.loads(r.lines[0]) == {"x": 1}


def test_local_sandbox_blocks_network_and_writes(tmp_path):
    sb = LocalSandbox()
    if not sb._seatbelt:
        import pytest
        pytest.skip("seatbelt not available")
    target = tmp_path / "outside.txt"
    f = _impl(tmp_path, f"""
    import socket
    def process(req):
        res = {{}}
        try:
            socket.create_connection(("1.1.1.1", 80), timeout=2); res["net"] = "connected"
        except Exception as e:
            res["net"] = "blocked"
        try:
            open({str(target)!r}, "w").write("x"); res["write"] = "written"
        except Exception:
            res["write"] = "blocked"
        return res
    """)
    out = json.loads(sb.run_python(f, [{}]).lines[0])
    assert out == {"net": "blocked", "write": "blocked"} and not target.exists()


def test_timeout_kills_process_group(tmp_path):
    sb = LocalSandbox()
    f = _impl(tmp_path, "def process(req):\n    while True:\n        pass\n")
    r = sb.run_python(f, [{}], timeout=1.5)
    assert r.record.timed_out and r.record.duration_ms < 6000


def test_output_is_capped(tmp_path):
    sb = LocalSandbox()
    f = _impl(tmp_path, "def process(req):\n    return {'big': 'x' * (MAX + 1000)}\n".replace("MAX", str(MAX_OUTPUT_BYTES)))
    r = sb.run_python(f, [{}])
    assert r.record.truncated


def test_docker_command_flags(tmp_path):
    argv = DockerSandbox()._base([(str(tmp_path), "/work", "ro")])
    joined = " ".join(argv)
    for flag in ("--network none", "--read-only", "--cap-drop ALL", "no-new-privileges", "--pids-limit 64",
                 "--user 10001:10001", "--memory 256m"):
        assert flag in joined
    assert joined.endswith(":/work:ro")


import pytest  # noqa: E402


@pytest.mark.skipif(not DockerSandbox.available(), reason="necro-sandbox image not built (make sandbox-image)")
def test_docker_isolation_enforced(tmp_path):
    sb = DockerSandbox()
    f = _impl(tmp_path, """
    import socket, os
    def process(req):
        res = {"uid": os.getuid()}
        try:
            socket.create_connection(("1.1.1.1", 80), timeout=2); res["net"] = "connected"
        except Exception:
            res["net"] = "blocked"
        try:
            open("/etc/necro-test", "w").write("x"); res["write"] = "written"
        except Exception:
            res["write"] = "blocked"
        return res
    """)
    r = sb.run_python(f, [{}])
    out = json.loads(r.lines[0])
    assert out == {"uid": 10001, "net": "blocked", "write": "blocked"} and r.record.backend == "docker"
