"""Modern Python resurrection of legacy/inventory/inventory.cbl (one record per call)."""
from decimal import ROUND_HALF_EVEN
from decimal import ROUND_HALF_UP, Decimal

MAX_QTY = 9_999_999
BACKORDER_CAP = 500
D0 = Decimal(0)


def _reject(req: dict, reason: str) -> dict:
    return {"status": "RJ", "reason": reason, "new_onhand": req["onhand"], "filled": D0, "backorder": D0,
            "reorder_flag": "N", "disc_pct": D0, "total": Decimal("0.00"), "dest_onhand": req["dest"]}


def _ok(req: dict, new_onhand: Decimal, **kw) -> dict:
    out = {"status": "OK", "reason": "", "new_onhand": new_onhand, "filled": D0, "backorder": D0,
           "reorder_flag": "Y" if new_onhand <= req["reorder"] else "N", "disc_pct": D0,
           "total": Decimal("0.00"), "dest_onhand": req["dest"]}
    out.update(kw)
    return out


def process(req: dict) -> dict:
    nums = ("onhand", "reserved", "qty", "reorder", "price", "dest")
    if not all(isinstance(req[k], Decimal) for k in nums):  # IS NOT NUMERIC -> R07
        return {"status": "RJ", "reason": "R07", "new_onhand": D0, "filled": D0, "backorder": D0,
                "reorder_flag": "N", "disc_pct": D0, "total": Decimal("0.00"), "dest_onhand": D0}
    op = req["op"]
    if op == "ADJ":
        return _adjust(req)
    if op == "ORD":
        return _order(req)
    if op == "XFR":
        return _transfer(req)
    return _reject(req, "R08")


def _adjust(req: dict) -> dict:
    new = req["onhand"] + req["qty"]
    if new < 0:
        return _reject(req, "R04")
    if new > MAX_QTY:
        return _reject(req, "R05")
    if new < req["reserved"]:
        return _reject(req, "R06")
    return _ok(req, new)


def _available(req: dict) -> Decimal:
    return req["onhand"] - req["reserved"] if req["onhand"] > req["reserved"] else D0


def _order(req: dict) -> dict:
    qty = req["qty"]
    if qty <= 0:
        return _reject(req, "R01")
    avail = _available(req)
    filled = min(qty, avail)
    back = qty - filled
    if back > BACKORDER_CAP:
        return _reject(req, "R03")
    if qty >= 100:
        disc = Decimal(10)
    elif qty >= 50:
        disc = Decimal(5)
    elif qty >= 20:
        disc = Decimal(2)
    else:
        disc = D0
    total = (filled * req["price"] * (100 - disc) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    # COBOL WS-TOTAL is PIC 9(9)V99 and the COMPUTE has no ON SIZE ERROR clause: high-order digits are
    # silently truncated. Preserved for behavioral fidelity (found by NECRO's relational tests; likely a latent
    # legacy defect worth raising with the business, but changing it would be a behavior change).
    total = total % Decimal("1000000000")
    return _ok(req, req["onhand"] - filled, filled=filled, backorder=back, disc_pct=disc, total=total)


def _transfer(req: dict) -> dict:
    qty = req["qty"]
    if qty <= 0:
        return _reject(req, "R01")
    if qty > _available(req):
        return _reject(req, "R06")
    dest = req["dest"] + qty
    if dest > MAX_QTY:
        return _reject(req, "R05")
    return _ok(req, req["onhand"] - qty, filled=qty, dest_onhand=dest)
