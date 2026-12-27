# --- web UI build ---
# No --platform/$BUILDPLATFORM: Synology Container Manager's classic builder
# doesn't know them. The output is plain JS and CSS either way.
FROM node:26-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- server ---
FROM python:3.15-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY backend/pyproject.toml ./
COPY backend/thevault ./thevault
COPY --from=frontend /app/backend/thevault/static ./thevault/static
RUN pip install .

ENV THEVAULT_DATA_DIR=/data
# The container starts as root only to give /data to PUID:PGID, then runs as
# them (thevault/privileges.py). Change both in your compose file.
ENV PUID=1000 PGID=1000
VOLUME ["/data"]
EXPOSE 6809

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:6809/api/system/health', timeout=4).status == 200 else 1)"

CMD ["thevault"]
