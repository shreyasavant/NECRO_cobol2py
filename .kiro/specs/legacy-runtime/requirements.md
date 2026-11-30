# Requirements: legacy-runtime

Compile and execute the unmodified COBOL programs as the executable oracle. Code: `backend/necro/sandbox/runner.py`, `Executor` in `verification/engine.py`, `programs.py`.

Planned tests live in `tests/test_legacy_runtime.py` and `tests/test_sandbox.py`.

### R1 Sandboxed compilation
1.1 WHEN a program is compiled, THE SYSTEM SHALL invoke `cobc -x -std=default` inside the selected sandbox and return a `CompiledProgram` with the source SHA-256 and compiler version.
1.2 WHEN `cobc` is missing (local) or compilation returns non-zero or produces no binary, THE SYSTEM SHALL raise `SandboxError` containing the return code and stderr.

### R2 Content-addressed build cache
2.1 WHEN a binary for the same source SHA-256 and backend already exists, THE SYSTEM SHALL reuse it without recompiling.
2.2 WHEN the source bytes change, THE SYSTEM SHALL produce a different binary path (path contains the first 16 hex chars of the SHA-256).

### R3 Record-oriented execution
3.1 WHEN N input lines are executed, THE SYSTEM SHALL return exactly N output lines in order.
3.2 IF the process times out, exits non-zero, or returns a different number of lines, THEN THE SYSTEM SHALL raise `SandboxError` rather than return partial results (`Executor.run_legacy`).
3.3 WHEN more than 20,000 distinct uncached lines are requested, THE SYSTEM SHALL execute them in chunks of at most 20,000.

### R4 Determinism and caching
4.1 WHEN the same input line is executed twice, THE SYSTEM SHALL return identical output.
4.2 THE SYSTEM SHALL cache legacy outputs by `(source_sha256, input_line)` and never reuse a cache entry across different source hashes.

### R5 Execution evidence
5.1 WHEN any compile or run occurs, THE SYSTEM SHALL append an `ExecRecord` (kind, backend, duration, return code, timed_out, truncated, n_inputs, target SHA-256) to `Executor.records`.
5.2 THE SYSTEM SHALL record the backend name (`docker` or `local`) so reports can state the isolation level.

### R6 Program registry and reference identity
6.1 THE SYSTEM SHALL discover bundled programs from `legacy/<id>/program.json` and uploaded programs from `data/uploads/<id>/*.cbl`.
6.2 WHEN `source_sha256` is requested, THE SYSTEM SHALL hash the file bytes currently on disk (no caching), so modification is detectable.
