# syntax=docker/dockerfile:1.7

# ------------------------------------------------------------------------------
# Stage 1: Dependency Wheel Builder
# ------------------------------------------------------------------------------
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

COPY requirements.txt .
RUN pip wheel --wheel-dir /wheels -r requirements.txt

# ------------------------------------------------------------------------------
# Stage 2: Hardened Non-Root Runtime Image
# ------------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

ARG APP_VERSION=1.0.0
ARG GIT_SHA=dev
ARG BUILD_DATE=unknown

LABEL org.opencontainers.image.title="devops-app" \
      org.opencontainers.image.description="Flask application with Prometheus observability for End-to-End DevOps & GitOps" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.source="https://github.com/mizibizz78-alt/devops-app"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    APP_VERSION="${APP_VERSION}" \
    GIT_SHA="${GIT_SHA}"

WORKDIR /app

# Apply Debian security patches to eliminate base-image OS CVEs, then install pre-built wheels
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels /wheels/* \
    && rm -rf /wheels

# Create dedicated non-root user (UID/GID 10001)
RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /usr/sbin/nologin --create-home appuser

COPY --chown=appuser:appgroup app.py ./

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

# Single Gunicorn worker with threads preserves in-memory Prometheus metrics & background traffic thread
CMD ["gunicorn", "--workers", "1", "--threads", "4", "--bind", "0.0.0.0:8000", "--access-logfile", "-", "--error-logfile", "-", "app:app"]
