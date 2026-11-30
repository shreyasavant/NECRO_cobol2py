"""Business invariants and metamorphic relations for INVENTORY.CBL (see legacy/banking/invariants.py)."""
from decimal import Decimal

NUMS = ("onhand", "reserved", "qty", "reorder", "price", "dest")


def _valid(i):
    return all(isinstance(i[k], Decimal) for k in NUMS)


def _ok(o):
    return o["status"] == "OK"


INVARIANTS = [
    ("INV01", "Rejected transactions leave stock levels unchanged (R07 reports zeros)",
     lambda i, o: _valid(i) and o["status"] == "RJ",
     lambda i, o: o["new_onhand"] == i["onhand"] and o["dest_onhand"] == i["dest"] and o["filled"] == 0),
    ("INV02", "Every rejection carries a reason code and every success carries none",
     lambda i, o: True, lambda i, o: (o["status"] == "RJ") == bool(o["reason"])),
    ("INV03", "Accepted adjustment: new on-hand == on-hand + quantity and never below reserved stock",
     lambda i, o: _valid(i) and i["op"] == "ADJ" and _ok(o),
     lambda i, o: o["new_onhand"] == i["onhand"] + i["qty"] and o["new_onhand"] >= i["reserved"]),
    ("INV04", "Accepted order: on-hand decreases by exactly the filled quantity",
     lambda i, o: _valid(i) and i["op"] == "ORD" and _ok(o),
     lambda i, o: o["new_onhand"] == i["onhand"] - o["filled"]),
    ("INV05", "Accepted order: filled + backorder == ordered quantity",
     lambda i, o: _valid(i) and i["op"] == "ORD" and _ok(o),
     lambda i, o: o["filled"] + o["backorder"] == i["qty"]),
    ("INV06", "Orders never fill more than the available (on-hand minus reserved) stock",
     lambda i, o: _valid(i) and i["op"] == "ORD" and _ok(o),
     lambda i, o: o["filled"] <= max(i["onhand"] - i["reserved"], 0)),
    ("INV07", "Backorders never exceed 500 units",
     lambda i, o: _valid(i) and i["op"] == "ORD" and _ok(o),
     lambda i, o: o["backorder"] <= 500),
    ("INV08", "Order discount is one of 0/2/5/10 percent and matches the ordered-quantity tier",
     lambda i, o: _valid(i) and i["op"] == "ORD" and _ok(o),
     lambda i, o: o["disc_pct"] == (10 if i["qty"] >= 100 else 5 if i["qty"] >= 50 else 2 if i["qty"] >= 20 else 0)),
    ("INV09", "Order total never exceeds undiscounted value filled*price (+0.01 rounding slack)",
     lambda i, o: _valid(i) and i["op"] == "ORD" and _ok(o),
     lambda i, o: o["total"] <= o["filled"] * i["price"] + Decimal("0.01")),
    ("INV10", "Accepted transfer conserves stock: source decrease == destination increase == quantity",
     lambda i, o: _valid(i) and i["op"] == "XFR" and _ok(o),
     lambda i, o: i["onhand"] - o["new_onhand"] == i["qty"] and o["dest_onhand"] - i["dest"] == i["qty"]),
    ("INV11", "Transfers never move reserved stock",
     lambda i, o: _valid(i) and i["op"] == "XFR" and _ok(o),
     lambda i, o: o["new_onhand"] >= i["reserved"]),
    ("INV12", "Reorder flag is Y exactly when an accepted transaction leaves on-hand <= reorder point",
     lambda i, o: _valid(i) and i["op"] in ("ADJ", "ORD", "XFR") and _ok(o),
     lambda i, o: (o["reorder_flag"] == "Y") == (o["new_onhand"] <= i["reorder"])),
    ("INV13", "Stock levels never exceed 9999999",
     lambda i, o: _ok(o), lambda i, o: o["new_onhand"] <= 9999999 and o["dest_onhand"] <= 9999999),
    ("INV14", "Non-numeric numeric fields are rejected with R07",
     lambda i, o: not _valid(i), lambda i, o: o["status"] == "RJ" and o["reason"] == "R07"),
]


def _with(i, **kw):
    d = dict(i)
    d.update(kw)
    return d


METAMORPHIC = [
    ("MR01", "Ordering more units never fills fewer units",
     lambda i: _valid(i) and i["op"] == "ORD" and i["qty"] > 0 and i["qty"] < 9999999,
     lambda i: _with(i, qty=i["qty"] + 1),
     lambda a, b: not (a["status"] == "OK" and b["status"] == "OK") or b["filled"] >= a["filled"]),
    ("MR02", "More on-hand stock never reduces the filled quantity of an order",
     lambda i: _valid(i) and i["op"] == "ORD" and i["qty"] > 0 and i["onhand"] < 9999999,
     lambda i: _with(i, onhand=i["onhand"] + 1),
     lambda a, b: not (a["status"] == "OK" and b["status"] == "OK") or b["filled"] >= a["filled"]),
    ("MR03", "A higher price never lowers the order total",
     lambda i: _valid(i) and i["op"] == "ORD" and i["price"] < Decimal("99999.00"),
     lambda i: _with(i, price=i["price"] + Decimal("1.00")),
     lambda a, b: not (a["status"] == "OK" and b["status"] == "OK") or b["total"] >= a["total"]),
]
