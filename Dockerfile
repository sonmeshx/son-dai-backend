# syntax=docker/dockerfile:1.7
FROM python:3.13-alpine3.20 AS builder

# Install build dependencies
RUN apk add --no-cache \
    gcc \
    musl-dev \
    postgresql-dev \
    lz4-dev \
    git

# Set up work directory
WORKDIR /app

# Copy dependency files first (better layer caching)
COPY pyproject.toml README.md uv.lock ./

# Install Python build tools
RUN pip install --no-cache-dir uv

# Create virtual environment and install dependencies with uv
RUN --mount=type=secret,id=netrc,dst=/root/.netrc \
    uv sync --frozen --no-dev

# Final stage - minimal runtime image
FROM python:3.13-alpine3.20

# Create non-root user
RUN addgroup -g 2000 app && \
    adduser -u 1000 -G app -D -s /bin/nologin app

# Create and set ownership of temp directories for app user
RUN mkdir -p /tmp /var/tmp /usr/tmp && \
    chown -R app:app /tmp /var/tmp /usr/tmp && \
    chmod 1777 /tmp /var/tmp /usr/tmp

# Install only runtime dependencies
RUN apk add --no-cache \
    postgresql-libs \
    lz4-libs && \
    rm -rf /var/cache/apk/*

RUN apk add --no-cache curl sudo

RUN curl -fsSL https://go.speakeasy.com/cli-install.sh | sh

RUN apk del sudo 

# Set environment
ENV PROJECT_LOCATION="/app" \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TMPDIR=/app/tmp

WORKDIR $PROJECT_LOCATION

# Create app temp directory for app user
RUN mkdir -p /app/tmp && chown app:app /app/tmp && chmod 755 /app/tmp

# Copy virtual environment from builder
COPY --from=builder --chown=app:app /app/.venv /app/.venv

# Copy application code
COPY --chown=app:app src/ /app/src/
COPY --chown=app:app alembic/ /app/alembic/
COPY --chown=app:app alembic.ini /app/alembic.ini
COPY --chown=app:app nats_models.py /app/nats_models.py
COPY --chown=app:app entrypoint.sh /app/entrypoint.sh

# Install only runtime tools
# (no additional runtime tools required; uvicorn is installed via project dependencies)

# Switch to non-root user
USER app

# Use entrypoint script to run migrations before starting the app
ENTRYPOINT ["/app/entrypoint.sh"]