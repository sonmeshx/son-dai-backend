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

# =============================================================================
# Database Setup
# =============================================================================
echo ""
echo "Setting up database schema and test data..."

# Set environment variables for database setup
export MX_POSTGRES_HOST='localhost'
export MX_POSTGRES_PORT='5432'
export MX_POSTGRES_USER='dai_user'
export MX_POSTGRES_PASSWORD='dai_password'
export MX_POSTGRES_DATABASE='dashboards'
export MX_AUTH0_DOMAIN='test.auth0.com'
export MX_AUTH0_CLIENT_ID='test-client-id'
export MX_AUTH0_AUDIENCE='test-audience'
export MX_AUTH0_ISSUER='https://test.auth0.com/'
export MX_ENV='test'
export MX_RELEASE_TAG='test'

cd "$PROJECT_ROOT"

# Create database tables
echo "Creating database tables..."
uv run python -c "
from sqlmodel import SQLModel
from src.db.database import engine
from src.models import *
SQLModel.metadata.create_all(engine)
print('✓ Database tables created')
" 2>/dev/null || echo "✗ Failed to create tables (may already exist)"

# Create test user
echo "Creating test user..."
docker exec dai-postgres psql -U dai_user -d dashboards -c "
INSERT INTO \"user\" (id, created_at, updated_at, username, email, name, theme, language, timezone)
VALUES (1, NOW(), NOW(), 'testuser', 'test@example.com', 'Test User', 'light', 'en', 'UTC')
ON CONFLICT (id) DO NOTHING;
" 2>/dev/null && echo "✓ Test user created" || echo "✗ Failed to create test user"

echo ""
echo "=== Infrastructure Ready ==="
echo ""
echo "Next steps:"
echo ""
echo "1. Start Mock Foundation (in a separate terminal):"
echo "   cd $PROJECT_ROOT"
echo "   uv run python -m evals.mock_foundation"
echo ""
echo "2. Run execution validation tests:"
echo "   export DATABASE_URL='postgresql://dai_user:dai_password@localhost:5432/dashboards'"
echo "   export ASYNC_DATABASE_URL='postgresql+asyncpg://dai_user:dai_password@localhost:5432/dashboards'"
echo "   export NATS_URL='nats://localhost:4222'"
echo "   export MX_OPENAI_API_KEY='sk-test'"
echo "   uv run pytest evals/test_sql_validation_live.py::TestExecutionValidation -v"
echo ""
echo "3. Run all evals (requires real OpenAI key):"
echo "   export MX_OPENAI_API_KEY='your-real-key'"
echo "   uv run pytest evals/ -v"
echo ""
echo "To stop infrastructure:"
echo "   $SCRIPT_DIR/stop_eval_infra.sh"
