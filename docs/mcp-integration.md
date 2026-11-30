# NECRO MCP integration

NECRO exposes its pipeline to Kiro through an MCP stdio server, `mcp-server/server.py` (Python `mcp` package, listed in `backend/pyproject.toml`). The server is written separately from this document; the tool contract below is the agreed interface. Tests: `tests/test_mcp_server.py` (planned).

## Configuration
Workspace file `.kiro/settings/mcp.json` (also embedded in `.kiro/agents/necro.json`):
```json
{"mcpServers":{"necro":{"command":"backend/.venv/bin/python","args":["mcp-server/server.py"],
 "env":{"NECRO_SANDBOX":"auto"},"disabled":false,
 "autoApprove":["inspect_specification","get_counterexamples","get_execution_trace","generate_report"]}}}
```
- Paths are relative to the workspace root. Kiro's docs do not state the server's working directory; if the server does not start, switch to absolute paths.
- `autoApprove` lists only tools that read persisted data. `compile_cobol`, `execute_legacy`, `execute_modern` and `run_differential_tests` run code in the sandbox and ask for approval each time.
- No secrets belong in this file. Live-LLM keys stay in the shell environment.

Register the same server from the CLI (syntax verified against `kiro-cli mcp add --help`):
```
kiro-cli mcp add --name necro --scope workspace \
  --command backend/.venv/bin/python --args mcp-server/server.py \
  --env NECRO_SANDBOX=auto --force
kiro-cli mcp list
kiro-cli mcp status necro
kiro-cli --agent necro        # custom agent from .kiro/agents/necro.json
```
Validate the agent file: `kiro-cli agent validate --path .kiro/agents/necro.json`.

## Tools
All tools take `program_id` (string, e.g. `banking`, `inventory`, or an uploaded id) or a `run_id` (`YYYYMMDD-HHMMSS-xxxxxx`). `record` is one fixed-width input line (the COBOL `IN-REC` text). `implementation` uses the same selectors as the REST API: `reference`, `seeded`, or `run:<run_id>:<n>`. Return values are JSON objects. Errors are returned as MCP tool errors with a message, never as a silent empty result.

| Tool | Args | Returns | Backing code |
|---|---|---|---|
| `compile_cobol` | `program_id` | compiler version, sandbox backend, binary SHA-256, source SHA-256, record widths | `Executor.compiled`, `sandbox.compile_cobol` |
| `execute_legacy` | `program_id`, `record` | `{input, output_line, output_fields, sandbox}` from the compiled COBOL binary | `Executor.run_legacy`, `out_api` |
| `execute_modern` | `program_id`, `implementation`, `record` | `{output_line, output_fields, error, sandbox}` from the Python module run in the sandbox | `Executor.run_modern`, `encode_modern` |
| `run_differential_tests` | `program_id`, `implementation`, `seed?`, `quick?` | validation summary: `n_cases`, `n_mismatches`, `mismatch_categories`, clusters, minimized counterexamples, invariant and metamorphic results, determinism, `passed`, `sandbox_backend` | `verification.engine.validate`. `quick` means a reduced `SuiteSpec` size; it is a smaller test, not a different standard |
| `get_counterexamples` | `run_id`, `iteration?` | minimized counterexamples from artifact `validation_<iteration>` (default: latest) | `store.get_artifact` |
| `inspect_specification` | `program_id` | Archaeologist spec (layouts, rules, reject codes, boundary literals, invariants, limitations) | `Archaeologist().run` |
| `get_execution_trace` | `run_id`, `after?` | ordered persisted events with `seq > after` | `store.events_since` |
| `generate_report` | `run_id`, `format: json|markdown` | the `necro.report/1` report or its Markdown rendering | `store` artifact `report`, `reports.builder.to_markdown` |

Semantics worth knowing:
- `execute_legacy` and `execute_modern` on the same `record` is the smallest differential experiment; equal `output_line` values mean the byte-identical comparison `compare()` uses passes for that record.
- A run `report` for a seeded run contains `seeded_scenario`; relay it when summarizing.
- `run_differential_tests` is a bounded, single-implementation check. It does not start the Repair loop and does not claim `VALIDATED`; only the orchestrator's held-out stage does.

## How a judge can inspect a workflow
1. `make demo` (or start `make up` and use the dashboard) to produce a seeded run; note the `run_id`.
2. In Kiro with the `necro` agent: ask "inspect the banking specification" (`inspect_specification`), then "show counterexamples for run <id> iteration 0" (`get_counterexamples`). Expected: minimized records for the injected defects D01 and D05 of `modern/banking/seeded.json`, with COBOL output vs modern output.
3. "Show the execution trace for run <id>" (`get_execution_trace`) lists every stage event in order: `LEGACY` through `AUDIT`, including `reference_verified`.
4. Reproduce one disagreement by hand: `execute_legacy` and `execute_modern` with `implementation=seeded` on a counterexample `line`.
5. "Generate the markdown report for run <id>" (`generate_report`). Check the status label, the seeded disclosure and the limitations list.
Equivalent without Kiro: `GET /api/runs/{id}/events`, `/artifacts/validation_0`, `/report`.
