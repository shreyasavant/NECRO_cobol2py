# Architecture

```
legacy/*.cbl --cobc--> binary (sandbox)  ===== oracle =====\
                                                              >  verification engine  -> report
modern code (LLM / replay) --sandbox--> outputs ============/        ^   |
                                                                      |   v
 Archaeologist -> spec -> Resurrection              AdversarialTesting   Repair (counterexamples only)
                    orchestrator state machine, SQLite event log, SSE -> React UI / MCP
```

## Modules (`backend/necro`)
| Module | Responsibility |
|---|---|
| `analysis/cobol.py` | Parse layouts, rules, literals, paragraphs; encode/decode fixed-width records |
| `sandbox/runner.py` | Compile and execute COBOL / Python in Docker or the local fallback; records every execution |
| `verification/cases.py` | Hypothesis strategies seeded per suite; boundary pools, rounding-tie values, selector-combination sweeps, relational targeting |
| `verification/engine.py` | Differential execution, byte-exact comparison, invariants, metamorphic relations, shrinking, clustering, determinism checks |
| `verification/mutation.py` | AST and catalog mutants to measure suite strength |
| `agents/roles.py`, `agents/llm.py` | Agent contracts; Replay / OpenAI-compatible / Anthropic providers |
| `orchestrator.py` | Bounded state machine with budgets, stagnation guard, reference-immutability checks |
| `reports/builder.py` | Auditor: report from artifacts only |
| `api/app.py`, `store.py` | REST + SSE, SQLite persistence |

## Decisions
1. **Batch execution.** One sandbox call evaluates thousands of records (the COBOL program loops on stdin; the Python runner loops on JSON lines). Per-record containers would make 10k-case suites impractical.
2. **Byte-level comparison.** Modern output is re-encoded to `OUT-REC`; overflow, truncation and scale errors become visible mismatches instead of being hidden by Python's arbitrary precision.
3. **Test generation sees only COBOL.** Boundary values, tie values and relational targets come from the legacy source's literals and PIC clauses. This keeps generation independent of the code under test.
4. **Own shrinker, Hypothesis generator.** Shrinking evaluates whole candidate batches through the sandbox; Hypothesis's per-example shrinker would need one container run per step. Hypothesis seeds generation, and `tests/test_properties.py` uses Hypothesis natively for per-example differential properties.
5. **Replay provider for the seeded scenario.** Keeps the demo free and deterministic. Replayed calls report no tokens or cost.
6. **Held-out gate.** `VALIDATED` requires a second suite with an unseen seed and no regression cases.
7. **Local sandbox fallback.** Kept so the system runs without Docker; always reported.
