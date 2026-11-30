# Requirements: user-interface

Dashboard that renders persisted evidence. Code: `frontend/src/**` (React/TS), served by `api/app.py` from `frontend/dist` when built. Visual rules: `.kiro/steering/design-system.md`.

Planned tests: `frontend/tests` (vitest), `frontend/e2e` (Playwright), `tests/test_api.py` for the endpoints the UI uses.

### R1 Evidence-only display
1.1 THE UI SHALL render stage state, metrics, diffs and counterexamples only from API responses and persisted SSE events.
1.2 IF a value is absent (`null`), THEN THE UI SHALL show "n/a" and SHALL NOT substitute zero.
1.3 THE UI SHALL contain no hard-coded run results.

### R2 Pipeline view
2.1 WHEN an event with the same `seq` is delivered again (SSE reconnect), THE pipeline reducer SHALL ignore it.
2.2 THE UI SHALL show the stages `LEGACY, ARCHAEOLOGY, SPECIFICATION, RESURRECTION, TESTING, REPAIR, VALIDATION, AUDIT` with `idle|running|done|failed` status derived from `stage` events.
2.3 THE UI SHALL show the TESTING/REPAIR loop iterations with `n_cases`, `n_mismatches`, `passed`.

### R3 Disclosure and claims
3.1 WHEN a run has mode `seeded`, THE UI SHALL display the seeded-scenario disclosure and injected defect ids.
3.2 THE UI SHALL display the report's `status.label` verbatim and SHALL NOT use "proven" or "verified" without "on executed tests".
3.3 THE UI SHALL show the sandbox backend and mark the local fallback as weaker isolation.

### R4 Interactions
4.1 THE UI SHALL start runs via `POST /api/runs`, and run a single legacy-vs-modern comparison via `POST /api/execute`.
4.2 THE UI SHALL display counterexamples as legacy-vs-modern field diffs.
4.3 THE UI SHALL allow downloading the JSON and Markdown report.

### R5 Failure handling
5.1 IF an API call fails, THEN THE UI SHALL show the server's `detail` message, including backend-unreachable errors.
