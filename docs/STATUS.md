# Project status

## Public deployment slice (current work)
| Item | State | Evidence |
|---|---|---|
| Public demo mode (`PUBLIC_DEMO=true`) | done | `backend/necro/public.py`; `tests/test_public.py` (11 tests) |
| Kiro CLI as the only live AI provider | done | `backend/necro/agents/llm.py`; `tests/test_kiro_provider.py` (5 tests) |
| Live Kiro runs | 3 recorded, all VALIDATED | `benchmarks/results/kiro_live_runs.json` |
| Production Dockerfile, compose, render.yaml, CI | written | `Dockerfile`, `docker-compose.yml`, `render.yaml`, `.github/workflows/ci.yml` |
| Production container built and smoke-tested | done in CI (GitHub, Linux) | run 46578734559: read-only, no caps, 512 MB; API smoke PASS (19,980 cases, 31.7 s); Playwright public spec 1 passed (33.3 s) |
| Production container on the dev Mac, Render-free limits (0.1 CPU, 512 MB) | done | guided flow at 4,000 cases: first run 36 s, each reviewed repair ~86 s, total 208 s; Playwright public spec 1 passed (3.6 min); peak memory 74 MB; read-only filesystem, uid 10001; restart drops runs (404) |
| CI on GitHub | green | backend 106 passed, 2 skipped (Docker-only tests); frontend tsc + 25 vitest + build |
| Render deployment, public URL | **not deployed** | needs the Render service created by the owner |
| Browser E2E of public flow | passes against local public server | `frontend/e2e/public.spec.ts` (17.9 s) |
| API smoke test | passes against local public server | `scripts/smoke_public.py` (20.7 s, 19,980 executed cases) |

### Public mode design
- Visitors pick an allow-listed bundled program; only repository files execute (`versions()`): the seeded candidate, reviewed intermediate states, and the reference. No uploads, prompts, paths or generated code.
- Flow: example tests + seeded differential suite → minimized counterexamples → **pre-reviewed fix selected by executing every available fix on the counterexamples** → regression + development + held-out suites → JSON evidence report.
- Runs: in-memory, 192-bit random ids (capabilities), no listing, TTL `RUN_TTL_S`, lost on restart (404 says so).
- Limits: `MAX_CONCURRENT_JOBS` global, one active run per visitor, separate per-minute rate limits for runs, repairs and executions, `JOB_TIMEOUT_S` wall-clock deadline enforced in every sandbox call and in shrinking, 16 KiB body cap, strict request schemas, security headers.
- Measured budget: banking needs about 2,500+ generated cases to find a seeded defect on every seed tried (100 cases found nothing on 3/3 seeds). At 0.1 CPU, Hypothesis generation dominated (4,000 cases timed out at 120 s), so the guided-demo suites are pre-generated at image build time and cached by content key (COBOL hash, parameters, Hypothesis version); `tests/test_properties.py::test_suite_cache_is_exact` checks cached = fresh. Default `MAX_TEST_CASES=4000`, `JOB_TIMEOUT_S=180` on Render. Seeds other than the default are generated on demand (slower).

### Live Kiro results (developer login, Kiro CLI 3.7.1)
| Run | What Kiro did | Result | Kiro time / credits |
|---|---|---|---|
| banking, mode `kiro` | translated COBOL from source | 0 mismatches dev (14,273 cases) and held-out | 22.7 s / 0.27 |
| inventory, mode `kiro` | translated COBOL from source | 0 mismatches dev (8,295 cases) and held-out | 21.1 s / 0.24 |
| banking, mode `kiro-repair` | repaired seeded candidate (D01+D05) in one call | 7 mismatches/3 clusters → 0; held-out 0 | 16.6 s / 0.25 |

## Test results (latest)
- Backend: 113 passed incl. Docker isolation test (Docker fixed).
- Frontend: tsc clean; vitest 25/25; production build OK; Playwright public spec passes.

## Blockers
1. **Render service** must be created by the owner (`docs/deployment.md`). Free plan only, per owner.

## Earlier milestones (unchanged)
Verification engine, orchestrator, two COBOL programs, mutation testing (banking 68/74, inventory 66/68), 4-configuration evaluation (27 defects: unit tests 6, NECRO 27), MCP server verified from Kiro CLI, Kiro specs/steering/hooks. See README.

## Known gaps
- Hosted public mode uses process limits, not Docker or network isolation; acceptable only because nothing but reviewed repository code runs there.
- `kiro-cli chat --no-interactive --agent necro` fails ("Mode 'necro' not found"); the Kiro provider does not use a custom agent.
- Legacy write guard now checks target paths only (`scripts/guard_legacy_write.py`, `tests/test_hooks.py`); verified live: a doc mentioning the directory was written, a `str_replace` on the COBOL source was blocked.
