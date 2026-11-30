---
inclusion: always
---
# Agent contracts

Source of truth: `backend/necro/agents/roles.py` and `backend/necro/orchestrator.py`. If code and this file disagree, fix this file in the same change.

| Agent | Input | Output | LLM |
|---|---|---|---|
| Archaeologist | `Program` (legacy source analysis) | behavioral spec dict (io_contract, operations, reject_codes, paragraphs, rules, boundary_literals, rounded_fraction_literals, working_storage, invariants, metamorphic_relations, numeric_semantics, limitations) | no |
| Resurrection | spec + COBOL source + I/O contract text | `(code, LLMResponse, assumptions)`; code is one fenced Python block, screened | yes (replay, OpenAI-compatible or Anthropic) |
| AdversarialTesting | legacy `Executor`, implementation **path**, `SuiteSpec`, progress callback | validation dict (per-case status, mismatches, clusters, minimized counterexamples, invariants, metamorphic, determinism, `passed`) | no |
| Repair | up to 6 counterexamples, violated invariants, prior attempts, COBOL source (first 12,000 chars), current modern source | `{root_cause, code, diff, response}`; code screened | yes |
| Auditor | persisted run info, spec, validation artifacts | report `necro.report/1` | no |

## Forbidden
- AdversarialTesting never receives or reads modern source. It only executes the path in the sandbox and hashes the file.
- Repair never sees the held-out suite or its seed results.
- No agent writes to `legacy/`. No agent output changes state without a test result (executable evidence).
- Auditor computes only from artifacts; unknown values are `null`.

## Orchestrator state machine
`INIT -> ARCHAEOLOGY -> SPECIFICATION -> RESURRECTION -> TESTING -> (REPAIR -> TESTING)* -> HELDOUT -> AUDIT`. Stage events emitted: `LEGACY, ARCHAEOLOGY, SPECIFICATION, RESURRECTION, TESTING, REPAIR, VALIDATION, AUDIT`.

Defaults (`RunConfig`): `max_iterations=4`, `max_tokens=200000`, `max_wall_seconds=900`, `seed=1`, `heldout_seed=777001`. Testing iteration `it` uses seed `seed + it*7919`.

## Termination (outcome, reason)
- `VALIDATED`: dev suite passed and held-out suite passed.
- `UNRESOLVED`: iteration cap reached with failures; repair raised `CodeRejected`/`LLMError`; or held-out suite failed.
- `STAGNATED`: repair returned a SHA-256 already seen.
- `BUDGET_EXHAUSTED`: wall-clock or token budget exceeded, checked at the start of each testing iteration.
- `ERROR`: `ReferenceChanged` (COBOL hash differs) or any unexpected exception, with persisted trace.
Replayed responses report no tokens, so token budget does not bind in `seeded`/`reference` mode.

Every transition is persisted via `store.add_event`; the UI and MCP trace read those rows.
