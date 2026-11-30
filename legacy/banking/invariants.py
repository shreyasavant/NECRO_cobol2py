"""Business invariants and metamorphic relations for BANKING.CBL.

These are written from the business rules in the legacy source and documentation,
independently of any generated modern implementation. Every invariant is also
checked against the COBOL reference itself: an invariant the reference violates is
a bug in the invariant, not in the implementation.

`inp`/`out` are decoded dicts: inp keys op,cat,bal,amt,days; out keys status,reason,bal,fee,interest.
"""
from decimal import Decimal

FLOOR = {"S": Decimal("0"), "C": Decimal("-1000.00"), "P": Decimal("-5000.00")}
MAX_BAL = Decimal("999999999.99")


def _valid(inp):
    return all(isinstance(inp[k], Decimal) for k in ("bal", "amt", "days")) and inp["cat"] in FLOOR


def _ok(out):
    return out["status"] == "OK"


# (id, description, applies(inp,out), holds(inp,out))
INVARIANTS = [
    ("INV01", "A rejected transaction never changes the balance (R07 reports zero)",
     lambda i, o: o["status"] == "RJ" and _valid(i),
     lambda i, o: o["bal"] == i["bal"]),
    ("INV02", "Every rejection carries a reason code and every success carries none",
     lambda i, o: True,
     lambda i, o: (o["status"] == "RJ") == bool(o["reason"])),
    ("INV03", "Accepted deposit: new balance == old balance + amount; no fee, no interest",
     lambda i, o: _valid(i) and i["op"] == "DEP" and _ok(o),
     lambda i, o: o["bal"] == i["bal"] + i["amt"] and o["fee"] == 0 and o["interest"] == 0),
    ("INV04", "Accepted withdrawal: old balance - new balance == amount + fee",
     lambda i, o: _valid(i) and i["op"] == "WDR" and _ok(o),
     lambda i, o: i["bal"] - o["bal"] == i["amt"] + o["fee"] and o["interest"] == 0),
    ("INV05", "Accepted withdrawal never takes the balance below the category overdraft floor",
     lambda i, o: _valid(i) and i["op"] == "WDR" and _ok(o),
     lambda i, o: o["bal"] >= FLOOR[i["cat"]]),
    ("INV06", "Savings accounts are never overdrawn by a withdrawal",
     lambda i, o: _valid(i) and i["op"] == "WDR" and i["cat"] == "S" and _ok(o),
     lambda i, o: o["bal"] >= 0),
    ("INV07", "Accepted interest accrual: new balance == old balance + interest; interest >= 0",
     lambda i, o: _valid(i) and i["op"] == "INT" and _ok(o),
     lambda i, o: o["bal"] == i["bal"] + o["interest"] and o["interest"] >= 0 and o["fee"] == 0),
    ("INV08", "No interest accrues on zero or negative balances",
     lambda i, o: _valid(i) and i["op"] == "INT" and i["bal"] <= 0 and _ok(o),
     lambda i, o: o["interest"] == 0 and o["bal"] == i["bal"]),
    ("INV09", "Balances never exceed the field maximum 999999999.99",
     lambda i, o: _ok(o),
     lambda i, o: o["bal"] <= MAX_BAL),
    ("INV10", "Fees are only charged on accepted withdrawals",
     lambda i, o: _valid(i) and i["op"] != "WDR",
     lambda i, o: o["fee"] == 0),
    ("INV11", "Zero-amount deposits and withdrawals are rejected (R01)",
     lambda i, o: _valid(i) and i["op"] in ("DEP", "WDR") and i["amt"] == 0,
     lambda i, o: o["status"] == "RJ" and o["reason"] == "R01"),
    ("INV12", "Non-numeric numeric fields are rejected with R07",
     lambda i, o: not all(isinstance(i[k], Decimal) for k in ("bal", "amt", "days")),
     lambda i, o: o["status"] == "RJ" and o["reason"] == "R07"),
]


def _with(inp, **kw):
    d = dict(inp)
    d.update(kw)
    return d


def _interest_case(i):
    return _valid(i) and i["op"] == "INT" and i["bal"] > 0 and i["days"] <= 366


# Metamorphic relations: (id, description, applies(inp), derive(inp)->inp2, relation(out1,out2)->bool)
METAMORPHIC = [
    ("MR01", "Interest is monotone in days: more days never yields less interest",
     lambda i: _interest_case(i) and i["days"] < 366,
     lambda i: _with(i, days=i["days"] + 1),
     lambda o1, o2: not (o1["status"] == "OK" and o2["status"] == "OK") or o2["interest"] >= o1["interest"]),
    ("MR02", "Interest is monotone in balance within a rate tier (same category, balance below tier edge)",
     lambda i: _interest_case(i) and i["cat"] in ("C", "P") and i["bal"] < Decimal("900000000"),
     lambda i: _with(i, bal=i["bal"] + Decimal("1.00")),
     lambda o1, o2: not (o1["status"] == "OK" and o2["status"] == "OK") or o2["interest"] >= o1["interest"]),
    ("MR03", "Withdrawing a larger amount never leaves a higher balance",
     lambda i: _valid(i) and i["op"] == "WDR" and i["amt"] > 0 and i["amt"] < Decimal("999999999.00"),
     lambda i: _with(i, amt=i["amt"] + Decimal("1.00")),
     lambda o1, o2: not (o1["status"] == "OK" and o2["status"] == "OK") or o2["bal"] <= o1["bal"]),
]
