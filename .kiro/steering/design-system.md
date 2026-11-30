---
inclusion: fileMatch
fileMatchPattern: "frontend/**"
---
# Frontend design system

Stack: React 18 + TypeScript + Tailwind 3 (`frontend/tailwind.config.js`), `@xyflow/react` for the pipeline graph, `framer-motion` for animation.

## Tokens (use these Tailwind names; do not add ad-hoc hex values)
`bg #0d0f0e`, `panel #131715`, `panel2 #1a1f1c`, `line #2a322d`, `amber` (#ffb000, dim #d9a033) for warnings/emphasis, `phos` (#33ff66, dim #5fd583) for passing/OK, `ghost #ff5a3c` for mismatches, `violet-ghost #b48cff`, `ink` (#d6ddd8, dim #9aa69f) for text. Font: `font-mono` (JetBrains Mono / IBM Plex Mono). Glows: `shadow-amber`, `shadow-phos`.

## Rules
- **Evidence only.** Every number, stage state and diff shown must come from an API response or a persisted SSE event (`/api/runs/{id}/events|stream|artifacts|report`). No mock data, no hard-coded demo results. Unknown values render as a placeholder such as "n/a", never 0.
- Pipeline state is derived by the pure reducer in `src/lib/pipeline.ts`; it must stay idempotent for replayed `seq` values.
- Seeded runs must show the seeded-scenario disclosure from the API wherever results appear.
- Status text uses report labels verbatim (`status.label`). Never show "proven" or "verified" without "on executed tests".
- Show which sandbox ran (`/api/health`, report `run.sandbox`) and flag the local fallback as weaker.
- Failure states are first-class: API errors surface `ApiError.message`; no silent retries.
- Monospace for records, hashes and diffs; keep fixed-width records unwrapped so columns align.
- Colors never carry meaning alone: pair `phos`/`ghost` with text or icon.
