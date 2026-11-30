import hashlib
import shutil

import pytest

from necro.sandbox.runner import SandboxError
from necro.verification.engine import Executor, compare
from necro.verification.mutation import _example_record


@pytest.mark.parametrize("pid", ["banking", "inventory"])
def test_bundled_examples_match_cobol(pid):
    from necro.programs import get_program
    p = get_program(pid)
    ex = Executor(p)
    lines = [p.analysis.input.encode(_example_record(p, e)) for e in p.examples()]
    leg = ex.run_legacy(lines)
    assert not compare(ex, lines, leg, ex.run_modern(p.correct_impl, lines), [""] * len(lines))


def test_compile_is_content_addressed(banking, tmp_path, bex):
    a = bex.sandbox.compile_cobol(banking.cobol_path)
    b = bex.sandbox.compile_cobol(banking.cobol_path)
    assert a.binary == b.binary
    copy = tmp_path / "banking.cbl"
    copy.write_text(banking.source + "\n      *> changed\n")
    c = bex.sandbox.compile_cobol(copy)
    assert c.binary != a.binary and c.source_sha256 != a.source_sha256


def test_failed_execution_raises_not_partial(banking, monkeypatch):
    ex = Executor(banking)
    real = ex.sandbox.run_cobol

    def short(prog, lines, timeout=30):
        r = real(prog, lines[:-1], timeout)
        return r
    monkeypatch.setattr(ex.sandbox, "run_cobol", short)
    line = banking.analysis.input.encode({"IN-OP": "DEP", "IN-CAT": "S", "IN-BAL": 1, "IN-AMT": 2, "IN-DAYS": 0})
    line2 = banking.analysis.input.encode({"IN-OP": "DEP", "IN-CAT": "C", "IN-BAL": 1, "IN-AMT": 3, "IN-DAYS": 0})
    with pytest.raises(SandboxError):
        ex.run_legacy([line, line2])


def test_hash_tracks_source_bytes(banking):
    assert banking.source_sha256 == hashlib.sha256(banking.cobol_path.read_bytes()).hexdigest()


def test_legacy_execution_is_deterministic(banking, bex):
    lines = [banking.analysis.input.encode({"IN-OP": "INT", "IN-CAT": "S", "IN-BAL": 12345.67 and __import__("decimal").Decimal("12345.67"),
                                            "IN-AMT": 0, "IN-DAYS": d}) for d in range(0, 40)]
    a = bex.sandbox.run_cobol(bex.compiled, lines).lines
    b = bex.sandbox.run_cobol(bex.compiled, lines).lines
    assert a == b and len(a) == 40


def test_output_line_count_matches_input(banking, bex):
    lines = ["garbage".ljust(30)] * 7
    out = bex.run_legacy(lines)
    assert len(out) == 7 and all(len(o) == banking.analysis.output.width for o in out)
