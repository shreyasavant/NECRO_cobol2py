# Known limitations and future work

**Evidence, not proof.** A passing result means: on the executed test cases the modern module produced byte-identical output to the COBOL binary, violated no invariant and no metamorphic relation. It is not a proof of equivalence.

## Measured gaps
- Mutation survivors on banking (see `benchmarks/results/mutation_banking.json`): the premium overdraft floor `-5000.00` shifted by one cent survives, because the overdraft fee depends on the balance and relational targeting only shifts by fixed program constants. Several other survivors are equivalent mutants (e.g. `bal <= 0` vs `bal < 0` when zero balance accrues zero interest); equivalence is not analysed.
- Rounding-tie bugs are found only because the generator derives tie values from `ROUNDED` fractional literals. Ties in a product of several variables (balance x rate x days / 365) are not targeted.
- The evaluation yardstick (seed 424242) shares generators with the dev suite. It prevents leakage of specific cases, not of generator blind spots.
- Business invariants are authored by the maintainers for the two bundled programs. Uploaded programs get differential testing but no invariants or metamorphic relations.

## Not implemented
- Symbolic equivalence checking with Z3 (P2 stretch).
- A live-LLM end-to-end run: provider code for OpenAI-compatible and Anthropic endpoints exists but has not been exercised with a real key. The benchmark's `repair_rate` uses recorded patches and says so.
- Kiro Crew orchestration (documented in `docs/kiro-capabilities.md`; no integration claimed).
- Cross-record state (account histories), tables, REDEFINES, COMP fields, file I/O.
- Authentication, multi-tenancy.

## Directions
Symbolic checking of straight-line decimal arithmetic with Z3; coverage-guided generation using GnuCOBOL's `-fprofile-arcs`/gcov on the oracle; invariant mining from COBOL traces; additional target languages.
