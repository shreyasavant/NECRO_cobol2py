# Design: security-and-isolation

## Architecture
Two sandboxes behind one interface (`compile_cobol`, `run_cobol`, `run_python`). Python modules run via `python -I pyrunner.py impl.py` (isolated mode) copied into a temp dir. Layers: static screening -> sandbox -> output caps -> hash check of reference.

## Failure modes
Container escape or kernel-level issues are out of scope; the local fallback offers no memory limit on macOS (`RLIMIT_AS` not enforced) and relies on `sandbox-exec`. Screening can be bypassed by obfuscation; the sandbox is the boundary. LLM-generated code may be hostile; it never runs outside the sandbox.

## Correctness Properties (planned tests)
- **P1** `screen_python` rejects each forbidden import/name/dunder in a parametrized set. Test: `tests/test_properties.py::test_screening_rejects_forbidden_constructs`
- **P2** A module attempting network access or writing outside its temp dir fails inside `LocalSandbox` (skipped when `sandbox-exec` is unavailable). Test: `tests/test_sandbox.py::test_local_sandbox_blocks_network_and_writes`
- **P3** A module that loops forever is killed by timeout and reported as `timeout`, not a pass. Test: `tests/test_sandbox.py::test_timeout_kills_process_group`
- **P4** Output above 8 MiB sets `truncated`. Test: `tests/test_sandbox.py::test_output_is_capped`
- **P5** Upload with bad id, over 64 KiB, NUL byte, or contract violation is rejected without creating `data/uploads/<id>`. Test: `tests/test_api.py::test_upload_validation`
- **P6** Run ids not matching `RUN_ID_RE` return 400 for every `/api/runs/{rid}...` route; path traversal in `implementation` returns 404. Test: `tests/test_api.py::test_run_id_and_impl_selector_validation`
- **P7** `DockerSandbox._base` contains all required flags. Test: `tests/test_sandbox.py::test_docker_command_flags`
- **P8** No report, event or artifact for an LLM-mode run contains the value of `NECRO_LLM_API_KEY` (fake key injected). Test: `tests/test_orchestrator.py::test_secrets_not_persisted`
- **P9** `.kiro/agents/necro.json` has a deny rule for `fs_write` on `legacy/**`. Test: `tests/test_properties.py::test_kiro_agent_denies_legacy_writes`
