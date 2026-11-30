# Kiro capabilities used by NECRO (verified)

Verified on 2026 docs and local tooling: `kiro-cli 3.7.1`, Kiro IDE 1.5.49 installer present in the repo root. Each claim lists its source. Anything not checkable is under "Not verified".

## Important correction to the planning assumptions
Current Kiro (IDE 1.0+ and CLI V3) no longer uses `.kiro/hooks/*.kiro.hook` with `fileEdited`/`askAgent`/`runCommand`. Hooks are standalone JSON files `.kiro/hooks/<name>.json` with a `version: "v1"` schema and PascalCase triggers. The old names map as: `fileEdited` -> `PostFileSave`, `fileCreated` -> `PostFileCreate`, `fileDeleted` -> `PostFileDelete`, `promptSubmit` -> `UserPromptSubmit`, `agentStop` -> `Stop`, `agentSpawn` -> `SessionStart`, `userTriggered` has no v1 equivalent. NECRO uses the v1 schema.
Sources: https://kiro.dev/docs/hooks/ , https://kiro.dev/docs/ide/whats-new-v1/hooks.md

## (a) Steering
- Markdown in `.kiro/steering/` (workspace) or `~/.kiro/steering/` (global). Workspace wins on conflict.
- Optional YAML front matter at file start: `inclusion: always | fileMatch | manual | auto`. `fileMatch` takes `fileMatchPattern` (string or array of globs). `auto` requires `name` and `description`. No front matter behaves as always-included foundation context.
- Custom CLI agents do **not** load steering automatically; add `"resources": ["file://.kiro/steering/**/*.md"]`. Limits: 32 `file://` files, 100,000 characters total, 50,000 per file.
- Source: https://kiro.dev/docs/steering/ , https://kiro.dev/docs/custom-agents/configuration-reference/

## (b) Specs
- `.kiro/specs/<name>/requirements.md` (or `bugfix.md`), `design.md`, `tasks.md`. Requirements use EARS (`WHEN ... THE SYSTEM SHALL ...`). Design includes architecture, interfaces, error handling, testing strategy. Tasks are trackable items; optional tasks can be marked.
- Correctness / property-based testing: IDE only (CLI "—"); Kiro extracts properties from EARS requirements into the design phase. The docs state it is evidence, not formal verification.
- Exact checkbox syntax for `tasks.md` is not specified on the pages read; NECRO uses standard Markdown `- [ ]` / `- [x]`.
- Source: https://kiro.dev/docs/specs.md , .../specs/feature-specs/requirements-first.md , .../specs/correctness.md

## (c) Hooks
**IDE and CLI V3 standalone hook file** `.kiro/hooks/<any-name>.json` (global: `~/.kiro/hooks/` in CLI V3):
```json
{"version":"v1","hooks":[{"name":"...","description":"...","trigger":"PostFileSave","matcher":"regex","action":{"type":"command","command":"..."},"timeout":60,"enabled":true}]}
```
- Fields: `version` (req.), `hooks[]` with `name`, `trigger` (req.), `matcher` (optional; regex on file path for file events, tool selector/regex for tool events), `action.type` = `command` | `agent` (`command` needs `command`, `agent` needs `prompt`), `timeout` seconds (default 60, 0 disables), `enabled`, `confirm` (Stop command hooks only), `description`.
- Triggers (v1 IDE table): `SessionStart, Stop, UserPromptSubmit, PreTaskExec, PostTaskExec, PreToolUse, PostToolUse, PostFileCreate, PostFileSave, PostFileDelete`. CLI V3 and Kiro Web support subsets; see the table at https://kiro.dev/docs/hooks/types/ .
- Command hooks receive a JSON event on stdin; exit 0 puts stdout in agent context; other non-zero exit sends stderr to the agent; exit 2 blocks `PreToolUse`, `UserPromptSubmit`, `PreTaskExec`. Agent actions inject a prompt and cannot block.
- File triggers fire when **the agent** creates/saves/deletes files (per docs wording), not on every manual editor save.
- Tool matcher tags: `read`, `write`, `shell`, `web`, `spec`, `@mcp`, `@builtin`, `@<server>`, `@<server>/<tool>`; MCP tool IDs in events are `mcp_<server>_<tool>`.

**CLI custom agent** (`.kiro/agents/<name>.json` or `.md` with YAML front matter; global `~/.kiro/agents/`): fields `name, description, prompt, mcpServers, tools, permissions.rules[{capability,match,effect}], resources, hooks, includeMcpJson, model, welcomeMessage`. `hooks` is an array in the same shape as standalone hooks (PascalCase triggers). The CLI 2.x object form (`agentSpawn`, `preToolUse`, ... keyed by camelCase) is still accepted as legacy input; `agentSpawn` is accepted as an alias of `SessionStart`. NECRO uses the current array form.
Permission capabilities include `fs_read, fs_write, shell, web_fetch, web_search, mcp, subagent, ...`; effects `allow|ask|deny`; deny wins.
- Source: https://kiro.dev/docs/custom-agents/configuration-reference/ , https://kiro.dev/docs/hooks/types/

**Locally verified:** `kiro-cli agent validate --path .kiro/agents/necro.json` exits 0. A deliberately malformed file (`/tmp/bad.json`, invalid trigger) exits 1, so the validator does check structure. The hook guard command in `protect-legacy-reference.json` was run by hand: exit 2 for a `legacy/` path, exit 0 for a `modern/` path. Note `kiro-cli agent validate` takes `--path`, not a positional argument.

## (d) MCP
- Workspace `.kiro/settings/mcp.json`, user `~/.kiro/settings/mcp.json`; merged, workspace wins; agent `mcpServers` wins over both.
- Local server fields: `command` (req.), `args`, `env` (supports `${VAR}`), `disabled`, `autoApprove` (tool names, `"*"` allowed), `disabledTools`. CLI also accepts `timeout`, `requestTimeout`.
- Config hot-reloads on save.
- `kiro-cli mcp add --name N --scope workspace --command C --args A [--args B] --env K=V [--force]` verified by running it in `/tmp/mcptest`; it wrote exactly `{"mcpServers":{"N":{"command","args","env"}}}` to `.kiro/settings/mcp.json`.
- Source: https://kiro.dev/docs/mcp/configuration/ , `kiro-cli mcp add --help`

## (e) Kiro Crew (documentation only)
Docs describe Crew as an open-source personal AI agent that runs locally or remotely, with a desktop app, web dashboard (`http://localhost:5476`), CLI (`kirocrew`), chat-app interfaces, subagents, scheduling, memory, a Task Runner that executes a spec file with checkpoints, and a per-workspace Steering feature that reads `.kiro/steering/`. `kiro-cli crew` exists and "launches Kiro Crew, installing it if needed". Download is available for macOS (`.dmg`), Windows and Linux; Crew's first launch guides installing `kiro-cli` and sign-in.
NECRO makes **no** claim that its pipeline runs inside Crew, uses the Crew Task Runner, or has Crew-specific eligibility. `KiroCrew.dmg` in the repo root is an installer only. Sources: https://kiro.dev/docs/crew.md , https://kiro.dev/llms.txt

## Not verified
- Hook file JSON was validated for syntax only (`python -m json.tool`). No CLI validator for standalone `.kiro/hooks/*.json` was found, and the IDE was not launched, so IDE loading, regex dialect (e.g. lookahead support), and whether `PostFileSave` fires for edits made outside the agent are unconfirmed. Matchers avoid lookaheads for that reason.
- The `confirm` block on the `Stop` hook follows the documented schema but its IDE behavior was not observed.
- Whether relative `command`/`args` paths in `mcp.json` resolve against the workspace root is not documented (`kiro-cli mcp list` accepts them). If the server fails to start, replace with absolute paths.
- The MCP server (`mcp-server/server.py`) did not exist when the config was written, so `kiro-cli mcp status necro` was not run.
- `make` targets referenced by hooks were not present at authoring time.
- Whether the `Stop` hook's `make test && make report` suits every session (runtime cost) is a judgment, not a verified fact.
- Kiro Crew eligibility rules for the hackathon category: not found in the docs; check the contest rules separately.

## Executed checks (this repository)
- `kiro-cli mcp list` shows the `necro` server; `kiro-cli mcp status --name necro` reports the configured command and env.
- **End-to-end MCP call from Kiro CLI (verified):**
  `kiro-cli chat --no-interactive --trust-tools='@necro/execute_legacy' "Call the necro MCP tool execute_legacy ..."` ran `@necro/execute_legacy`, which executed the compiled COBOL binary in the sandbox and returned `OK   -0000002987500000007500000000000` (fee `0.75`).
- `kiro-cli agent validate --path .kiro/agents/necro.json` exits 0 and `kiro-cli agent list` lists `necro` (Workspace, v3 format).
- **Not working:** `kiro-cli chat --no-interactive --agent necro` (both default engine and `--v2`) fails with `Mode 'necro' not found` on this CLI version. Interactive selection of the agent was not tested. The MCP server is reachable from the default agent through the workspace `mcp.json`.
