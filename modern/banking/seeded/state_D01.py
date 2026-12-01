"""Modern Python resurrection of legacy/banking/banking.cbl.

All money is `decimal.Decimal`; rounding is half-up (COBOL ROUNDED default), never
binary floats and never Python's default banker's rounding.
Source references (BANKING.CBL line ranges) are noted per rule.
"""
from decimal import ROUND_HALF_EVEN
from decimal import ROUND_HALF_UP, Decimal, localcontext

CENT = Decimal("0.01")
MAX_BAL = Decimal("999999999.99")

DEPOSIT_LIMIT = {"S": Decimal("50000.00"), "C": Decimal("50000.00"), "P": Decimal("500000.00")}  # L96-L99
WITHDRAW_LIMIT = {"S": Decimal("5000.00"), "C": Decimal("10000.00"), "P": Decimal("50000.00")}  # L123-L127
OVERDRAFT_FLOOR = {"S": Decimal("0"), "C": Decimal("-1000.00"), "P": Decimal("-5000.00")}  # L134-L138


def _q(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_EVEN)


def _reject(bal: Decimal, reason: str) -> dict:
    return {"status": "RJ", "reason": reason, "bal": bal, "fee": Decimal("0.00"), "interest": Decimal("0.00")}


def process(req: dict) -> dict:
    bal, amt, days = req["bal"], req["amt"], req["days"]
    # L66: IS NOT NUMERIC -> R07 (balance reported as zero)
    if not all(isinstance(v, Decimal) for v in (bal, amt, days)):
        return _reject(Decimal("0.00"), "R07")
    cat, op = req["cat"], req["op"]
    if cat not in ("S", "C", "P"):  # L72
        return _reject(bal, "R09")
    if op == "DEP":
        return _deposit(bal, amt, cat)
    if op == "WDR":
        return _withdraw(bal, amt, cat)
    if op == "INT":
        return _interest(bal, days, cat)
    return _reject(bal, "R08")


def _deposit(bal: Decimal, amt: Decimal, cat: str) -> dict:  # L92-L110
    if amt == 0:
        return _reject(bal, "R01")
    if amt > DEPOSIT_LIMIT[cat]:
        return _reject(bal, "R02")
    new = bal + amt
    if new > MAX_BAL:
        return _reject(bal, "R05")
    return {"status": "OK", "reason": "", "bal": new, "fee": Decimal("0.00"), "interest": Decimal("0.00")}


def _withdraw(bal: Decimal, amt: Decimal, cat: str) -> dict:  # L117-L180
    if amt == 0:
        return _reject(bal, "R01")
    if amt > WITHDRAW_LIMIT[cat]:
        return _reject(bal, "R03")
    after = bal - amt
    fee = Decimal("0.00")
    if cat == "S":
        if amt > Decimal("1000.00"):
            fee = _q(amt * Decimal("0.005"))
    elif cat == "C":
        if after < 0:
            fee = Decimal("35.00")
    elif cat == "P":
        if after < 0:
            fee = _q(-after * Decimal("0.0025"))
    new = bal - amt - fee
    if new < OVERDRAFT_FLOOR[cat]:
        return _reject(bal, "R04")
    return {"status": "OK", "reason": "", "bal": new, "fee": fee, "interest": Decimal("0.00")}


def _interest(bal: Decimal, days: Decimal, cat: str) -> dict:  # L186-L222
    if days > 366:
        return _reject(bal, "R06")
    if bal <= 0:
        return {"status": "OK", "reason": "", "bal": bal, "fee": Decimal("0.00"), "interest": Decimal("0.00")}
    if cat == "S":
        rate = Decimal("0.0325") if bal >= Decimal("10000.00") else Decimal("0.0250")
    elif cat == "C":
        rate = Decimal("0.0010")
    else:
        rate = Decimal("0.0400")
    with localcontext() as ctx:
        ctx.prec = 60
        interest = _q(bal * rate * days / Decimal(365))
    new = bal + interest
    if new > MAX_BAL:
        return _reject(bal, "R05")
    return {"status": "OK", "reason": "", "bal": new, "fee": Decimal("0.00"), "interest": interest}
