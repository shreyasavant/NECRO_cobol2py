# Design: validation-reporting

## Architecture
`build_report(program, run_info, spec, final_validation, heldout) -> dict`; `to_markdown(report) -> str`. The orchestrator stores it as artifact `report` and writes `data/runs/<id>/report.json`. `mutation_artifact()` reads `benchmarks/results/mutation_<id>.json` if present. `make report` (Makefile) regenerates reports (target authored separately).

## Failure modes
Auditor exception -> `auditor` error event, no report (404 on report endpoints). Missing first validation -> empty defect list rather than invented values.

## Correctness Properties (planned tests)
- **P1** For each persisted run, `metrics.tests_generated_total` equals the sum of iteration `n_cases` plus held-out `n_cases`. Test: `tests/test_report.py::test_total_tests_is_sum_of_artifacts`
- **P2** A report for a run with only replayed LLM calls has `tokens_input`, `tokens_output`, `estimated_cost_usd` all `null`. Test: `tests/test_report.py::test_replayed_calls_report_no_tokens`
- **P3** Without `mutation_<id>.json`, `mutation_detection_rate` is `null`. Test: `tests/test_report.py::test_missing_mutation_artifact_is_null`
- **P4** `status.label` is in the fixed table and equals "Behaviorally validated on executed tests" iff outcome is `VALIDATED`. Test: `tests/test_report.py::test_status_labels_fixed`
- **P5** Report JSON and Markdown always contain every entry of `LIMITATIONS`. Test: `tests/test_report.py::test_limitations_always_present`
- **P6** Seeded runs include `seeded_scenario`; non-seeded runs have it `null`; Markdown contains the notice only for seeded. Test: `tests/test_report.py::test_seeded_disclosure_only_when_seeded`
- **P7** No report string matches `/proven|formal(ly)? verif|equivalence proof/i` outside the "Not formal verification" disclaimer. Test: `tests/test_report.py::test_no_formal_proof_claims`
- **P8** `report.json` on disk equals the stored `report` artifact. Test: `tests/test_report.py::test_disk_and_store_reports_match`
- **P9** MCP `generate_report(format=json)` equals `GET /api/runs/{id}/report`. Test: `tests/test_mcp_server.py::test_generate_report_matches_api`
- **P10** `program.legacy_immutable_verified` is true only if the final reference hash check passed; a run ended by `ReferenceChanged` is never labeled validated. **Known gap:** `build_report` currently hardcodes `legacy_immutable_verified: True`, so this property would fail for the `ReferenceChanged` case until the builder takes the flag from run info. Test: `tests/test_report.py::test_reference_change_never_validated`
