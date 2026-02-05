#!/bin/bash
# =============================================================================
# Start infrastructure for running evals
# =============================================================================
#
# This starts:
# - PostgreSQL (task registry)
# - NATS (message broker) 
# - Trino (query engine)
# - Qdrant (vector search)
# - Mock Foundation (query executor)
#
# Usage:
#   ./evals/start_eval_infra.sh                    # Basic test schema
#   ./evals/start_eval_infra.sh --foundation-data  # Full Foundation demo data (55+ tables)
#
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PID_FILE="$SCRIPT_DIR/.mock_foundation.pid"

# Parse arguments
USE_FOUNDATION_DATA=false
for arg in "$@"; do
    case $arg in
        --foundation-data)
            USE_FOUNDATION_DATA=true
            shift
            ;;
    esac
done

echo "=== Starting Eval Infrastructure ==="
if [ "$USE_FOUNDATION_DATA" = true ]; then
    echo "    Mode: Foundation Demo Data (55+ tables)"
else
    echo "    Mode: Basic Test Schema"
fi
echo ""

# =============================================================================
# Start Docker Services
# =============================================================================
echo "[1/6] Starting Docker services..."
cd "$PROJECT_ROOT/development"
docker-compose up -d postgres nats trino qdrant

# =============================================================================
# Wait for Services
# =============================================================================
echo ""
echo "[2/6] Waiting for services to be ready..."

# Wait with timeout
wait_for_service() {
    local name=$1
    local check_cmd=$2
    local timeout=$3
    
    for i in $(seq 1 $timeout); do
        if eval "$check_cmd" > /dev/null 2>&1; then
            echo "✓ $name is ready"
            return 0
        fi
        sleep 1
    done
    echo "✗ $name not ready (timeout after ${timeout}s)"
    return 1
}

# PostgreSQL
wait_for_service "PostgreSQL" "docker-compose exec -T postgres pg_isready -U dai_user -d dashboards" 30

# NATS
wait_for_service "NATS" "curl -s http://localhost:8222/healthz" 30

# Trino (needs more time)
wait_for_service "Trino" "curl -s http://localhost:8080/v1/info" 60

# Qdrant
wait_for_service "Qdrant" "curl -s http://localhost:6333/collections" 30

# =============================================================================
# Database Setup
# =============================================================================
echo ""
echo "[3/6] Setting up database schema and test data..."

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
uv run python -c "
from sqlmodel import SQLModel
from src.db.database import engine
from src.models import *
SQLModel.metadata.create_all(engine)
print('✓ Database tables created')
" 2>/dev/null || echo "✓ Database tables exist"

# Create test user
docker exec dai-postgres psql -U dai_user -d dashboards -c "
INSERT INTO \"user\" (id, created_at, updated_at, username, email, name, theme, language, timezone)
VALUES (1, NOW(), NOW(), 'testuser', 'test@example.com', 'Test User', 'light', 'en', 'UTC')
ON CONFLICT (id) DO NOTHING;
" 2>/dev/null && echo "✓ Test user ready" || echo "✓ Test user exists"

# =============================================================================
# Start Mock Foundation
# =============================================================================
echo ""
echo "[4/6] Starting Mock Foundation..."

cd "$PROJECT_ROOT"

# Kill any existing mock foundation
if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE")
    if kill -0 "$OLD_PID" 2>/dev/null; then
        echo "  Stopping existing mock foundation (PID: $OLD_PID)..."
        kill "$OLD_PID" 2>/dev/null || true
        sleep 2
    fi
    rm -f "$PID_FILE"
fi

# Start mock foundation
if [ "$USE_FOUNDATION_DATA" = true ]; then
    echo "  Loading Foundation demo data into Trino (55+ tables)..."
    nohup uv run python -m evals.mock_foundation --foundation-data > /tmp/mock_foundation.log 2>&1 &
else
    echo "  Loading basic test schema into Trino..."
    nohup uv run python -m evals.mock_foundation > /tmp/mock_foundation.log 2>&1 &
fi
MOCK_PID=$!
echo $MOCK_PID > "$PID_FILE"
echo "✓ Mock Foundation started (PID: $MOCK_PID)"

# Wait for data to load
echo "  Waiting for data to load..."
sleep 8

# =============================================================================
# Populate Qdrant (Foundation Data Only)
# =============================================================================
echo ""
echo "[5/6] Populating Qdrant with schema embeddings..."

if [ "$USE_FOUNDATION_DATA" = true ]; then
    # Check for OpenAI API key
    if [ -z "$MX_OPENAI_API_KEY" ] && [ -z "$OPENAI_API_KEY" ]; then
        echo "⚠️  Skipping Qdrant population (no OpenAI API key)"
        echo "   Set MX_OPENAI_API_KEY or OPENAI_API_KEY to enable"
    else
        echo "  Indexing Foundation schema into Qdrant..."
        cd "$PROJECT_ROOT"
        uv run python -m evals.answer_quality.populate_qdrant \
            --organization foundation-eval \
            --collection table_schemas \
            2>&1 | tail -5 || echo "⚠️  Qdrant population had issues (check logs)"
    fi
else
    echo "  Skipping (not using Foundation data)"
fi

# =============================================================================
# Summary
# =============================================================================
echo ""
echo "[6/6] Verifying setup..."

# Check mock foundation is still running
if kill -0 "$MOCK_PID" 2>/dev/null; then
    echo "✓ Mock Foundation running"
else
    echo "✗ Mock Foundation stopped unexpectedly"
    echo "  Check logs: cat /tmp/mock_foundation.log"
fi

echo ""
echo "=== Infrastructure Ready ==="
echo ""
echo "Environment variables (add to your shell):"
echo ""
echo "  export DATABASE_URL='postgresql://dai_user:dai_password@localhost:5432/dashboards'"
echo "  export ASYNC_DATABASE_URL='postgresql+asyncpg://dai_user:dai_password@localhost:5432/dashboards'"
echo "  export NATS_URL='nats://localhost:4222'"
echo "  export MX_QDRANT_URL='http://localhost:6333'"
echo "  export MX_OPENAI_API_KEY='your-key'"
echo ""

if [ "$USE_FOUNDATION_DATA" = true ]; then
    echo "Run answer quality tests:"
    echo "  uv run pytest evals/answer_quality/ -v"
    echo ""
fi

echo "Run component evals:"
echo "  uv run pytest evals/component_evals/ -v"
echo ""
echo "Run all evals:"
echo "  uv run pytest evals/ -v"
echo ""
echo "View mock foundation logs:"
echo "  tail -f /tmp/mock_foundation.log"
echo ""
echo "Stop infrastructure:"
echo "  $SCRIPT_DIR/stop_eval_infra.sh"
