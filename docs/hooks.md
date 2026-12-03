# Agent hooks

Hook files live in `.kiro/hooks/`; the `necro` custom agent (`.kiro/agents/necro.json`) carries the same write guard.

| Hook | Trigger | What it does |
|---|---|---|
| `block-legacy-writes` | PreToolUse (write tools) | Runs `scripts/guard_legacy_write.py`. Blocks (exit 2) any write whose **target path** resolves inside `legacy/`, including relative paths and `..` traversal. File content is not inspected, so docs that mention `legacy/banking/banking.cbl` can be edited. Fails closed on an unparsable event or a write call without a path argument. |
| `verify-reference-after-legacy-*` | PostFileSave / Create / Delete under `legacy/` | `make verify-reference` (SHA-256 manifest in `legacy/PROTECTED.sha256`) |
| `revert-legacy-change` | PostFileSave under `legacy/` | Asks the agent to revert and re-verify |
| `differential-on-modern-edit` | PostFileSave under `modern/` | `make diff-test` |
| `spec-consistency` | PostFileSave under `.kiro/specs/` | `make check-specs` |
| `api-contract` | PostFileSave under `backend/necro/api/` | `make check-contract` |
| `frontend-and-backend-checks` | PostFileSave | `make check-frontend` / `make check-backend` |
| `refresh-report-after-green-tests` | Stop | asks, then `make test && make report` |

Shell commands are not write tools, so the PreToolUse guard does not cover them; the SHA-256 check (`make verify-reference`, CI, and every orchestrator stage) is the backstop.
