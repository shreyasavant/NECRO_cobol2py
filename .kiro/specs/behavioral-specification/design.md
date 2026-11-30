# Design: behavioral-specification

## Architecture
`analyze(src) -> ProgramAnalysis` (`clean_source` -> `_parse_data` -> `build_layout` x2 -> `extract_rules` -> paragraphs/literals/reject codes). `Archaeologist.run(program)` composes the analysis with invariants and rounding fractions (`verification/cases.rounding_fractions`) into the spec dict. Served at `GET /api/programs/{id}` and via MCP `inspect_specification`.

## Interfaces
`Layout.encode(values) -> str`, `Layout.decode(line) -> dict`, `Field.max_value/unit`, `RawText`, `Program.field_keys()`, `Program.invariants()`.
Invariant tuple: `(id, description, applies(inp,out), holds(inp,out))`. Metamorphic tuple: `(id, description, applies, derive, relation)`.

## Failure modes
Contract violation -> `CobolContractError` (HTTP 422). Unparseable PIC or layout -> `CobolContractError`/`ValueError`. Unsupported constructs are not detected as errors; they are only disclosed in `limitations`.

## Correctness Properties (planned tests)
- **P1** For any valid record, `decode(encode(r)) == r` for both layouts of every bundled program. Test: `tests/test_analysis.py::test_layout_roundtrip`
- **P2** `encode` rejects over-scale, over-width and negative-unsigned values. Test: `tests/test_analysis.py::test_encode_rejects_unrepresentable`
- **P3** `decode` of a line with a non-numeric numeric field yields `RawText` and never raises. Test: `tests/test_analysis.py::test_decode_marks_invalid_numeric`
- **P4** A source missing `ASSIGN TO KEYBOARD` or `DISPLAY OUT-REC` raises `CobolContractError`. Test: `tests/test_analysis.py::test_contract_violations_rejected`
- **P5** `Archaeologist().run` called twice returns equal dicts and contains every key in R4.1. Test: `tests/test_analysis.py::test_spec_is_deterministic_and_complete`
- **P6** The spec's `limitations` is non-empty. Test: `tests/test_analysis.py::test_spec_discloses_limitations`
- **P7** For any generated input, each applicable invariant holds on the COBOL output (zero `violated_legacy`). Test: `tests/test_properties.py::test_invariants_hold_on_cobol_reference`
- **P8** `api_key` is idempotent in shape and unique across a program's fields. Test: `tests/test_analysis.py::test_api_keys_unique`
