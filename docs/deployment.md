# Deploying the NECRO public demo on Render (free plan)

The public demo is one Docker web service: React build + FastAPI + GnuCOBOL. It needs no secrets.

## What runs where
| Piece | Public service (Render) | Developer machine |
|---|---|---|
| Bundled COBOL programs, compiled at image build | yes | yes |
| Allow-listed modern versions (candidate, reviewed fixes, reference) | yes | yes |
| Differential testing, shrinking, regression, held-out suites | yes (bounded) | yes |
| Uploads, orchestrator runs, run history | **no** | yes (`make up`) |
| Live AI (Kiro CLI) | **no** (`LIVE_KIRO_ENABLED=false`) | yes (`scripts/kiro_live_run.py`) |
| Sandbox | process limits (no nested Docker on Render) | Docker when available |

## One-time setup in the Render dashboard
1. **New → Web Service** (not Static Site, Postgres, Key Value or Sandbox Group).
2. **Connect a repository** → GitHub → `shreyasavant/NECRO_cobol2py` → **Connect**.
3. **Name** `necro` · **Region** any · **Branch** `main` · **Root Directory** empty.
4. **Language / Runtime**: `Docker`. Dockerfile path `./Dockerfile`, Docker context `.`.
5. **Instance Type**: `Free` (512 MB RAM, 0.1 CPU, sleeps after 15 min idle, ~1 min cold start).
6. **Environment Variables** (do not set `PORT`; Render injects it):
   | Key | Value |
   |---|---|
   | `PUBLIC_DEMO` | `true` |
   | `LIVE_KIRO_ENABLED` | `false` |
   | `MAX_CONCURRENT_JOBS` | `1` |
   | `MAX_TEST_CASES` | `4000` |
   | `JOB_TIMEOUT_S` | `180` |
   | `NECRO_SANDBOX_MEM_MB` | `256` |
7. **Advanced → Health Check Path**: `/healthz`. **Auto-Deploy**: `No` (deploy commits that passed CI).
8. **Create Web Service**. The first build takes several minutes.

Alternative: **New → Blueprint**, select the repo; Render reads `render.yaml` (same settings).

## After each deploy
```bash
python3 scripts/smoke_public.py https://<your-service>.onrender.com
cd frontend && NECRO_E2E_URL=https://<your-service>.onrender.com npx playwright test e2e/public.spec.ts
```
If a guided run reports `timeout` on the free CPU, lower `MAX_TEST_CASES` (measure first; banking needs about 2,500+ cases to find a seeded defect reliably) or raise `JOB_TIMEOUT_S`. The UI and report always show the budget that ran.

## Judging
The free plan sleeps when idle; open the URL a minute before judging. An always-on paid instance avoids cold starts; it requires the owner's approval and is not configured here.

## Restart behaviour
Runs live in memory for `RUN_TTL_S` (default 3600 s). A restart or redeploy drops them; their URLs then return 404 "unknown or expired run". Nothing else is persisted.
