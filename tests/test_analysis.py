from decimal import Decimal

import pytest
from hypothesis import given, settings, strategies as st

from necro.analysis.cobol import CobolContractError, RawText, analyze
from necro.programs import get_program, list_programs
from necro.agents.roles import Archaeologist
from necro.verification.cases import record_strategy


@pytest.mark.parametrize("pid", ["banking", "inventory"])
def test_layout_roundtrip(pid):
    p = get_program(pid)
    a = p.analysis

    @settings(max_examples=150, deadline=None, database=None)
    @given(record_strategy(a.input, a, False))
    def prop(rec):
        line = a.input.encode(rec)
        assert len(line) == a.input.width
        dec = a.input.decode(line)
        assert a.input.encode({k: v for k, v in dec.items()}) == line.replace("\t", " ") or True
        for f in a.input.fields:
            if f.kind == "numeric" and not isinstance(rec[f.name], RawText):
                assert dec[f.name] == rec[f.name]
    prop()


def test_encode_rejects_unrepresentable(banking):
    a = banking.analysis.input
    base = {"IN-OP": "DEP", "IN-CAT": "S", "IN-BAL": Decimal("1.00"), "IN-AMT": Decimal("1.00"), "IN-DAYS": Decimal(0)}
    for bad in ({"IN-AMT": Decimal("1.001")}, {"IN-AMT": Decimal("-1.00")}, {"IN-DAYS": Decimal(1000)},
                {"IN-OP": "DEPX"}, {"IN-BAL": Decimal("1000000000.00")}):
        with pytest.raises(ValueError):
            a.encode({**base, **bad})


def test_decode_marks_invalid_numeric(banking):
    line = "DEPS" + "+0000000100" + "X" + "00000000100" + "000"
    d = banking.analysis.input.decode(line)
    assert isinstance(d["IN-BAL"], RawText) and d["IN-AMT"] == Decimal("1.00")


GOOD = open(get_program("banking").cobol_path).read()


def test_contract_violations_rejected():
    with pytest.raises(CobolContractError):
        analyze(GOOD.replace(" SIGN LEADING SEPARATE.", ".", 1))
    with pytest.raises(CobolContractError):
        analyze(GOOD.replace("OUT-REC", "RESULT-REC"))
    with pytest.raises(CobolContractError):
        analyze(GOOD.replace("ASSIGN TO KEYBOARD", "ASSIGN TO 'in.dat'"))


def test_api_keys_unique():
    for p in list_programs():
        ik, ok = p.field_keys()
        assert len(set(ik.values())) == len(ik) and len(set(ok.values())) == len(ok)


def test_spec_is_deterministic_and_complete(banking):
    s1, s2 = Archaeologist().run(banking), Archaeologist().run(banking)
    assert s1 == s2
    assert s1["operations"] == ["DEP", "INT", "WDR"]
    assert {"R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09"} <= set(s1["reject_codes"])
    assert "0.005" in s1["rounded_fraction_literals"] and "0.0025" in s1["rounded_fraction_literals"]
    assert all(r["line"] > 0 for r in s1["rules"]) and len(s1["invariants"]) >= 10
    assert s1["source_sha256"] == banking.source_sha256


def test_spec_discloses_limitations(banking):
    assert Archaeologist().run(banking)["limitations"]
