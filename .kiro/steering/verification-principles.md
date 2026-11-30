---
inclusion: always
---
# Verification principles

1. **The COBOL binary is the oracle.** `legacy/**` is read-only. Its SHA-256 is checked before and after every testing stage, before held-out validation and at the end of a run (`Orchestrator.verify_reference`, raises `ReferenceChanged`, outcome `ERROR`). Never edit `legacy/` to make a test pass.
2. **Generation and validation are independent.** `AdversarialTesting` receives the legacy `Program` and an implementation *path*. Test cases come only from record layouts and literals in the COBOL source (`verification/cases.py`). The engine executes the module in the sandbox and hashes its bytes; it never parses or reads modern source to design tests.
3. **Executable evidence is the only authority.** A repair is accepted only if the next test iteration shows it. LLM text (root cause, claims) is never evidence.
4. **Exact comparison.** A case passes only if the modern output encodes to the byte-identical fixed-width `OUT-REC` line the COBOL program printed. Crashes, missing fields and unrepresentable values are mismatches (`encode_modern`).
5. **Suite composition.** Per iteration: `boundary`, `sweep`, `relational`, `random` cases plus carried-forward `regression` cases (every earlier counterexample). All Hypothesis generation is seeded; a run is reproducible from `RunConfig`.
6. **A suite passes only if** there are zero mismatches, zero business-invariant violations by the modern module, and zero metamorphic-relation violations (`validate()` -> `passed`). Invariants are also checked against COBOL itself; one violated by COBOL is a bug in the invariant.
7. **Held-out suite.** After the dev suite passes, a fresh seed (`heldout_seed`, default 777001) and an empty regression set run once. Failures are not shown to the Repair agent. Only then is the outcome `VALIDATED`.
8. **Determinism is measured, not assumed.** Modern module runs twice and legacy is re-run uncached on a sample; both flags are recorded in the report.
9. **Counterexamples are minimized** (greedy field-wise shrink, max 60 rounds, only same-signature failures) and clustered by signature so repair sees root causes, not noise.
10. **Honest limits.** Passing finite tests is not a proof. Report `limitations` (`LIMITATIONS` in `reports/builder.py`) must always be included. Z3 symbolic checking and live-LLM runs are not done, and `docker compose` was never run end to end; never imply otherwise.

When correctness and a new feature compete, choose correctness (see `engineering-philosophy.md`).
