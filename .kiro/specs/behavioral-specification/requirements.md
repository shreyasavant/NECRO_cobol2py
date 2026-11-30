# Requirements: behavioral-specification

Deterministic extraction of a behavioral specification from COBOL. Code: `backend/necro/analysis/cobol.py`, `Archaeologist` in `agents/roles.py`, `legacy/<id>/invariants.py`.

Planned tests: `tests/test_analysis.py`, `tests/test_properties.py`.

### R1 I/O contract enforcement
1.1 IF a program lacks `ASSIGN TO KEYBOARD` or a `DISPLAY OUT-REC` statement, THEN THE SYSTEM SHALL raise `CobolContractError` naming the violated clause.
1.2 WHEN a program defines `IN-REC` and `OUT-REC`, THE SYSTEM SHALL build `Layout`s with field name, kind (`alnum`/`numeric`), offset, length, digits, scale, sign and PIC.
1.3 WHEN an upload violates the contract, THE SYSTEM SHALL respond HTTP 422 and store nothing.

### R2 Fixed-width codec
2.1 FOR ANY value representable in a field, THE SYSTEM SHALL encode then decode to an equal value.
2.2 IF a value has more fractional digits than the field scale, is negative in an unsigned field, or exceeds the field width, THEN `Layout.encode` SHALL raise `ValueError`.
2.3 WHEN a numeric field's bytes are not a valid number, `Layout.decode` SHALL return `RawText` (modeling `IS NOT NUMERIC` input).
2.4 IF a line length differs from the layout width, THEN `Layout.decode` SHALL raise `ValueError`.

### R3 Rule extraction
3.1 THE SYSTEM SHALL index IF, EVALUATE/WHEN, COMPUTE and MOVE statements as `Rule`s with source line and literals.
3.2 THE SYSTEM SHALL collect numeric literals (boundary seeds), reject codes (`MOVE "Rnn"`), paragraph ranges and working-storage items.

### R4 Specification artifact
4.1 THE Archaeologist SHALL emit `program_id`, `source_sha256`, `io_contract` (with API keys), `operations`, `reject_codes`, `paragraphs`, `rules`, `boundary_literals`, `rounded_fraction_literals`, `working_storage`, `invariants`, `metamorphic_relations`, `numeric_semantics`, `limitations`.
4.2 THE Archaeologist SHALL state `ROUNDED` means half away from zero and fixed-point fields never use float.
4.3 THE Archaeologist SHALL list its static-analysis limitations (PERFORM loops, tables, REDEFINES, file I/O beyond stdin/stdout out of scope).
4.4 THE analysis SHALL be deterministic, use no LLM and execute no code.

### R5 Business invariants
5.1 WHERE a program has `invariants.py`, THE SYSTEM SHALL load `INVARIANTS` and `METAMORPHIC`.
5.2 FOR ANY generated input, an invariant that applies to the COBOL output SHALL hold on the COBOL output; a violation indicates a defective invariant.

### R6 API key mapping
6.1 THE SYSTEM SHALL map COBOL names to API keys by dropping `IN-`/`OUT-`, lower-casing and replacing `-` with `_`.
