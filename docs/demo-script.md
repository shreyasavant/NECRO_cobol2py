# Three-minute demonstration script

Setup (before the demo): start Docker Desktop, then `make setup && make sandbox-image && make up` and open http://127.0.0.1:8000. Check that the header badge reads `sandbox: DOCKER (isolated)`. If it says LOCAL FALLBACK, restart `make up` once Docker is up.

Rehearsed 2026-11-30 in Chrome. The seeded banking run takes about 43 s and the inventory run also ends VALIDATED. Run one seeded banking run before going on stage so the Lab has counterexample presets ready.

| Time | Screen | Action | What the audience sees (all from live execution) |
|---|---|---|---|
| 0:00 | Terminal | `printf 'WDRP+0000000020000000030000000\n' \| data/build/banking-*-local` (or Dual Lab) | A real GnuCOBOL binary printing a fixed-width record: `OK   -0000002987500000007500000000000` |
| 0:15 | Resurrection Chamber | Select *Legacy Banking Mainframe*, mode **seeded**. Read the amber disclosure aloud: two defects were injected on purpose. | Source with clickable rules; extracted spec (76 rules, 12 invariants) |
| 0:30 | Chamber | **Start run** | Pipeline nodes light up from SSE events: Legacy → Archaeology → Specification → Resurrection |
| 0:45 | Dual Execution Lab | Implementation `seeded`; type `DEP` / `S` / 1000.00 / 250.00 / 0 and press Execute both | Ordinary transaction: COBOL and Python agree byte for byte |
| 1:00 | Chamber | Testing node: ~13k cases, a handful of mismatches | "Ordinary tests pass; randomized differential testing doesn't" |
| 1:15 | Ghost Detector, then Lab | Iteration 0 (14,273 cases, 7 mismatches). In the Lab click preset **rounding: bal, fee** with `seeded`, then Execute both | Amber ghosts on the canvas; in the Lab COBOL fee 0.83 vs Python 0.82 (half-up vs half-even on 330.00 x 0.0025 = 0.825), mismatching bytes highlighted. Switch to `reference` to show the fix matches |
| 1:45 | Repair Console | Repair 1 and 2 | Root cause, unified diff (`ROUND_HALF_EVEN` → `ROUND_HALF_UP`; `>` → `>=` at the 10000.00 tier), clusters before→after, regression cases carried forward. Badge: *recorded response* |
| 2:15 | Report | Status **Behaviorally validated on executed tests**; held-out suite (unseen seed) 0 mismatches; mutation detection rate; download JSON | Every metric from artifacts; nulls shown as "—" |
| 2:35 | Report → Benchmarks | 4-configuration bars | Example-based tests catch a minority of defects; NECRO catches all catalogued ones |
| 2:50 | Terminal | `kiro-cli chat --no-interactive --trust-tools='@necro/execute_legacy' "Call the necro MCP tool execute_legacy with program_id banking and record {...}"` (takes ~20 s; do not use `--agent necro`), show `.kiro/specs`, `.kiro/hooks` | Kiro calling the NECRO MCP server against the real COBOL binary |

Talking points
- The COBOL binary is the oracle; its SHA-256 is checked through the run.
- Test generation reads only the COBOL source, never the Python.
- The held-out gate once turned a too-small dev suite into `UNRESOLVED` instead of a false pass.
- NECRO found a real fidelity bug in our own hand-written inventory translation: COBOL silently truncates order totals above 999,999,999.99.

Fallback if anything is slow: `make demo` prints the same run in the terminal.
