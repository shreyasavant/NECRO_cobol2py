# Design: agent-orchestration

## Architecture
`Orchestrator(cfg, provider?, run_id?)` owns an `Executor`, a `ThreadPoolExecutor(max_workers=2)` in the API runs jobs. `emit()` -> `store.add_event`. Artifacts: `spec`, `impl_N`, `validation_N`, `validation_heldout`, `report`. Roles and termination: see `.kiro/steering/agent-contracts.md`.

## Interfaces
`RunConfig`, `Orchestrator.run() -> {run_id, outcome, reason, report}`, `store.{new_run,finish_run,add_event,events_since,put_artifact,get_artifact,list_runs}`.

## Failure modes
Reference modified -> `ERROR`. Compile failure at LEGACY -> `ERROR`. Auditor failure -> `auditor` error event, outcome kept, no report. Process crash mid-run leaves a `running` row (no resume implemented).

## Correctness Properties (planned tests)
- **P1** Every run's event sequence has strictly increasing `seq` and ends with `run_finished`. Test: `tests/test_orchestrator.py::test_event_sequence_ordered_and_terminated`
- **P2** Outcome is always in the allowed set. Test: `tests/test_orchestrator.py::test_outcome_in_allowed_set`
- **P3** Modifying a copied legacy source mid-run (via a stub) ends the run `ERROR` and never `VALIDATED`. Test: `tests/test_orchestrator.py::test_reference_change_aborts_run`
- **P4** `max_wall_seconds=0` ends `BUDGET_EXHAUSTED` at the first iteration. Test: `tests/test_orchestrator.py::test_wall_clock_budget_enforced`
- **P5** Same config and mode produce identical `n_cases` and `n_mismatches` per iteration across two runs. Test: `tests/test_orchestrator.py::test_runs_reproducible_from_config`
- **P6** `POST /api/runs` rejects out-of-range `max_iterations`/`seed` (422) and missing scenarios (400). Test: `tests/test_api.py::test_run_start_validation`
- **P7** Every stage `started` has a matching `completed` or `failed`, except when a prior failure ended the run. Test: `tests/test_orchestrator.py::test_stage_events_paired`
- **P8** `events?after=N` returns exactly events with `seq > N`. Test: `tests/test_api.py::test_events_after_filter`
