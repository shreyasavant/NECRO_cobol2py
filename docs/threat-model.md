# Threat model

## Assets
The developer's machine and credentials, the integrity of the COBOL oracle, and the integrity of reported results.

## Untrusted inputs
1. Uploaded COBOL source. 2. LLM-generated Python (Resurrection, Repair). 3. LLM text of any kind. 4. Test inputs (arbitrary bytes in fixed-width records).

## Controls
| Threat | Control | Where |
|---|---|---|
| Generated code reads files, opens sockets, spawns processes | Static screening (import allow-list, forbidden names, no dunder attributes) as defense in depth; execution only inside the sandbox | `agents/roles.py::screen_python`, `sandbox/runner.py` |
| Sandbox escape or resource exhaustion | Docker: `--network none`, read-only rootfs, `--cap-drop ALL`, `no-new-privileges`, non-root uid 10001, 256 MB memory without swap, 1 CPU, 64 pids, tmpfs `/tmp` noexec, wall-clock timeout, 8 MiB output cap | `DockerSandbox._base` |
| Same, without Docker | Local fallback: scrubbed env, rlimits, private temp dir, process-group kill, macOS seatbelt denying network and writes outside the temp dir. Weaker; every execution record names its backend | `LocalSandbox` |
| Shell injection | argv lists only, no `shell=True`; program and run ids validated by regex; implementation selectors whitelisted | `runner.py`, `api/app.py` |
| Path traversal | `RUN_ID_RE`, `ID_RE`, `resolve_impl` whitelist, static file serving checks the resolved parent | `api/app.py` |
| Credential leakage to sandboxes | Sandbox env is scrubbed (local) or fresh container env (Docker); API keys are read only by the API process; tests assert keys never reach events/artifacts | `tests/test_orchestrator.py::test_secrets_not_persisted` |
| Tampering with the oracle | SHA-256 of the COBOL source checked before/after each stage; `legacy/PROTECTED.sha256` and `make verify-reference`; Kiro agent denies writes to `legacy/**` | `Orchestrator.verify_reference`, `scripts/verify_reference.py` |
| Weakened validation to force a pass | Pass criteria are code, not LLM output; the repair agent receives no tool to edit tests; held-out suite hidden from repair | `engine.validate`, `orchestrator.py` |
| Oversized or malicious upload | 64 KiB cap, contract check, sandboxed compile; failed compile deletes the upload | `programs.register_upload`, `api/app.py::upload` |

## Known limitations
- The Docker backend shares the host kernel. For hostile multi-tenant use, add gVisor/Firecracker and run sandboxes on a separate host.
- `docker-compose.yml` mounts the Docker socket into the API container so it can start sandbox containers. That grants the API container control of the host Docker daemon. Do not expose the API to untrusted networks.
- The API has no authentication; it is a local development and demonstration tool.
- The local fallback cannot enforce address-space limits on macOS and its seatbelt profile is a deprecated Apple interface.
- The COBOL binary inside the sandbox is compiled by `cobc` from untrusted source; compilation runs under rlimits locally and in the container with no network under Docker.
- Static screening is bypassable by a determined attacker; do not rely on it.
