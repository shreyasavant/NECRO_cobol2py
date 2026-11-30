# Project status

## Completed (P0 + P1)
- Two genuine COBOL programs (banking 199 lines, inventory), compiled and executed with GnuCOBOL 3.2 locally and in the Docker sandbox (Debian `gnucobol3`); outputs identical across both.
- Deterministic COBOL analysis (layouts, rules with line refs, literals, paragraphs, reject codes) and upload with I/O contract enforcement.
- Verification engine: seeded generation (boundary, selector-combination sweeps with rounding-tie values, 2- and 3-field relational targeting, random), byte-exact differential comparison, 12/14 business invariants (checked against COBOL too), 3+3 metamorphic relations, determinism checks, field-wise shrinking, signature clustering, held-out gate.
- Agents and bounded orchestrator with budgets, stagnation detection, reference immutability, persisted traces. Replay, OpenAI-compatible and Anthropic providers.
- Auditor report (`necro.report/1`, JSON + Markdown); REST API + SSE; MCP server (8 tools) exercised from Kiro CLI.
- Frontend: five screens fed only by API data; build and 25 vitest tests pass; Playwright smoke spec.
- Mutation testing and 4-configuration evaluation (`benchmarks/results`).
- Kiro: 9 specs, 8 steering files, 6 hook files, custom agent, MCP config.

## Test results (latest)
- Backend: 97/97 passing (`make test`, 515 s, Docker sandbox). `make verify-reference` and `make check-specs` pass.
- Frontend: 25/25 vitest; `npm run build` clean.
- `make bench`: mutation banking 68/74, inventory 66/68; evaluation 27 scenarios (direct 0 detected, unit tests 6, NECRO 27; NECRO + repair delivers 27/27 passing the independent suite). Evaluation wall time 1514 s.

## Architectural decisions
1. Batch execution through one sandbox call per suite (thousands of records), so per-record containers are not needed.
2. Comparison at the encoded `OUT-REC` byte level.
3. Test generation sees only the COBOL source.
4. **Hypothesis determinism.** Hypothesis 6.170 is not thread-safe and mines literals from loaded local modules (`_get_local_constants`, `CONSTANTS_CACHE`). Both made "seeded" suites depend on thread interleaving and import context; the evaluation harness exposed this when a defect detected serially was missed in parallel. Generation is now serialized and isolated from the constant pool; three regression tests guard it.
5. Held-out gate before `VALIDATED`. It caught a too-small test-fixture suite (outcome `UNRESOLVED` rather than a false pass).
6. Recorded-patch replay for demo and benchmark; never presented as live LLM output.

## Findings during development
- NECRO found that our hand-written inventory module did not reproduce COBOL's silent high-order truncation of `OUT-TOTAL` (no `ON SIZE ERROR`). The legacy program was not changed; the modern module now matches it, and the naive version is defect I13.
- The macOS seatbelt profile originally allowed writes anywhere under `/private/var/folders`; a sandbox test caught it and the profile now allows only the private temp dir.
- Unknown `/api/*` paths were served the SPA with status 200; they now return 404.

## Known gaps / remaining
- Live LLM run not exercised (no key). Z3 symbolic checking not started (P2). Kiro Crew not integrated.
- `kiro-cli chat --no-interactive --agent necro` fails with "Mode 'necro' not found"; MCP works via the default agent.
- One real surviving mutant (banking premium floor -0.01).
- Frontend bundle > 500 kB (React Flow), not code-split.
