# Requirements: modernization-engine

Produce a Python module from the COBOL program and the specification. Code: `Resurrection`, `screen_python`, `extract_code`, `contract_text` in `agents/roles.py`; `agents/llm.py`; `modern/<id>/`; `defects.py`; `sandbox/pyrunner.py`.

Planned tests: `tests/test_properties.py`, `tests/test_differential.py`, `tests/test_orchestrator.py`.

### R1 Module contract
1.1 THE generated module SHALL define `process(req: dict) -> dict` for one record; request/response keys SHALL follow the API-key mapping and Decimal/str typing given by `contract_text`.
1.2 WHEN a numeric COBOL field holds non-numeric bytes, THE request value SHALL be a plain `str`.

### R2 Provider independence
2.1 THE SYSTEM SHALL support `ReplayProvider` and `KiroProvider` (Kiro CLI headless) behind the `LLMProvider` protocol, and no other model provider.
2.2 WHEN `mode=seeded` or `mode=reference`, THE SYSTEM SHALL use `ReplayProvider` and label responses `replayed=True` with no token counts.
2.3 IF `mode=kiro` and `LIVE_KIRO_ENABLED` is not true or `kiro-cli` is missing, THEN THE SYSTEM SHALL raise `LLMError` stating why.
2.4 THE SYSTEM SHALL read API keys only from environment variables.

### R3 Static screening
3.1 WHEN code is received from an LLM, THE SYSTEM SHALL extract the largest fenced Python block, or raise `CodeRejected` if none.
3.2 IF the code imports outside `ALLOWED_IMPORTS`, references a name in `FORBIDDEN_NAMES`, accesses a dunder attribute, exceeds 60,000 characters, fails to parse, or lacks `process`, THEN THE SYSTEM SHALL raise `CodeRejected`.

### R4 Reference and defect material
4.1 THE SYSTEM SHALL ship a curated `modern/<id>/correct.py` per bundled program.
4.2 WHEN a catalogued defect is applied, THE SYSTEM SHALL require its `find` pattern to match exactly once, else raise `DefectError`.
4.3 THE SYSTEM SHALL describe each seeded scenario's injected defects and disclosure in `modern/<id>/seeded.json`.

### R5 Execution transport
5.1 THE in-sandbox loader SHALL pass numeric values as `Decimal` (no binary float in transport) and report load failures as `__fatal__` and per-record exceptions as `__error__`.
