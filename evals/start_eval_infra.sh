#!/bin/bash
# Start infrastructure for running evals with full SQL validation
#
# This starts:
# - PostgreSQL (task registry)
# - NATS (message broker) 
# - Trino (query engine)
# - Qdrant (vector search)
# - Mock Foundation (query executor)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "=== Starting Eval Infrastructure ==="

# Start Docker services
echo "Starting Docker services..."
cd "$PROJECT_ROOT/development"
docker-compose up -d postgres nats trino qdrant

# Wait for services to be ready
echo "Waiting for services..."
sleep 5

# Check if services are healthy
echo "Checking service health..."

# PostgreSQL
if docker-compose exec -T postgres pg_isready -U dai_user -d dashboards > /dev/null 2>&1; then
    echo "✓ PostgreSQL is ready"
else
    echo "✗ PostgreSQL not ready"
    exit 1
fi

# NATS
if curl -s http://localhost:8222/healthz > /dev/null 2>&1; then
    echo "✓ NATS is ready"
else
    echo "✗ NATS not ready"
    exit 1
fi

# Trino
if curl -s http://localhost:8080/v1/info > /dev/null 2>&1; then
    echo "✓ Trino is ready"
else
    echo "✗ Trino not ready (may need more time)"
fi

# Qdrant
if curl -s http://localhost:6333/collections > /dev/null 2>&1; then
    echo "✓ Qdrant is ready"
else
    echo "✗ Qdrant not ready"
fi

echo ""
echo "=== Infrastructure Ready ==="
echo ""
echo "To start Mock Foundation (in a separate terminal):"
echo "  cd $PROJECT_ROOT"
echo "  uv run python -m evals.mock_foundation"
echo ""
echo "To run evals:"
echo "  export DATABASE_URL='postgresql+asyncpg://dai_user:dai_password@localhost:5432/dashboards'"
echo "  export MX_LOCAL_TRINO_ENABLED=true"
echo "  export MX_LOCAL_TRINO_HOST=localhost"
echo "  export MX_LOCAL_TRINO_PORT=8080"
echo "  export MX_OPENAI_API_KEY='your-key'"
echo "  uv run pytest evals/ -v"
echo ""
echo "To stop infrastructure:"
echo "  cd $PROJECT_ROOT/development && docker-compose down"
