# Design: differential-testing

## Architecture
`validate(ex, impl, SuiteSpec, progress)`: `build_suite` -> `Executor.run_legacy` (cached) -> `run_modern` (x2 for determinism) -> `compare` -> `check_invariants` -> `run_metamorphic` -> `cluster` (by `Mismatch.signature`) -> `shrink` (greedy, per top cluster, max 6 clusters, 60 rounds) -> result dict with `per_case`, `clusters`, `counterexamples`, `passed`.
Defaults per iteration (`RunConfig`): 800 boundary, 8000 sweep, 1200 relational, 1500 random; held-out 3000 random.

## Interfaces
`generate(analysis, seed, n, boundary_only)`, `sweep_cases`, `relational_cases`, `numeric_pool`, `alnum_pool`, `Executor`, `compare`, `classify`, `shrink`, `cluster`, `validate`, `SuiteSpec`.

## Failure modes
Harness failure (`SandboxError`) aborts the run as `ERROR`, never as a pass. A shrunk input that no longer fails would trip an assertion in `shrink`. Suites that miss behaviors depending on values never appearing as literals or on cross-record state: a documented limitation, not a bug.

## Correctness Properties (planned tests)
- **P1** `generate` with equal seed and `n` returns equal lists; different seeds differ. Test: `tests/test_properties.py::test_suite_generation_is_seed_deterministic`
- **P2** `build_suite` takes no implementation argument and its output is identical for any implementation. Test: `tests/test_properties.py::test_suite_independent_of_implementation`
- **P3** For any pair of strings, `compare` reports a mismatch iff the encoded lines differ. Test: `tests/test_differential.py::test_compare_is_byte_exact`
- **P4** Each defect in each `defects.json`, applied alone, yields at least one mismatch. Test: `tests/test_differential.py::test_every_catalogued_defect_is_detected`
- **P5** `correct.py` of each bundled program yields `passed=True`. Test: `tests/test_differential.py::test_reference_module_passes_all_checks`
- **P6** `shrink` output still fails with the original signature and has complexity <= the original. Test: `tests/test_differential.py::test_shrink_preserves_failure_signature`
- **P7** An implementation that crashes produces mismatches with `category` in `{crash, representation}`, never a pass. Test: `tests/test_differential.py::test_crash_is_mismatch`
- **P8** `passed` is false when only an invariant (not output) is violated. Test: `tests/test_differential.py::test_invariant_violation_fails_suite`
- **P9** Every `per_case` status 0 case has equal bytes; counts in `n_mismatches` equal the number of status-1 cases. Test: `tests/test_differential.py::test_per_case_counts_consistent`
- **P10** Metamorphic and invariant stats record zero `violated_legacy` for bundled programs. Test: `tests/test_properties.py::test_relations_hold_on_cobol`
- **P11** `validate` and `AdversarialTesting.run` never decode modern source: a run succeeds when the implementation path is a valid module whose text is never passed to the test generator (assert no call path from `build_suite`/`generate` to the implementation file other than `read_bytes` for hashing). Test: `tests/test_properties.py::test_tester_does_not_read_modern_source`
- **P12** No emitted result string contains "proof"/"proven"/"formally". Test: `tests/test_report.py::test_no_formal_proof_claims`

## Non-goals today
Symbolic checking (Z3) is not implemented.
