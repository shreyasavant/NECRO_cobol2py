# NECRO public demo image: React build + FastAPI + GnuCOBOL in one web service.
# Single uvicorn process on purpose: demo runs live in memory (bounded TTL store).
# syntax=docker/dockerfile:1

FROM node:22.12.0-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12.8-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    NECRO_ROOT=/app NECRO_DATA_DIR=/tmp/necro NECRO_BUILD_DIR=/opt/necro/build NECRO_SUITE_CACHE=/opt/necro/suites \
    NECRO_SANDBOX=local NECRO_SANDBOX_MEM_MB=384 \
    PUBLIC_DEMO=true LIVE_KIRO_ENABLED=false MAX_CONCURRENT_JOBS=2 MAX_TEST_CASES=4000 JOB_TIMEOUT_S=60 RUN_TTL_S=3600
RUN apt-get update \
 && apt-get install -y --no-install-recommends gnucobol3 \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.lock backend/requirements.lock
RUN pip install --require-hashes -r backend/requirements.lock
COPY backend/ backend/
RUN pip install --no-deps -e backend
COPY legacy/ legacy/
COPY modern/ modern/
COPY benchmarks/results/ benchmarks/results/
COPY --from=web /web/dist frontend/dist
# Precompile the bundled COBOL references and pre-generate the guided-demo test suites (deterministic per seed, keyed by
# COBOL hash + parameters + Hypothesis version) at build time. Everything under /app and /opt/necro is read-only at runtime.
RUN python -c "from necro.programs import list_programs; from necro.sandbox.runner import LocalSandbox; \
[print(p.id, LocalSandbox().compile_cobol(p.cobol_path).binary) for p in list_programs()]" \
 && python -c "from necro.public import prepare_suites; print('precomputed suites:', prepare_suites())" \
 && chmod -R a-w,a+rX /app /opt/necro
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin necro
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/healthz',timeout=4)"
CMD ["sh", "-c", "exec uvicorn necro.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*' --no-server-header"]
