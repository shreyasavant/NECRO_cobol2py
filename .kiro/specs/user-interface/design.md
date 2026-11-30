# Design: user-interface

## Architecture
`src/api.ts` (typed fetch wrapper, `ApiError`), `src/store.tsx` (state), `src/lib/pipeline.ts` (pure `reducePipeline`), screens `Chamber`, `Ghost`, `Lab`, `RepairConsole`, components `PipelineGraph` (`@xyflow/react`), `DiffView`, `EventLog`, `GhostCanvas`, `Archaeology`, `LoopIndicator`. Endpoints used: `/api/health`, `/api/programs[/id][/contract]`, `/api/execute`, `/api/runs[/id][/events|/stream|/artifacts/{name}|/report|/report.md]`, `/api/benchmarks`.

## Failure modes
Backend down -> `ApiError(0, ...)`. SSE reconnect -> replayed events deduplicated by `seq`. Missing report (run active/failed) -> 404 text shown.

## Correctness Properties (planned tests)
- **P1** `reducePipeline` is idempotent for duplicate `seq`. Test: `frontend/tests/pipeline.test.ts` (planned)
- **P2** Folding the events of a recorded run yields node statuses equal to the persisted stage events. Test: `frontend/tests/pipeline.test.ts` (planned)
- **P3** Null metrics render "n/a". Test: `frontend/tests/format.test.ts` (planned)
- **P4** A seeded run view contains the disclosure text. Test: `frontend/e2e` (planned)
- **P5** Every `/api/*` path used by `src/api.ts` exists in the OpenAPI schema. Test: `tests/test_api.py::test_ui_endpoints_exist`
- **P6** `GET /api/runs/{id}/stream` yields SSE frames with monotonically increasing `id`. Test: `tests/test_api.py::test_stream_frames_ordered`
- **P7** No source string in `frontend/src` contains "proven" or "formally verified". Test: `frontend/tests/claims.test.ts` (planned)
