# Requirements: differential-testing

Independent, executable validation of a modern module against the COBOL oracle. Code: `verification/cases.py`, `verification/engine.py`, `AdversarialTesting` in `agents/roles.py`, `legacy/<id>/invariants.py`.

Planned tests: `tests/test_differential.py`, `tests/test_properties.py`.

### R1 Independent generation
1.1 THE SYSTEM SHALL generate test records from the legacy `ProgramAnalysis` only (layouts, literals, 88-level values), never from modern source.
1.2 WHEN given a seed, THE SYSTEM SHALL generate the identical suite on every call (Hypothesis `@seed`).
1.3 THE suite SHALL contain origins `boundary`, `sweep`, `relational`, `random`, plus caller-supplied `regression` lines, de-duplicated by input line.
1.4 THE generator SHALL include invalid-numeric bytes (`ABC`, blanks, `1.5`, `+-1`, `99X`) and rounding tie values derived from fractional literals in ROUNDED COMPUTEs.

### R2 Exact comparison
2.1 WHEN a modern output encodes to a line byte-identical to the COBOL line, THE case SHALL pass; otherwise it SHALL be a `Mismatch`.
2.2 IF the module raises, times out, omits an output field or returns an unrepresentable value, THEN THE case SHALL be a mismatch with a non-null `error`.
2.3 THE SYSTEM SHALL classify mismatches as `crash`, `representation`, `decision`, `rounding` or `numeric`.

### R3 Invariants and metamorphic relations
3.1 THE SYSTEM SHALL evaluate every applicable invariant on both COBOL and modern outputs and count applicability and violations separately.
3.2 IF an invariant cannot be evaluated, THEN it SHALL count as violated.
3.3 THE SYSTEM SHALL run metamorphic relations on up to `n_metamorphic_base` base inputs, executing both implementations on each derived pair.

### R4 Verdict
4.1 `passed` SHALL be true only if mismatches = 0, modern invariant violations = 0, and every metamorphic relation has zero modern violations.
4.2 THE SYSTEM SHALL execute the module twice and re-run a legacy sample uncached, recording `determinism.modern` and `determinism.legacy`.
4.3 THE SYSTEM SHALL report only empirical status: no output SHALL claim formal proof.

### R5 Independence of the tester
5.1 `AdversarialTesting.run` SHALL receive an implementation path and SHALL NOT parse or read its source, other than hashing bytes for `impl_sha256`.

### R6 Held-out validation
6.1 WHEN the dev suite passes, THE SYSTEM SHALL run a suite with `heldout_seed`, no regression lines and `n_heldout_random` random cases.

### R7 Mutation sensitivity
7.1 THE SYSTEM SHALL detect each catalogued defect in `modern/<id>/defects.json` when applied alone to `correct.py`.
7.2 WHERE `benchmarks/results/mutation_<id>.json` exists, THE report SHALL include its `summary.detection_rate`.
