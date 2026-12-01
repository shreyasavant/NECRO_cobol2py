# Tasks: agent-orchestration

- [x] 1. State machine with persisted stage events
- [x] 2. Iteration, token and wall-clock budgets
- [x] 3. Reference hash checks at each boundary
- [x] 4. SQLite store (runs, events, artifacts)
- [x] 5. REST run endpoints and SSE stream
- [x] 6. Per-call LLM accounting (`llm_call` events)
- [x] 7. Seeded and reference modes executed end to end (4 recorded runs in `data/runs/`)
- [x] 8. `mode=kiro` and `mode=kiro-repair` runs with live Kiro CLI (3 recorded runs)
- [ ] 9. Run resume after process crash (not implemented)
- [ ] 10. Write tests for P1-P8 and reconcile names
