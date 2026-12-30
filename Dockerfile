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
# pip is only needed to install The Vault. It carries an old copy of part of
# setuptools (70.3.0, CVE-2025-47273), so it leaves the image afterwards, with
# the copy of pip Python keeps for ensurepip; nothing at run time uses either.
RUN pip install . \
 && python -m pip uninstall --yes pip \
 && rm -rf /usr/local/lib/python3*/ensurepip/_bundled \
 && ! python -c "import pip" 2>/dev/null

ENV THEVAULT_DATA_DIR=/data
# The container starts as root only to give /data to PUID:PGID, then runs as
# them (thevault/privileges.py). Change both in your compose file.
ENV PUID=1000 PGID=1000
VOLUME ["/data"]
# Reviewed (Semgrep dockerfile missing-user): there is no USER line on purpose.
# The start gives /data to PUID:PGID and drops to them before the server or any
# command runs (thevault/privileges.py), the way the *arr images do. It stays
# root only if someone sets PUID=0 themselves.
EXPOSE 6809

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:6809/api/system/health', timeout=4).status == 200 else 1)"

# nosemgrep: dockerfile.security.missing-user.missing-user
CMD ["thevault"]
