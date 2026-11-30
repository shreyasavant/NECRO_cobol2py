# Design: legacy-runtime

## Architecture
`Program` (`programs.py`) -> `Executor` (`verification/engine.py`) -> `get_sandbox()` -> `DockerSandbox | LocalSandbox` (`sandbox/runner.py`). `NECRO_SANDBOX=docker|local|auto`; `auto` picks Docker only if `docker image inspect necro-sandbox:latest` succeeds.

## Interfaces
- `sandbox.compile_cobol(src: Path) -> CompiledProgram(binary, source_sha256, compiler, backend, record)`
- `sandbox.run_cobol(prog, lines) -> RunResult(lines, ExecRecord)`
- `Executor.run_legacy(lines) -> list[str]` (cached, chunked, validates rc/timeouts/line count)
- `Program.source_sha256` (SHA-256 of file bytes)

## Failure modes
| Failure | Behavior |
|---|---|
| `cobc` absent | `SandboxError("cobc (GnuCOBOL) not found")` |
| Compile error | `SandboxError` with rc and stderr; upload endpoint deletes the upload |
| Timeout | process group killed, `timed_out=True`, `Executor` raises |
| Docker requested but image absent | `SandboxError`; no silent downgrade |
| Output over 8 MiB | truncated, `truncated=True`; line-count check then fails |

## Correctness Properties
Tests are **planned**; names to be reconciled with `tests/`.
- **P1** For any source, compiling it twice yields the same binary path and the second call does not recompile. Test: `tests/test_legacy_runtime.py::test_compile_is_content_addressed`
- **P2** For any list of N valid records, `run_legacy` returns N lines. Test: `tests/test_legacy_runtime.py::test_output_line_count_matches_input`
- **P3** For any record, two executions give identical output. Test: `tests/test_legacy_runtime.py::test_legacy_execution_is_deterministic`
- **P4** A fake sandbox returning a short line list or non-zero rc makes `run_legacy` raise `SandboxError`. Test: `tests/test_legacy_runtime.py::test_failed_execution_raises_not_partial`
- **P5** Every compile and run adds an `ExecRecord` whose `backend` equals the sandbox name. Test: `tests/test_sandbox.py::test_exec_records_name_backend`
- **P6** Changing one byte of a copied `.cbl` changes `source_sha256` and the build path. Test: `tests/test_legacy_runtime.py::test_hash_tracks_source_bytes`
- **P7** A sample of bundled `examples.json` cases reproduces the documented COBOL outputs. Test: `tests/test_legacy_runtime.py::test_bundled_examples_match_cobol`
