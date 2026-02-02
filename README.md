# DAI Backend

Data Analytics Intelligence API backend.

## Quick Start

```bash
docker-compose up -d
uv sync
uv run uvicorn src.main:app --reload
```

## Architecture

### System Overview

```
                                    ┌─────────────────────────────────────────────────────────────┐
                                    │                         CLIENTS                             │
                                    │                   (Web App, Mobile, CLI)                    │
                                    └───────────────────────────┬─────────────────────────────────┘
                                                                │
                                                                ▼
┌───────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                              DAI BACKEND (FastAPI)                                            │
│                                                                                                               │
│  ┌─────────────────────────────────────────────────────────────────────────────────────────────────────────┐  │
│  │                                           ROUTES LAYER                                                  │  │
│  │                                                                                                         │  │
│  │   /dashboards    /tiles    /metrics    /conversations    /data    /products    /me    /organizations   │  │
│  │                                                                                                         │  │
│  │   ┌───────────────────────────────────────────────────────────────────────────────────────────────┐     │  │
│  │   │                              /ttyd  (Talk To Your Data)                                       │     │  │
│  │   │        /answer/stream    /execute    /threads    /index-mdl    /export-mdl                    │     │  │
│  │   └───────────────────────────────────────────────────────────────────────────────────────────────┘     │  │
│  └─────────────────────────────────────────────────────────────────────────────────────────────────────────┘  │
│                                                       │                                                       │
│                                                       ▼                                                       │
│  ┌─────────────────────────────────────────────────────────────────────────────────────────────────────────┐  │
│  │                                          SERVICES LAYER                                                 │  │
│  │                                                                                                         │  │
│  │   Dashboard    Tile     Metric     Conversation    SQL Manager    Product    User    Cache             │  │
│  │   Stream       Stream   Service    Service         Service        Warehouse  Service Service           │  │
│  │                                                                                                         │  │
│  │   ┌───────────────────────────────────────────────────────────────────────────────────────────────┐     │  │
│  │   │                                    TTYD ORCHESTRATOR                                          │     │  │
│  │   │                                                                                               │     │  │
│  │   │   Intent        Schema         SQL            SQL           Answer        Result              │     │  │
│  │   │   Classifier    Retriever      Generator      Validator     Generator     Summarizer          │     │  │
│  │   │                                                                                               │     │  │
│  │   │   ┌─────────────────────────────────────────────────────────────────────────────────────┐     │     │  │
│  │   │   │                              CAPABILITIES                                           │     │     │  │
│  │   │   │     SQL        TileData      DashboardData      RAG         Simple                  │     │     │  │
│  │   │   │     Capability Capability    Capability         Capability  Capability              │     │     │  │
│  │   │   └─────────────────────────────────────────────────────────────────────────────────────┘     │     │  │
│  │   └───────────────────────────────────────────────────────────────────────────────────────────────┘     │  │
│  └─────────────────────────────────────────────────────────────────────────────────────────────────────────┘  │
│                                                       │                                                       │
│                                                       ▼                                                       │
│  ┌─────────────────────────────────────────────────────────────────────────────────────────────────────────┐  │
│  │                                           DATA LAYER                                                    │  │
│  │                                                                                                         │  │
│  │      Repository Pattern    │    SQLAlchemy/SQLModel    │    Async Sessions    │    Connection Pool     │  │
│  └─────────────────────────────────────────────────────────────────────────────────────────────────────────┘  │
└───────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
                         │                          │                          │
                         ▼                          ▼                          ▼
          ┌──────────────────────┐    ┌──────────────────────┐    ┌──────────────────────┐
          │      PostgreSQL      │    │        NATS          │    │       Qdrant         │
          │                      │    │                      │    │                      │
          │  Users, Orgs         │    │  Query Execution     │    │  Vector Search       │
          │  Dashboards, Tiles   │    │  Product Discovery   │    │  Schema Embeddings   │
          │  Conversations       │    │  Metadata Sync       │    │  Tile Embeddings     │
          │  MDL Storage         │    │                      │    │                      │
          │  Audit Logs          │    │         │            │    │                      │
          └──────────────────────┘    └─────────┼────────────┘    └──────────────────────┘
                                                │
                                                ▼
                                   ┌──────────────────────┐
                                   │     Foundation       │
                                   │                      │
                                   │   Product Catalog    │
                                   │   Schema Metadata    │──────────▶  Trino (Data Warehouse)
                                   │   Query Execution    │
                                   └──────────────────────┘

          ┌──────────────────────┐                        ┌──────────────────────┐
          │       Auth0          │                        │       OpenAI         │
          │                      │                        │                      │
          │  JWT Verification    │                        │  GPT-4 (SQL Gen)     │
          │  User Identity       │                        │  Embeddings          │
          └──────────────────────┘                        │  Intent Classification│
                                                          └──────────────────────┘
```

### TTYD Pipeline (Text-to-SQL)

```
User Question
      │
      ▼
┌─────────────────┐
│ Intent Classify │────▶ GREETING/MISLEADING ────▶ SimpleCapability ────▶ Response
└────────┬────────┘
         │
         ├────▶ TILE_DATA ────────────────────────▶ TileDataCapability ────▶ Response
         │
         ├────▶ DASHBOARD_DATA ───────────────────▶ DashboardDataCapability ▶ Response
         │
         ├────▶ SCHEMA_QUESTION/DASHBOARD_INFO ───▶ RAGCapability ─────────▶ Response
         │
         └────▶ TEXT_TO_SQL
                    │
                    ▼
         ┌─────────────────────────────────────────────────────────────────────────┐
         │                         SQL CAPABILITY PIPELINE                         │
         │                                                                         │
         │   Schema Retrieval ──▶ SQL Generation ──▶ SQL Validation ──▶ Execute   │
         │        (Qdrant)           (OpenAI)          (Trino)          (NATS)    │
         │                                                                         │
         │                              │                                          │
         │                              ▼                                          │
         │                     Result Summarization                                │
         │                              │                                          │
         │                              ▼                                          │
         │                     Answer Generation (SSE Stream)                      │
         └─────────────────────────────────────────────────────────────────────────┘
```

### Directory Structure

```
src/
├── main.py                     # FastAPI app, lifespan, middleware
├── config.py                   # Environment configuration
├── routes/                     # API endpoints
│   ├── dashboards.py           # Dashboard CRUD & streaming
│   ├── tiles.py                # Tile management & streaming
│   ├── metrics.py              # Metric definitions
│   ├── conversations.py        # Chat history
│   ├── data.py                 # Raw data queries
│   ├── products.py             # Data product catalog
│   ├── organizations.py        # Org management
│   └── me.py                   # User profile
├── services/                   # Business logic
│   ├── service_dashboard_*.py  # Dashboard operations
│   ├── service_tile*.py        # Tile operations
│   ├── service_sql_*.py        # SQL consolidation
│   ├── service_product*.py     # Product sync
│   └── service_cache.py        # Query caching
├── ttyd/                       # Talk-to-Your-Data module
│   ├── routes/                 # /ttyd/* endpoints
│   ├── services/
│   │   ├── ttyd_orchestrator.py    # Main coordinator
│   │   ├── intent_classifier.py    # Intent detection
│   │   ├── schema_retriever.py     # Vector search
│   │   ├── sql_generator.py        # SQL from NL
│   │   ├── sql_validator.py        # Syntax validation
│   │   ├── answer_generator.py     # NL response
│   │   └── vector_indexer.py       # Embedding indexing
│   ├── capabilities/           # Intent handlers
│   │   ├── sql_capability.py
│   │   ├── rag_capability.py
│   │   ├── tile_data_capability.py
│   │   └── dashboard_data_capability.py
│   ├── prompts/                # LLM prompt templates
│   ├── context/                # Request context models
│   └── database/               # TTYD models & repository
├── db/                         # PostgreSQL setup
├── models/                     # SQLModel definitions
├── sources/nats/               # NATS client & handlers
└── utils/                      # Auth, helpers
```

## Stack

| Component | Technology |
|-----------|------------|
| API | FastAPI + Uvicorn |
| Database | PostgreSQL (SQLAlchemy/SQLModel) |
| Migrations | Alembic |
| Data Warehouse | Trino (via Foundation) |
| Messaging | NATS |
| Vector DB | Qdrant |
| LLM | OpenAI GPT-4 |
| Auth | Auth0 (JWT) |
| Storage | AWS S3 |

## Development

```bash
uv sync                                           # Install
uv run uvicorn src.main:app --reload              # Run
pytest                                            # Test
alembic upgrade head                              # Migrate
alembic revision --autogenerate -m "description"  # New migration
```

## API Docs

- Swagger: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
