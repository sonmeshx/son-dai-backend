FROM python:3.13-alpine3.20

# Install dependencies
RUN apk add --no-cache gcc musl-dev postgresql-dev git postgresql-libs && \
    pip install --no-cache-dir uv

WORKDIR /app

# Copy dependency files and install
COPY pyproject.toml ./
RUN --mount=type=secret,id=netrc,dst=/root/.netrc \
    uv pip install --system -r pyproject.toml

# Copy application
COPY src/ src/

# Cleanup build dependencies
RUN apk del gcc musl-dev git

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app/src"

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]