#!/bin/bash
# =============================================================================
# Stop infrastructure for evals
# =============================================================================
#
# This stops:
# - Mock Foundation (query executor)
# - PostgreSQL
# - NATS
# - Trino
# - Qdrant
#
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PID_FILE="$SCRIPT_DIR/.mock_foundation.pid"

echo "=== Stopping Eval Infrastructure ==="

# Stop Mock Foundation
echo ""
echo "Stopping Mock Foundation..."
if [ -f "$PID_FILE" ]; then
    MOCK_PID=$(cat "$PID_FILE")
    if kill -0 "$MOCK_PID" 2>/dev/null; then
        kill "$MOCK_PID" 2>/dev/null && echo "✓ Mock Foundation stopped (PID: $MOCK_PID)" || true
    else
        echo "✓ Mock Foundation already stopped"
    fi
    rm -f "$PID_FILE"
else
    # Try to find and kill any mock foundation processes
    pkill -f "python -m evals.mock_foundation" 2>/dev/null && echo "✓ Mock Foundation stopped" || echo "✓ Mock Foundation not running"
fi

# Stop Docker services
echo ""
echo "Stopping Docker services..."
cd "$PROJECT_ROOT/development"
docker-compose down

echo ""
echo "✓ Eval infrastructure stopped"
