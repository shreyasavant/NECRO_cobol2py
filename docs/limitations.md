# Known limitations and future work

**Evidence, not proof.** A passing result means: on the executed test cases the modern module produced byte-identical output to the COBOL binary, violated no invariant and no metamorphic relation. It is not a proof of equivalence.

## Measured gaps
- Mutation survivors (`benchmarks/results/survivor_review.md`): one real gap, the premium overdraft floor `-5000.00` shifted by one cent. It survives because the fee depends on the overdrawn amount and relational targeting only shifts by program literals. The other survivors are equivalent mutants by manual review; NECRO does not analyse equivalence, so reported rates count them as misses.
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
