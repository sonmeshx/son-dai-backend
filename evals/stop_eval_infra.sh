#!/bin/bash
# Stop infrastructure for evals
#
# This stops:
# - PostgreSQL
# - NATS
# - Trino
# - Qdrant

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "=== Stopping Eval Infrastructure ==="

# Stop Docker services
echo "Stopping Docker services..."
cd "$PROJECT_ROOT/development"
docker-compose down

echo ""
echo "✓ Eval infrastructure stopped"
