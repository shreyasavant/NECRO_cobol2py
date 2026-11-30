# Requirements: security-and-isolation

Contain untrusted COBOL and generated Python. Code: `sandbox/runner.py`, `screen_python`, `api/app.py`, `programs.py`. See `.kiro/steering/security.md`.

Planned tests: `tests/test_sandbox.py`, `tests/test_api.py`, `tests/test_properties.py`.

### R1 Docker isolation
1.1 WHEN the Docker sandbox is used, THE SYSTEM SHALL run containers with `--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, memory and swap capped at 256m, 1 CPU, `--pids-limit 64`, non-root uid 10001 and a `noexec` tmpfs `/tmp`.
1.2 THE source and implementation mounts SHALL be read-only.

### R2 Local fallback
2.1 WHEN Docker is unavailable and mode is `auto`, THE SYSTEM SHALL use `LocalSandbox` with a scrubbed environment, rlimits, a private temp directory, a wall-clock timeout with process-group kill and, on macOS, a `sandbox-exec` profile denying network and writes outside the temp directory.
2.2 THE SYSTEM SHALL record the backend in every `ExecRecord`, `/api/health` and the report, and describe the local backend as weaker.
2.3 IF `NECRO_SANDBOX=docker` and the image is missing, THEN THE SYSTEM SHALL fail with `SandboxError`.

### R3 Resource limits
3.1 Each execution SHALL be limited by timeout (default 30 s) and 8 MiB of captured output; commands SHALL be argv lists, never shell strings.

### R4 Code screening
4.1 THE SYSTEM SHALL reject generated code per `screen_python` (imports, forbidden names, dunder attributes, size, missing `process`).

### R5 Input validation
5.1 THE upload endpoint SHALL enforce id regex, 64 KiB cap, no NUL bytes and the I/O contract, then compile in the sandbox and delete the upload on failure.
5.2 THE API SHALL validate run ids with `RUN_ID_RE` before any filesystem access and accept implementation selectors only of the form `reference`, `seeded`, `run:<run_id>:<n>`.
5.3 THE API SHALL allow CORS only from `localhost:5173` and `127.0.0.1:5173`.

### R6 Secrets
6.1 THE SYSTEM SHALL read LLM credentials only from environment variables and SHALL NOT include them in artifacts, events or reports.

### R7 Reference protection
7.1 THE `necro` Kiro agent SHALL deny `fs_write` to `legacy/**`, and `.kiro/hooks/protect-legacy-reference.json` SHALL block write tools targeting `legacy/`.
