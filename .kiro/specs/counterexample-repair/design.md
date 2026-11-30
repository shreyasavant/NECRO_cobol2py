# Design: counterexample-repair

## Architecture
Loop in `Orchestrator.run`: TESTING(it) -> if fail and `it < max_iterations`: extend `regression`, `Repair().run(program, cur_code, validation, history, provider)` -> screen -> stagnation check -> write `impl_{it+1}.py` -> TESTING(it+1). `repairs[-1]` gets `mismatches_after`, `clusters_after`, `passed_after` filled by the next TESTING stage.

## Interfaces
`Repair.run(...) -> {root_cause, code, diff, response}`; `unified_diff(old,new)`; `ReplayProvider` queues `repair` responses in order from `seeded.json`.

## Failure modes
Replay exhausted -> `LLMError` -> `UNRESOLVED`. Repair special-cases inputs -> caught by regression plus held-out seeds. Repair weakens validation -> impossible: the tester is independent and the module runs in the sandbox.

## Correctness Properties (planned tests)
- **P1** Counterexamples passed to `Repair` never exceed 6. Test: `tests/test_orchestrator.py::test_repair_receives_at_most_six_counterexamples`
- **P2** After a failing iteration, every counterexample line appears in the next suite with origin `regression`. Test: `tests/test_orchestrator.py::test_regression_lines_carried_forward`
- **P3** A repair provider returning the same code yields outcome `STAGNATED`. Test: `tests/test_orchestrator.py::test_identical_repair_stagnates`
- **P4** A repair returning unscreenable code yields `UNRESOLVED` with the rejection reason. Test: `tests/test_orchestrator.py::test_rejected_repair_is_unresolved`
- **P5** Reaching `max_iterations` with a still-failing module yields `UNRESOLVED`. Test: `tests/test_orchestrator.py::test_iteration_cap_unresolved`
- **P6** Seeded banking and inventory runs end `VALIDATED` after 2 repairs, mismatches strictly decrease per iteration, and the held-out suite passes. Test: `tests/test_orchestrator.py::test_seeded_scenario_converges`
- **P7** The held-out validation artifact has no `regression` origin cases. Test: `tests/test_orchestrator.py::test_heldout_has_no_regression_cases`
- **P8** `mismatches_after` of repair N equals `n_mismatches` of iteration N. Test: `tests/test_orchestrator.py::test_repair_record_matches_next_iteration`
- **P9** Seeded run report contains `seeded_scenario` with the disclosure string. Test: `tests/test_report.py::test_seeded_runs_are_disclosed`
