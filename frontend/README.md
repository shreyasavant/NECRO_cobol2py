# NECRO frontend

React 18 + TypeScript + Vite + Tailwind 3. Pipeline graph: `@xyflow/react`. Motion: `framer-motion`. Charts and the ghost field are hand-rolled SVG/canvas.

```
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api -> http://127.0.0.1:8000 (SSE included)
npm run build      # tsc + vite build -> frontend/dist (served by the API when present)
npm test           # vitest unit tests
npm run e2e        # Playwright smoke (system Chrome, backend must be running)
```

Start the backend from the repo root: `backend/.venv/bin/uvicorn necro.api.app:app --port 8000`.

## Layout
- `src/api.ts` typed client, `src/types.ts` response types, `src/store.tsx` run/program state and the SSE subscription.
- `src/lib/pipeline.ts` pure event -> pipeline-state reducer (node state comes only from persisted events).
- `src/screens/*` the five screens (hash routes `#/chamber|lab|ghost|repair|report`); `src/components/*` shared pieces.

## Honesty rules
Every number comes from an API response. `null` metrics render as `—`. Seeded runs always carry the backend's disclosure text. Replayed repairs are labelled "recorded response". The status label is `report.status.label` verbatim.
