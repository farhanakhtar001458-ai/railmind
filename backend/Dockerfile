# syntax=docker/dockerfile:1.7
# =============================================================================
# RailMind Backend — Multi-stage slim production Dockerfile (Python 3.12)
# Build context: ./backend  (e.g., docker build -t railmind-api ./backend)
# =============================================================================

# --- Stage 1: Dependency Builder ---
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

# --- Stage 2: Minimal Non-Root Runtime ---
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    MODEL_DIR="/app/artifacts/models"

# Create dedicated unprivileged user & group (no login shell, fixed UID/GID)
RUN groupadd --gid 10001 --system railmind \
    && useradd --uid 10001 --gid railmind --system --no-create-home --shell /usr/sbin/nologin railmind \
    && mkdir -p /app/artifacts/models \
    && chown -R railmind:railmind /app

WORKDIR /app

# Copy isolated virtualenv from builder stage
COPY --from=builder --chown=railmind:railmind /opt/venv /opt/venv

# Copy explicit runtime paths only (prevents leaking .venv, .env, *.db, or tests)
COPY --chown=railmind:railmind alembic.ini ./
COPY --chown=railmind:railmind alembic ./alembic
COPY --chown=railmind:railmind app ./app

USER railmind

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import sys, urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4); sys.exit(0 if r.status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
