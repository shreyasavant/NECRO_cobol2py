# NECRO MCP integration

NECRO exposes its pipeline to Kiro through an MCP stdio server, `mcp-server/server.py` (Python `mcp` package, listed in `backend/pyproject.toml`). Tests: `tests/test_mcp_server.py`.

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
kiro-cli mcp status --name necro
kiro-cli --agent necro        # custom agent from .kiro/agents/necro.json
```
Validate the agent file: `kiro-cli agent validate --path .kiro/agents/necro.json`.

## Tools
Implemented in `mcp-server/server.py`; checked by `tests/test_mcp_server.py` (tool list, error shape, report parity with the REST API). `record` is an object of API-key fields with string values, e.g. `{"op":"WDR","cat":"P","bal":"2.00","amt":"300.00","days":"0"}` (keys from `inspect_specification` → `io_contract.api_keys.input`). `implementation` is `reference`, `seeded`, or `run:<run_id>:<n>`. Results are JSON text; failures return `{"error": ..., "status"?: ...}`.

| Tool | Args | Returns |
|---|---|---|
| `compile_cobol` | `program_id` | `source_sha256`, `compiler`, `sandbox` |
| `execute_legacy` | `program_id`, `record` | `input_line`, `legacy {line, fields}`, `sandbox` |
| `execute_modern` | `program_id`, `implementation`, `record` | `input_line`, `legacy`, `modern {line, error, fields}`, `match`, `mismatch`, `sandbox` |
| `run_differential_tests` | `program_id`, `implementation="reference"`, `seed=1`, `quick=true` | full validation result minus per-case rows (`n_cases`, `n_mismatches`, clusters, minimized counterexamples, invariants, metamorphic, determinism, `passed`, `sandbox_backend`). `quick` = smaller suite, same pass criteria |
| `get_counterexamples` | `run_id`, `iteration?` | `[{iteration, n_mismatches, counterexamples}]` |
| `inspect_specification` | `program_id` | Archaeologist spec |
| `get_execution_trace` | `run_id`, `after=0` | ordered persisted events |
| `generate_report` | `run_id`, `format="json"|"markdown"` | `necro.report/1` report or Markdown |

## How a judge can inspect a workflow
1. `make demo` (or start `make up` and use the dashboard) to produce a seeded run; note the `run_id`.
2. In Kiro with the `necro` agent: ask "inspect the banking specification" (`inspect_specification`), then "show counterexamples for run <id> iteration 0" (`get_counterexamples`). Expected: minimized records for the injected defects D01 and D05 of `modern/banking/seeded.json`, with COBOL output vs modern output.
3. "Show the execution trace for run <id>" (`get_execution_trace`) lists every stage event in order: `LEGACY` through `AUDIT`, including `reference_verified`.
4. Reproduce one disagreement by hand: `execute_legacy` and `execute_modern` with `implementation=seeded` on a counterexample `line`.
5. "Generate the markdown report for run <id>" (`generate_report`). Check the status label, the seeded disclosure and the limitations list.
Equivalent without Kiro: `GET /api/runs/{id}/events`, `/artifacts/validation_0`, `/report`.
