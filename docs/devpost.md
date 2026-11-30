# NECRO: Verified Software Resurrection (Devpost draft)

**Category:** Resurrection · **Tagline:** Bring dead code back to life. Prove it still behaves the same.

## Inspiration
Banks and insurers still run COBOL, and AI can now translate it in seconds. The hard part is knowing whether the translation still does what the old code did, down to the cent. A half-even rounding mode or a `>` where COBOL had `>=` passes code review and ordinary tests, then misstates balances at scale.

## What it does
NECRO compiles the original COBOL with GnuCOBOL and keeps it as an immutable oracle. It extracts a behavioral specification from the source, generates (or replays) a Python translation, then runs both in a sandbox against thousands of inputs derived only from the COBOL source: PIC boundaries, literals, rounding ties and relational edges. Every output must match COBOL byte for byte. Mismatches are shrunk to minimal counterexamples, clustered, and handed to a repair agent; each fix is re-tested with all earlier counterexamples carried forward, then gated by a held-out suite the repair agent never sees. An auditor writes a machine-readable report computed only from execution artifacts.

## Results (from `make bench`)
- 27 injected defect scenarios across two programs: example-based unit tests caught 6; NECRO caught 27.
- Mutation testing: NECRO's suite killed 68/74 (banking) and 66/68 (inventory) mutants vs 25/74 and 30/68 for example tests. 7 of 8 survivors are equivalent by manual review.
- NECRO found a real fidelity bug in our own hand-written translation: COBOL silently truncates order totals above 999,999,999.99.

## How we built it
Python/FastAPI/Hypothesis backend, GnuCOBOL, Docker sandbox (no network, read-only, non-root, resource limits), SQLite event log streamed over SSE to a React/TypeScript/Tailwind/React Flow dashboard. Kiro was the engineering workflow: nine specs whose design correctness properties map to named pytest tests, steering files encoding the verification and security rules, hooks that protect the COBOL oracle and run differential regression on edits, and a custom MCP server so Kiro can compile and execute COBOL and run differential tests.

## Challenges
Making "seeded" truly reproducible: Hypothesis turned out to be thread-unsafe and to mine literals from whatever modules are loaded, so the same seed produced different suites. Our evaluation harness exposed it; we fixed it and added regression tests.

## Honest scope
The seeded demo injects catalogued defects and replays recorded repairs; it is labeled as such everywhere. Benchmark repairs are recorded patches. Results are empirical validation on executed tests, not formal proof.

## What's next
Z3 checking of straight-line decimal arithmetic, coverage-guided generation from gcov on the COBOL binary, invariant mining, live-LLM benchmarks.
