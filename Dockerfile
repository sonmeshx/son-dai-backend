FROM python:3.13-alpine3.20 AS builder

# Install build dependencies
RUN apk add --no-cache \
    gcc \
    musl-dev \
    postgresql-dev \
    git \
    librdkafka-dev

# Set up work directory
WORKDIR /app

# Copy dependency files first (better layer caching)
COPY pyproject.toml README.md uv.lock ./

# Install Python build tools
RUN pip install --no-cache-dir uv

# Install dependencies with uv
RUN --mount=type=secret,id=netrc,dst=/root/.netrc \
    uv pip install --system -r pyproject.toml && \
    uv cache clean

# Final stage - minimal runtime image
FROM python:3.13-alpine3.20

# Create non-root user
RUN addgroup -g 2000 app && \
    adduser -u 1000 -G app -D -s /bin/nologin app

# Install only runtime dependencies
RUN apk add --no-cache \
    librdkafka \
    postgresql-libs && \
    rm -rf /var/cache/apk/*

# Set environment
ENV PROJECT_LOCATION="/app" \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR $PROJECT_LOCATION

# Copy virtual environment from builder
COPY --from=builder --chown=app:app /app/.venv /app/.venv

# Copy application code
COPY --chown=app:app migrations/ /app/migrations/
COPY --chown=app:app src/ /app/

# Install only runtime tools
RUN pip install --no-cache-dir uvicorn && \
    rm -rf /root/.cache

# Switch to non-root user
USER app

# Use exec form for better signal handling
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]