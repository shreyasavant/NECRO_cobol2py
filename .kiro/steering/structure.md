---
inclusion: always
---
# Repository structure

```
legacy/<id>/        PROTECTED oracle: <id>.cbl, program.json, invariants.py, examples.json
modern/<id>/        correct.py (curated), defects.json, seeded.json, seeded/{initial,recorded_repair_N}.py
backend/necro/
  analysis/cobol.py       deterministic COBOL parsing: Layout, Field, rules, ProgramAnalysis
  sandbox/{runner,pyrunner}.py   Docker/Local sandboxes; in-sandbox loader for modern modules
  verification/{cases,engine}.py test generation, Executor, compare, invariants, metamorphic, shrink, cluster, validate
  agents/{llm,roles}.py   providers (Replay, Kiro CLI headless); the five agent roles
  public.py               public demo mode: allow-listed versions, bounded in-memory runs, reviewed repairs
  orchestrator.py         bounded state machine
  reports/builder.py      Auditor: build_report, to_markdown
  api/app.py              FastAPI app
  store.py, programs.py, defects.py
mcp-server/server.py      MCP stdio server (tools documented in docs/mcp-integration.md)
frontend/                 dashboard (see design-system.md)
tests/                    executable evidence for spec correctness properties
scripts/build_seeded.py   regenerates seeded scenarios from correct.py + defect catalog
sandbox/Dockerfile        execution image
data/                     runtime state (gitignored): sqlite, runs/<run_id>/, build/, uploads/
benchmarks/results/       mutation_<id>.json consumed by the report when present
docs/                     kiro-capabilities.md, mcp-integration.md
.kiro/                    steering, specs, hooks, agents, settings/mcp.json
```

## Conventions
- COBOL field `IN-OP` becomes API key `op` (`api_key()` in `programs.py`: drop `IN-`/`OUT-`, lower-case, `-` to `_`).
- Run ids match `^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$`. Program ids match `^[a-z][a-z0-9_]{1,30}$`.
- Run artifacts: SQLite `artifacts` table and `data/runs/<run_id>/{impl_N.py,report.json}`.
- Specs under `.kiro/specs/<name>/{requirements,design,tasks}.md`. Each design property names the test that checks it.
