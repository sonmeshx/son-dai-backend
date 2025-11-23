# Talk To Your Data (TTYD)

Natural language to SQL conversion using MDL (Model Definition Language) and vector database for efficient schema retrieval.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     DAI BACKEND                             │
│                                                             │
│  1. MDL Generation (One-time Setup)                        │
│     Foundation Data Products → MDL JSON → PostgreSQL       │
│                                                             │
│  2. Vector Indexing (Background Job)                       │
│     MDL JSON → Chunks → OpenAI Embeddings → Qdrant        │
│                                                             │
│  3. Query Pipeline (Real-time)                             │
│     User Question → Embed → Vector Search (top 10 tables)  │
│     → Build Context → GPT-4 Generate SQL → NATS Validate   │
│     → Return SQL                                            │
│                                                             │
│  4. Execution Pipeline                                      │
│     SQL → NATS → Foundation → Trino → Results             │
└─────────────────────────────────────────────────────────────┘
```

## Features

- **MDL (Model Definition Language)**: Semantic layer with business context
- **Vector Search**: Efficient table retrieval for large databases (100+ tables)
- **GPT-4 SQL Generation**: High-quality SQL from natural language
- **SQL Validation**: Dry-run validation via NATS before execution
- **SQL Correction**: Auto-correction on validation errors
- **Conversation Threads**: Multi-turn conversations with context
- **100% NATS Compliant**: All database operations through NATS
- **No AGPL Dependencies**: Clean, proprietary codebase

## Setup

### 1. Install Dependencies

```bash
# Install Python dependencies
uv sync

# Start Qdrant vector database
docker-compose -f docker-compose.ttyd.yml up -d
```

### 2. Environment Variables

Add to `.env`:

```bash
# OpenAI
MX_OPENAI_API_KEY=sk-...
MX_OPENAI_MODEL=gpt-4-turbo-preview
MX_OPENAI_EMBEDDING_MODEL=text-embedding-3-large

# Qdrant
MX_QDRANT_HOST=localhost
MX_QDRANT_PORT=6333
MX_QDRANT_COLLECTION=table_schemas

# TTYD Configuration
MX_TTYD_MAX_TABLES=10
MX_TTYD_MAX_COLUMNS_PER_TABLE=50
```

### 3. Run Database Migrations

```bash
alembic upgrade head
```

### 4. Index MDL (One-time Setup)

```bash
# Via API
curl -X POST "http://localhost:8000/ttyd/index-mdl" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "organization": "demo",
    "force_rebuild": false
  }'
```

Or programmatically:

```python
from src.ttyd.services.ttyd_orchestrator import TTYDOrchestrator

orchestrator = TTYDOrchestrator(session, nats_service, qdrant_client, openai_client)
await orchestrator.ensure_mdl_indexed(user, organization="demo")
```

## API Endpoints

### POST /ttyd/ask

Convert natural language to SQL.

**Request:**
```json
{
  "question": "What are the top 10 customers by revenue?",
  "thread_id": 123,
  "conversation_history": [
    {"question": "Show me all orders", "sql": "SELECT * FROM orders"}
  ],
  "max_tables": 10
}
```

**Response:**
```json
{
  "task_id": "uuid",
  "sql": "SELECT customer_name, SUM(revenue) as total_revenue FROM customers...",
  "reasoning": "To find top customers by revenue, I'll join customers with orders...",
  "retrieved_tables": ["customers", "orders"],
  "status": "completed",
  "error": null
}
```

### POST /ttyd/execute

Execute SQL via NATS.

**Request:**
```json
{
  "sql": "SELECT * FROM customers LIMIT 10",
  "limit": 100,
  "response_id": 456
}
```

**Response:**
```json
{
  "task_id": "uuid",
  "status": "pending"
}
```

### GET /ttyd/task/{task_id}

Poll for execution results.

**Response:**
```json
{
  "task_id": "uuid",
  "status": "completed",
  "data": {
    "rows": [[...]],
    "columns": [...]
  },
  "error": null
}
```

### POST /ttyd/index-mdl

Generate and index MDL (admin operation).

**Request:**
```json
{
  "organization": "demo",
  "force_rebuild": false
}
```

### GET /ttyd/threads

List conversation threads.

### GET /ttyd/threads/{thread_id}/messages

Get messages for a thread.

### POST /ttyd/threads

Create a new conversation thread.

## Components

### MDL (Model Definition Language)

Semantic layer that provides:
- **Business Context**: Descriptions, owners, quality scores
- **Relationships**: How tables connect
- **Calculated Fields**: Pre-defined formulas
- **Metadata**: Tags, URNs, data lineage

### Vector Database (Qdrant)

Stores embedded table schemas for fast retrieval:
- **Table Descriptions**: High-level table context
- **Column Details**: Full DDL with 50 columns per chunk
- **Metadata Filtering**: By organization, quality score, owner

### Services

- **MDLGenerator**: Generate MDL from Foundation data products
- **VectorIndexer**: Index MDL into Qdrant
- **SchemaRetriever**: Retrieve relevant tables via vector search
- **SQLGenerator**: Generate SQL using GPT-4
- **SQLValidator**: Validate and correct SQL via NATS
- **TTYDOrchestrator**: Main orchestrator coordinating all services

## Performance

### Query Latency

- **MDL Generation**: ~30s (one-time, cached)
- **Vector Indexing**: ~2-5s per 100 tables (one-time)
- **Schema Retrieval**: ~200-500ms (vector search)
- **SQL Generation**: ~2-4s (GPT-4 API)
- **SQL Validation**: ~500-1000ms (NATS dry-run)
- **Total (ask)**: ~3-6s per question

### Cost Estimation

Per 1000 questions:
- **Embeddings**: $0.13 (text-embedding-3-large)
- **SQL Generation**: $15-30 (GPT-4 turbo, 8-15K tokens/query)
- **SQL Correction**: $3-6 (10% failure rate × 1 retry)
- **Total**: ~$18-36 per 1000 questions

### Scalability

- **Tables**: Tested up to 500 tables
- **Columns**: Up to 50 columns per table (chunked)
- **Concurrent Users**: Limited by OpenAI API rate limits
- **Vector DB**: Qdrant handles millions of vectors

## Troubleshooting

### MDL Not Indexed

```bash
# Check MDL storage
SELECT * FROM ttyd_mdl_storage WHERE organization = 'demo';

# Force rebuild
curl -X POST "http://localhost:8000/ttyd/index-mdl" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"organization": "demo", "force_rebuild": true}'
```

### Qdrant Connection Issues

```bash
# Check Qdrant status
docker ps | grep qdrant

# Check Qdrant logs
docker logs dai-qdrant

# Test connection
curl http://localhost:6333/collections
```

### SQL Validation Failures

Check NATS logs for dry-run errors:
```bash
# View task registry
SELECT * FROM sql_task_registry WHERE status = 'FAILED' ORDER BY created_at DESC;
```

### OpenAI API Errors

```bash
# Test API key
curl https://api.openai.com/v1/models \
  -H "Authorization: Bearer $OPENAI_API_KEY"
```

## Development

### Running Tests

```bash
pytest src/ttyd/tests/
```

### Adding New Prompt Rules

Edit `src/ttyd/prompts/sql_generation.py`:

```python
SYSTEM_PROMPT = """
... existing rules ...

8. New Rule:
   - Your new SQL generation rule here
"""
```

### Customizing Vector Search

Edit `src/ttyd/services/schema_retriever.py`:

```python
# Adjust relevance threshold
results = self.qdrant.search(
    score_threshold=0.5,  # Increase for stricter matching
    limit=10,              # Increase to retrieve more tables
)
```

### Debugging SQL Generation

Enable verbose logging:

```python
import logging
logging.getLogger("src.ttyd").setLevel(logging.DEBUG)
```

## Architecture Decisions

### Why MDL?

- **Business Context**: LLMs need descriptions, relationships
- **Token Efficiency**: Structured format vs verbose DDL
- **Governance**: Centralized metadata management

### Why Vector DB?

- **Scalability**: 100+ tables exceed LLM context limits
- **Relevance**: Semantic search finds related tables
- **Cost**: Reduces tokens by 80-90% for large schemas

### Why GPT-4?

- **Quality**: 90%+ SQL accuracy vs 70% with GPT-3.5
- **Complex Queries**: Handles multi-table joins, aggregations
- **Reasoning**: Provides explainable SQL generation

## Future Enhancements

- [ ] SQL Answer Generation (text from query results)
- [ ] Chart Generation (visualization specs)
- [ ] Historical Question Caching (avoid regeneration)
- [ ] Intent Classification (handle non-SQL queries)
- [ ] Column Pruning (LLM-based column selection)
- [ ] SQL Samples (few-shot learning)
- [ ] Multi-tenant Isolation (org-specific models)

## License

Proprietary - Internal use only
