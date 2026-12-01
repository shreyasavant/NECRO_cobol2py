---
inclusion: always
---
# Technology

## Backend (`backend/`, package `necro`, Python >= 3.11)
FastAPI + uvicorn + pydantic (REST and SSE), SQLite via stdlib `sqlite3` (`data/necro.sqlite`), Hypothesis (seeded test generation), httpx (LLM calls), `mcp` (MCP server in `mcp-server/server.py`). Dev: pytest, pytest-timeout (300 s). Virtualenv at `backend/.venv`; pytest `testpaths = ["../tests"]`.

## Legacy side
GnuCOBOL `cobc -x -std=default`. Programs must read one fixed-width record per stdin line (`SELECT ... ASSIGN TO KEYBOARD`, LINE SEQUENTIAL), define `IN-REC` and `OUT-REC`, and `DISPLAY OUT-REC` once per record. Supported subset is enforced by `backend/necro/analysis/cobol.py` (`CobolContractError` otherwise).

## Modern side
One self-contained Python module per program exposing `process(req: dict) -> dict` for one record. Money is `decimal.Decimal`, never `float`. COBOL `ROUNDED` is `ROUND_HALF_UP`. Allowed imports are listed in `ALLOWED_IMPORTS` in `backend/necro/agents/roles.py`.

## Frontend (`frontend/`)
React 18, TypeScript, Vite, Tailwind 3, `@xyflow/react`, `framer-motion`; tests with vitest and Playwright (`frontend/e2e`). Production build is served by the API from `frontend/dist`.

## Sandbox
`sandbox/Dockerfile` (debian bookworm-slim, `gnucobol3`, `python3`, uid 10001). `NECRO_SANDBOX=docker|local|auto`. The Docker path is exercised: `tests/test_sandbox.py::test_docker_isolation_enforced` (uid 10001, network and writes blocked; skipped when the image is absent), the full test suite and `make demo` ran with `sandbox: docker`. `docker compose up` itself has not been run.

## Make targets (authored in `Makefile`, outside `.kiro/`)
`verify-reference`, `diff-test`, `check-specs`, `check-contract`, `report`, `check-frontend`, `check-backend`, `test`, `bench`, `demo`, `up`. Hooks and the `necro` agent call these; do not duplicate their logic in hooks.

## Environment variables
`NECRO_SANDBOX`, `NECRO_DATA_DIR`, `NECRO_ROOT`, `NECRO_SANDBOX_IMAGE`, `LIVE_KIRO_ENABLED`, `KIRO_API_KEY`, `NECRO_KIRO_MODEL`, `NECRO_KIRO_TIMEOUT_S`, `NECRO_KIRO_BIN`, `PUBLIC_DEMO`, `MAX_CONCURRENT_JOBS`, `MAX_TEST_CASES`, `JOB_TIMEOUT_S`, `RUN_TTL_S`, `NECRO_BUILD_DIR`, `NECRO_SANDBOX_MEM_MB`.
