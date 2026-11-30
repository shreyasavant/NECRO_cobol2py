# Manual review of surviving mutants

Source: `mutation_banking.json`, `mutation_inventory.json` (seed 1). This is a human review of each survivor; it is not computed and is not used by any metric. The reported detection rates count every survivor as a miss.

| Program | Mutant | Change | Verdict | Reason |
|---|---|---|---|---|
| banking | A011 | premium overdraft floor `-5000.00` → `-5000.01` | **real gap** | Needs `bal - amt - fee == -5000.01` where `fee` is 0.25% of the overdrawn amount. Relational targeting shifts only by program literals, so a fee-dependent target is never hit. |
| banking | A015 | `if after < 0` → `<=` (premium fee) | equivalent | At `after == 0` the fee is `0 * 0.0025 = 0.00` either way. |
| banking | A049 | `if after < 0` → `< 1` (premium fee) | equivalent on observable output | For `0 <= after < 1` the fee is `-after*0.0025`, which rounds to `-0.00`; the encoded fee and balance are unchanged. |
| banking | A018 | `if bal <= 0` → `< 0` (interest) | equivalent | A zero balance accrues zero interest on every path. |
| banking | A039 | `ctx.prec = 60` → `61` | equivalent | Precision far exceeds the needed 30 digits. |
| banking | A059 | `CENT = 0.01` → `0.02` | equivalent | `Decimal.quantize` uses only the exponent of its argument. |
| inventory | A006 | `onhand > reserved` → `>=` | equivalent | When equal, available is `0` on both branches. |
| inventory | A028 | `quantize(0.01)` → `quantize(0.02)` | equivalent | Same exponent rule as banking A059. |

Equivalence-adjusted detection (human judgement, for discussion only): banking 68/69, inventory 66/66.
