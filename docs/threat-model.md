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

## Public demo mode (PUBLIC_DEMO=true)
| Threat | Control |
|---|---|
| Arbitrary code execution by visitors | No upload, prompt or code endpoints exist; only files returned by `versions()` (repository paths) execute |
| Path/selector injection | Program and version are looked up in allow-lists; unknown values are 404; strict pydantic models reject extra fields |
| Malformed or oversized input | Field-by-field validation against the COBOL PIC (printable ASCII, length); 16 KiB body cap |
| Resource exhaustion | Global job cap, one active run per visitor, per-minute rate limits per bucket, wall-clock deadline in every sandbox call, bounded case count, bounded legacy-output cache, TTL eviction |
| Reading other visitors' runs | No listing; runs addressed by 192-bit random ids; reports omit the full id |
| Secret exposure | The public image needs no secrets; `LIVE_KIRO_ENABLED=false`; tests assert a planted `KIRO_API_KEY` never appears in public responses |
| Misleading results | Timeouts and errors are explicit statuses with no metrics; reviewed patches labeled "not live AI"; report states its tested scope |

## Live Kiro mode (developer machine or private worker only)
Kiro CLI runs headless with `--trust-tools=` (no tools), in a fresh empty directory (no workspace hooks, agents or MCP servers), with a minimal environment (PATH, HOME, KIRO_API_KEY). Its output is untrusted text: code is screened (`screen_python`) and executed only in the sandbox; the COBOL oracle decides acceptance. `LIVE_KIRO_ENABLED=false` is the emergency switch.

## Known limitations
- The Docker backend shares the host kernel. For hostile multi-tenant use, add gVisor/Firecracker and run sandboxes on a separate host.
- The hosted public service uses process limits (rlimits, timeouts, process-group kill), not container or network isolation, because Render offers no nested Docker. This is acceptable only because public mode executes nothing but reviewed repository code.
- The local laboratory mode has no authentication and exposes uploads and run history; never deploy it publicly (`PUBLIC_DEMO` must be `true` on any shared host).
- The local fallback cannot enforce address-space limits on macOS and its seatbelt profile is a deprecated Apple interface.
- The COBOL binary inside the sandbox is compiled by `cobc` from untrusted source; compilation runs under rlimits locally and in the container with no network under Docker.
- Static screening is bypassable by a determined attacker; do not rely on it.
