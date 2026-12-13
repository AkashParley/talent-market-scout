FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.14-slim-bookworm
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home scout
COPY backend/*.py ./
COPY --from=web /web/dist /app/public
ENV SCOUT_DIST=/app/public SCOUT_DB=/home/scout/scout.sqlite3 PYTHONDONTWRITEBYTECODE=1
USER scout
CMD ["sh","-c","exec python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --limit-concurrency 48 --no-access-log"]
