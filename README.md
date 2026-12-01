# NECRO: Verified Software Resurrection

**Bring dead code back to life. Prove it still behaves the same.**

NECRO modernizes legacy COBOL into Python and then checks the result by running both. The original program is compiled with GnuCOBOL and stays untouched; it is the oracle. Every candidate Python implementation runs in a sandbox against thousands of generated inputs, and a case passes only if Python produces the **byte-identical fixed-width record** COBOL printed. Failures are shrunk to minimal counterexamples, handed to a repair agent, and the fix is re-tested, finally against a held-out suite the repair agent never saw.

AI translators produce code that looks right. NECRO treats it as an unverified hypothesis until executable evidence says otherwise.

> Status label on success: **"Behaviorally validated on executed tests"**. This is empirical evidence on a finite test set, not a formal proof.

## What the evaluation shows

All numbers below come from `benchmarks/results/*.json`, regenerated with `make bench`.

**27 defect scenarios** (catalogued, deliberately injected defects across two COBOL programs: rounding, off-by-one, limits, interest, sign, missing validation, overflow/truncation, state transitions). Each configuration is judged on an independent evaluation suite (seed 424242, never seen during testing or repair):

| Configuration | Defects detected | Defective code shipped | Delivered code passes evaluation suite |
|---|---|---|---|
| Direct AI translation, no validation | 0 / 27 | 27 / 27 | 0 / 27 |
| + 15 example-based unit tests per program (expected values from COBOL) | 6 / 27 | 21 / 27 | 6 / 27 |
| NECRO differential testing (detect only) | 27 / 27 | 0 / 27 | blocked, nothing shipped |
| NECRO + bounded repair + held-out gate | 27 / 27 | 0 / 27 | 27 / 27 |

Repairs in this benchmark are **recorded patches** (no API key assumed), so the last row measures that NECRO detects each defect and accepts a correct fix. It does not measure an LLM's debugging skill. See `notes` in `benchmarks/results/evaluation.json`.

**Mutation testing of the suite itself** (catalog defects + automatic AST mutants of the correct modules):

| Program | NECRO suite kills | Example-based tests kill |
|---|---|---|
| banking | 68 / 74 (91.9%) | 25 / 74 |
| inventory | 66 / 68 (97.1%) | 30 / 68 |

Manual review of the 8 survivors (`benchmarks/results/survivor_review.md`): 7 are equivalent mutants and 1 is a real gap (the premium overdraft floor moved by one cent).

**A finding we did not plant.** NECRO's relational tests found a fidelity bug in our *own* hand-written inventory translation. `OUT-TOTAL` is `PIC 9(9)V99` and the COBOL `COMPUTE ... ROUNDED` has no `ON SIZE ERROR`, so totals above 999,999,999.99 silently lose their high-order digit. Python's `Decimal` did not. The modern module now reproduces the legacy behavior and flags it as a likely latent defect, and the naive version is catalogued as defect `I13`.

**Seeded demo run** (`make demo`, Docker sandbox): 58,608 differential comparisons, 7 initial mismatches in 3 clusters, 2 repair iterations, 0 mismatches on 15,776 held-out cases, 12/12 business invariants exercised and held. Wall time 44 s.

## How it differs from AI modernization tools

| | Typical AI translation | NECRO |
|---|---|---|
| Correctness authority | Model output, reviewer intuition | Real COBOL binary, byte-exact comparison |
| Tests derived from | The generated code or hand examples | Only the legacy source: PIC layouts, literals, `ROUNDED` fractions |
| Rounding/overflow | Usually invisible | Re-encoded to COBOL PIC; truncation, scale and tie errors become mismatches |
| Repair | Ask the model again | Minimized counterexamples, regression carry-forward, stagnation guard, held-out gate |
| Reporting | "Looks good" | Machine-readable report computed from artifacts; nulls stay null |

## Quick start

Requirements: macOS or Linux, Python 3.11+, Node 20+, GnuCOBOL 3.x (`brew install gnucobol` / `apt install gnucobol3`), [uv](https://docs.astral.sh/uv/). Docker is optional but recommended.

```bash
make setup            # Python venv + frontend deps
make sandbox-image    # optional: build the hardened execution image (needs Docker)
make demo             # seeded scenario end to end in the terminal (no API key)
make up               # build UI and serve everything on http://127.0.0.1:8000
```

Public demo container: `docker compose up --build` runs the exact production image (read-only filesystem, no capabilities, 512 MB). Deployment to Render: [`docs/deployment.md`](docs/deployment.md).

Other targets: `make test` (backend pytest + frontend vitest), `make bench` (mutation + 4-configuration evaluation, about 45 min), `make diff-test`, `make verify-reference`, `make check-specs`.

**Live AI is Kiro CLI only** (no OpenAI/Anthropic dependency). With a `kiro-cli login`, `LIVE_KIRO_ENABLED=true scripts/kiro_live_run.py banking 3 kiro` has Kiro translate the COBOL from source, and `... kiro-repair` has Kiro repair the seeded defective candidate. Kiro runs headless (`--v3 --no-interactive --output-format stream-json`) with **zero tools trusted** in an empty temporary directory, so it only sees the evidence NECRO sends; its code is screened and then executed only in the sandbox. Three recorded live runs are in `benchmarks/results/kiro_live_runs.json`: Kiro translated banking and inventory with 0 mismatches on the first attempt, and repaired both injected banking defects in one call (7 mismatches → 0, held-out 0, 0.25 credits).

## The interface

- **Resurrection Chamber:** pipeline graph driven by persisted SSE events (Legacy → Archaeology → Specification → Resurrection → Testing ⇄ Repair → Validation → Audit), COBOL source with rule-to-line links, the extracted spec and typed REST contract, COBOL upload.
- **Dual Execution Lab:** the same input through the COBOL binary and the modern module, with raw records colored by field boundary and differing fields highlighted.
- **Ghost Detector:** every generated case on a canvas, colored by outcome and grouped by origin (boundary, sweep, relational, random, regression); invariants, metamorphic relations, minimized counterexamples.
- **Repair Console:** failing input, expected vs actual, root cause, unified diff, clusters before and after, regression results, and recorded vs live labeling.
- **Report:** status label, evidence metrics, held-out result, limitations, benchmark charts, and JSON/Markdown downloads.

## Architecture

```
legacy/*.cbl ──cobc──▶ COBOL binary ─┐            (immutable oracle, SHA-256 checked every stage)
                                      ├─▶ verification engine ─▶ report (necro.report/1)
modern/*.py ──sandbox──▶ outputs ─────┘   differential · invariants · metamorphic · shrink · cluster
     ▲                                        │
     └── Repair agent ◀── minimized counterexamples      Orchestrator: bounded state machine
Archaeologist (static COBOL analysis) ─▶ spec ─▶ Resurrection agent    SQLite events ─▶ SSE ─▶ React / MCP
```

Details: [`docs/architecture.md`](docs/architecture.md) · I/O contract for uploads: [`docs/io-contract.md`](docs/io-contract.md) · threat model: [`docs/threat-model.md`](docs/threat-model.md) · limitations: [`docs/limitations.md`](docs/limitations.md) · API: http://127.0.0.1:8000/docs (OpenAPI).

## Kiro

Kiro artifacts are versioned under `.kiro/` so the workflow can be inspected:

- `specs/`: nine features, each with `requirements.md` (EARS), `design.md` (numbered correctness properties naming the pytest that checks each one) and `tasks.md`. `make check-specs` fails if a design names a missing test module.
- `steering/`: product, tech, structure, verification principles, security, design system, agent contracts.
- `hooks/`: run differential regression when `modern/**` changes, block writes to `legacy/**` and re-check its hash, spec consistency, API contract, frontend/backend checks, report refresh.
- `settings/mcp.json` + `mcp-server/server.py`: tools `compile_cobol`, `execute_legacy`, `execute_modern`, `run_differential_tests`, `get_counterexamples`, `inspect_specification`, `get_execution_trace`, `generate_report`. Verified from Kiro CLI: `kiro-cli chat --no-interactive --trust-tools='@necro/execute_legacy' "..."` returned the real COBOL output.
- `agents/necro.json`: custom agent (validated with `kiro-cli agent validate`; see `docs/kiro-capabilities.md` for what was and was not verified).

## Security

Generated and uploaded code is untrusted. Docker sandbox: `--network none`, read-only rootfs, all capabilities dropped, `no-new-privileges`, uid 10001, 256 MB, 1 CPU, 64 pids, timeouts, 8 MiB output cap. Tests verify network and write blocking. Without Docker a weaker local fallback (rlimits plus macOS seatbelt) runs, and every report states which backend ran.

## Repository

```
legacy/      COBOL oracles (banking, inventory) + invariants, examples; PROTECTED.sha256
modern/      correct modules, defect catalogs, seeded scenarios
backend/     necro package: analysis, sandbox, verification, agents, orchestrator, reports, API
frontend/    React + TypeScript + Vite + Tailwind dashboard
mcp-server/  MCP stdio server
benchmarks/  mutation + evaluation harness and results
tests/       backend tests (executable spec properties)
docs/        architecture, contracts, threat model, demo script, submission drafts
```

## Limitations

Finite tests are not proof. The supported COBOL subset has a single-record stdin/stdout contract, no tables or REDEFINES, and no cross-record state. The generators share blind spots with the evaluation suite. Z3 symbolic checking is not implemented. Full list: [`docs/limitations.md`](docs/limitations.md).

MIT licensed.
