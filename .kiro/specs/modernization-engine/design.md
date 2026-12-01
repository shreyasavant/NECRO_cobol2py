# Design: modernization-engine

## Architecture
`Resurrection.run(program, spec, provider)`: build prompt (COBOL source + `contract_text` + rules), `provider.complete("resurrect", ...)`, `extract_code`, `screen_python`, return `(code, response, assumptions)`. The orchestrator writes it to `data/runs/<id>/impl_0.py`. `make_provider()` selects Replay (seeded/reference) or `provider_from_env()`.
Seeded material is produced by `scripts/build_seeded.py` from `correct.py` + `defects.json` (`apply_defects`).

## Interfaces
`LLMProvider.complete(role, system, prompt, max_tokens) -> LLMResponse(text, provider, model, input_tokens, output_tokens, latency_ms, replayed)`; `screen_python(src)`, `extract_code(text)`, `apply_defects(source, defects)`.

## Failure modes
`CodeRejected` (orchestrator treats as run `ERROR` at resurrection, or `UNRESOLVED` in repair); `LLMError` (HTTP non-200, replay exhausted, no provider); `DefectError`; module load failure surfaces as per-record `__error__` mismatches category `crash`.

## Correctness Properties (planned tests)
- **P1** Any code with a forbidden import, forbidden name or dunder attribute is rejected by `screen_python`. Test: `tests/test_properties.py::test_screening_rejects_forbidden_constructs`
- **P2** `extract_code` returns the longest fenced block and raises when none exists. Test: `tests/test_properties.py::test_extract_code_longest_block`
- **P3** `apply_defects` raises unless the pattern matches exactly once; applied defects change the source. Test: `tests/test_properties.py::test_defects_apply_exactly_once`
- **P4** The curated `correct.py` of each bundled program has zero mismatches against the COBOL oracle on a seeded suite. Test: `tests/test_differential.py::test_reference_module_matches_cobol`
- **P5** `ReplayProvider` returns responses in order, flags `replayed`, and raises `LLMError` when exhausted. Test: `tests/test_orchestrator.py::test_replay_provider_contract`
- **P6** Module source contains no `float(` or float literals used for money in `correct.py`. Test: `tests/test_properties.py::test_reference_modules_use_decimal_only`
- **P7** With `LIVE_KIRO_ENABLED` unset or false, `provider_from_env` raises `LLMError`. Test: `tests/test_orchestrator.py::test_no_live_provider_without_env`
