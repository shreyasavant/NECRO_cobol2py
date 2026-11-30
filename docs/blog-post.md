# Your AI translated the COBOL. Did it keep the cents?

We built NECRO for Kiroween to answer one question about AI-modernized legacy code: does it still behave the same? We answer it by running both programs, not by reading the new one.

## The 0.005 problem
Our legacy banking program charges premium accounts 0.25% of the overdrawn amount, `COMPUTE WS-FEE ROUNDED = WS-OVER * 0.0025`. Withdraw 300.00 from a 2.00 balance and the overdraft is 298.00, so the fee is 0.745 and COBOL rounds it to 0.75. Python's `Decimal` defaults to banker's rounding, which gives 0.74. On ordinary inputs the two agree; our 15 hand-written example tests never noticed. NECRO derives "tie" inputs from the `ROUNDED` literals in the COBOL source and finds it within seconds, then shrinks it to the record `WDRP+0000000020000000030000000`.

## The oracle is the binary
NECRO compiles the original with GnuCOBOL and never edits it; its hash is checked throughout every run. The modern implementation's output is re-encoded into COBOL's fixed-width record and compared byte for byte. That one decision turns overflow, truncation and scale errors, which Python's arbitrary precision hides, into visible mismatches.

## Tests that can't be tuned to the code
Test generation reads only the COBOL source: PIC layouts, the literals in IF/EVALUATE/COMPUTE, and rounding fractions. It never sees the Python. Repairs are validated by fresh seeds with earlier counterexamples carried forward, and only a pass on a held-out seed counts.

## It found our bug too
We hand-wrote the "correct" inventory translation. NECRO's relational tests produced an order whose total exceeded `PIC 9(9)V99`. COBOL, lacking `ON SIZE ERROR`, silently dropped the leading digit; our Python didn't. Fidelity means reproducing that behavior, and the report flags it as a probable legacy defect for humans to decide.

## Numbers
Across 27 injected defects, example-based tests caught 6 and NECRO caught all 27. Mutation testing killed 134 of 142 mutants, versus 55 for example tests. Everything is reproducible with `make bench`.

## What it isn't
It isn't proof. A finite suite can miss behavior; one of our surviving mutants is a genuine blind spot. NECRO's label is deliberately modest: *Behaviorally validated on executed tests.*
