# DAI Backend - Development Setup

This directory contains everything needed to set up a local development environment for DAI Backend.

## Prerequisites

- Docker and Docker Compose
- Python 3.13+
- [uv](https://docs.astral.sh/uv/) package manager

## Quick Start

### 1. Start Infrastructure Services

```bash
cd development
docker-compose up -d
```

This starts:
- **PostgreSQL** (port 5432) - Main application database
- **NATS** (port 4222, 8222) - Message queue with JetStream
- **Qdrant** (port 6333, 6334) - Vector database for TTYD
- **Trino** (port 8080) - SQL query engine

### 2. Configure Environment

```bash
# From project root
cp development/.env.example .env
```

Edit `.env` and fill in the required values:
- `AUTH0_CLIENT_ID` and `AUTH0_CLIENT_SECRET` - Get from team lead
- `MX_OPENAI_API_KEY` or `MX_ANTHROPIC_API_KEY` - For LLM features

### 3. Install Dependencies

```bash
# From project root
uv sync
```

### 4. Run Database Migrations

```bash
uv run alembic upgrade head
```

### 5. Start the Application

```bash
# From project root
make dev

# Or directly:
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

## Service URLs

| Service    | URL                          | Description                |
|------------|------------------------------|----------------------------|
| API        | http://localhost:8000        | FastAPI application        |
| API Docs   | http://localhost:8000/docs   | Swagger UI                 |
| PostgreSQL | localhost:5432               | Database                   |
| NATS       | localhost:4222               | Message queue              |
| NATS Mon   | http://localhost:8222        | NATS monitoring            |
| Qdrant     | http://localhost:6333        | Vector DB HTTP API         |
| Trino      | http://localhost:8080        | Trino UI                   |

## Common Commands

```bash
# Start all services
docker-compose up -d

# Stop all services
docker-compose down

# View logs
docker-compose logs -f

# View specific service logs
docker-compose logs -f postgres

# Reset database (WARNING: deletes all data)
docker-compose down -v
docker-compose up -d

# Check service health
docker-compose ps
```

## Troubleshooting

### Port Conflicts

If you see port binding errors, check what's using the ports:
```bash
lsof -i :5432  # PostgreSQL
lsof -i :4222  # NATS
lsof -i :6333  # Qdrant
lsof -i :8080  # Trino
```

### Database Connection Issues

1. Ensure PostgreSQL is running: `docker-compose ps`
2. Check logs: `docker-compose logs postgres`
3. Verify connection:
   ```bash
   psql -h localhost -U dai_user -d dashboards
   # Password: dai_password
   ```

### NATS Connection Issues

Check NATS health at http://localhost:8222/healthz

### Connecting to Remote NATS (Kubernetes)

To connect your local backend to a remote NATS server running in Kubernetes:

```bash
# Port-forward NATS from Kubernetes cluster
kubectl port-forward svc/nats 4222:4222 -n <namespace>
```

Then update your `.env` to use the forwarded port:
```
MX_NATS_URL=nats://localhost:4222
```

### Qdrant Issues

Check Qdrant dashboard at http://localhost:6333/dashboard

## Architecture

```
                    +------------------+
                    |   DAI Backend    |
                    |  (localhost:8000)|
                    +--------+---------+
                             |
         +-------------------+-------------------+
         |                   |                   |
+--------v--------+ +--------v--------+ +--------v--------+
|   PostgreSQL    | |      NATS       | |     Qdrant      |
|   (port 5432)   | |   (port 4222)   | |   (port 6333)   |
+-----------------+ +-----------------+ +-----------------+
                             |
                    +--------v--------+
                    |     Trino       |
                    |   (port 8080)   |
                    +-----------------+
```
