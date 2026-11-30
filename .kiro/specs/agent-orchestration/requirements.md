# Requirements: agent-orchestration

Bounded, auditable state machine over the five agents. Code: `orchestrator.py`, `store.py`, `api/app.py` run endpoints.

Planned tests: `tests/test_orchestrator.py`, `tests/test_api.py`.

### R1 State machine
1.1 THE Orchestrator SHALL progress `LEGACY -> ARCHAEOLOGY -> SPECIFICATION -> RESURRECTION -> (TESTING -> REPAIR)* -> VALIDATION -> AUDIT`, persisting a `stage` event with status `started`/`completed`/`failed` for each.
1.2 THE terminal outcome SHALL be one of `VALIDATED`, `UNRESOLVED`, `BUDGET_EXHAUSTED`, `STAGNATED`, `ERROR`.

### R2 Budgets
2.1 WHEN wall-clock time exceeds `max_wall_seconds` (default 900) or tokens exceed `max_tokens` (default 200,000) at the start of a testing iteration, THE run SHALL end `BUDGET_EXHAUSTED`.
2.2 THE API SHALL bound `max_iterations` to 0..8 and `seed` to 0..2^31.

### R3 Reference immutability
3.1 THE Orchestrator SHALL compare the COBOL SHA-256 to its start-of-run value before and after each testing iteration, before held-out validation and at run end.
3.2 IF the hash differs, THEN THE run SHALL end `ERROR` with a `reference_modified` event and SHALL NOT report `VALIDATED`.

### R4 Persistence
4.1 THE SYSTEM SHALL persist runs, ordered events (per-run `seq`) and named artifacts in SQLite, and write `impl_<n>.py` and `report.json` under `data/runs/<run_id>/`.
4.2 WHEN an unexpected exception occurs, THE run SHALL record an `error` event with a trace tail and end `ERROR`.
4.3 THE SYSTEM SHALL record every LLM call (role, provider, model, replayed, tokens, latency, cost) as an `llm_call` event.

### R5 Streaming and trace access
5.1 `GET /api/runs/{id}/events?after=N` SHALL return events with `seq > N` in order.
5.2 `GET /api/runs/{id}/stream` SHALL emit Server-Sent Events and terminate after `run_finished`.
5.3 THE MCP tool `get_execution_trace` SHALL return the same events.

### R6 Reproducibility
6.1 THE run config (seeds, caps, suite sizes, mode) SHALL be persisted and reproduced in the report.
6.2 Testing iteration `it` SHALL use seed `seed + it*7919`.

### R7 Run start
7.1 `POST /api/runs` SHALL return 202 with a `run_id`; `mode=seeded` without a seeded scenario, or `mode=reference` without `correct.py`, SHALL return 400.
