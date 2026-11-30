# Requirements: validation-reporting

Auditable reports built only from execution artifacts. Code: `reports/builder.py`, report endpoints in `api/app.py`, MCP `generate_report`.

Planned tests: `tests/test_report.py`, `tests/test_mcp_server.py`.

### R1 Schema and provenance
1.1 THE report SHALL have `schema = "necro.report/1"`, program id and source SHA-256, run id, mode, seeds, sandbox, and wall time.
1.2 THE report SHALL record `reproduction` with the run config, reference SHA-256 and a summary of execution records (count, backends).

### R2 Status wording
2.1 THE status label SHALL come from the fixed label table: `VALIDATED` -> "Behaviorally validated on executed tests", `UNRESOLVED`, `STAGNATED`, `BUDGET_EXHAUSTED`, `ERROR`, `DEV_PASSED`.
2.2 THE report SHALL state the claim scope: "Empirical behavioral validation on executed tests. Not formal verification."
2.3 THE report SHALL always include the `limitations` list.

### R3 Metrics from artifacts
3.1 EVERY metric SHALL be computed from run info and validation artifacts.
3.2 IF the underlying data is missing (no live calls, no invariants, no mutation file, unknown cost), THEN THE metric SHALL be `null`.
3.3 THE token and cost metrics SHALL count only non-replayed LLM calls.
3.4 `total tests` SHALL equal the sum of `n_cases` across iterations plus held-out cases.

### R4 Seeded disclosure
4.1 WHEN `mode=seeded`, THE report SHALL include `seeded_scenario` with disclosure and injected defects, and the Markdown SHALL show a "Seeded demonstration scenario" notice.

### R5 Content
5.1 THE report SHALL include per-iteration records, detected defect clusters with minimized counterexamples, repairs (root cause, diff, before/after), unresolved clusters, held-out results, invariants and assumptions.

### R6 Access
6.1 `GET /api/runs/{id}/report` and `/report.md` SHALL return 404 until a report exists.
6.2 THE MCP `generate_report` SHALL return the same document for `format=json` and its Markdown for `format=markdown`.
