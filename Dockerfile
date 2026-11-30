FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends gnucobol3 docker.io && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/ backend/
RUN pip install --no-cache-dir -e backend
COPY legacy/ legacy/
COPY modern/ modern/
COPY benchmarks/ benchmarks/
COPY scripts/ scripts/
COPY mcp-server/ mcp-server/
COPY --from=web /web/dist frontend/dist
ENV NECRO_ROOT=/app
EXPOSE 8000
CMD ["uvicorn", "necro.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
