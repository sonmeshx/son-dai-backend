# Talk To Your Data (TTYD)

Natural language to SQL conversion and answer generation using AI, vector search, and semantic metadata.

## Overview

TTYD enables users to ask questions in natural language and receive both SQL queries and natural language answers based on your data. It combines:
- **Vector Search** for efficient schema retrieval (Qdrant)
- **MDL (Model Definition Language)** for semantic metadata
- **Azure OpenAI GPT-4** for SQL generation and answer generation
- **Streaming Responses** for real-time user experience
- **100% NATS Compliant** for all database operations

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        TTYD PIPELINE                            │
│                                                                 │
│  1. MDL Generation (One-time)                                  │
│     Foundation Data Products → MDL JSON → PostgreSQL           │
│                                                                 │
│  2. Vector Indexing (One-time)                                 │
│     MDL → Embeddings → Qdrant Vector DB                        │
│                                                                 │
│  3. Query Processing (Real-time)                               │
│     User Question                                               │
│       ↓                                                         │
│     Intent Classification (SQL vs General)                      │
│       ↓                                                         │
│     Vector Search (Retrieve Relevant Tables)                    │
│       ↓                                                         │
│     SQL Generation (GPT-4)                                      │
│       ↓                                                         │
│     ┌─────────────────────────────────────────────┐            │
│     │ 3-Level SQL Validation (Required)           │            │
│     │  Level 1: Syntax (sqlglot + Trino dialect)  │            │
│     │  Level 2: Schema (LocalTrinoValidator)      │            │
│     │  Level 3: Execution (NATS Dry-run)          │            │
│     │  ↓                                           │            │
│     │  If Failed → Auto-Correction (GPT-4) → Retry│            │
│     └─────────────────────────────────────────────┘            │
│       ↓                                                         │
│     SQL Execution (NATS → Foundation → Trino)                  │
│       ↓                                                         │
│     Answer Generation (GPT-4 Streaming)                        │
│       ↓                                                         │
│     Stream to User (Server-Sent Events)                        │
└─────────────────────────────────────────────────────────────────┘
```

## Features

### Core Capabilities
- ✅ **Natural Language to SQL** - Convert questions to SQL queries
- ✅ **Answer Generation** - Generate natural language answers from query results
- ✅ **Streaming Responses** - Real-time streaming using Server-Sent Events (SSE)
- ✅ **Intent Classification** - Distinguish between SQL queries and general questions
- ✅ **Vector Search** - Efficient table retrieval for large schemas (100+ tables)
- ✅ **SQL Validation** - 3-level validation (sqlglot syntax, Trino schema, NATS dry-run)
- ✅ **Conversation Threads** - Multi-turn conversations with context
- ✅ **100% NATS Compliant** - All database operations through NATS

### Technical Features
- Semantic metadata with MDL (Model Definition Language)
- Vector embeddings for schema similarity search
- 3-level SQL validation (syntax → schema → execution)
- Automatic SQL correction on validation errors
- Support for Azure OpenAI and standard OpenAI
- Quality score-based table prioritization
- Relationship-aware SQL generation

## Quick Start

### 1. Prerequisites

```bash
# Python dependencies (handled by uv)
uv sync

# Qdrant vector database
docker-compose -f docker-compose.ttyd.yml up -d

# Azure OpenAI credentials in .env
MX_AZURE_OPENAI_ENDPOINT=https://your-endpoint.openai.azure.com
MX_AZURE_OPENAI_DEPLOYMENT_NAME=gpt-4.1-mini
MX_AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME=text-embedding-3-large
MX_AZURE_OPENAI_API_KEY=your-api-key
MX_AZURE_OPENAI_API_VERSION=2024-12-01-preview

# Qdrant configuration
MX_QDRANT_HOST=localhost
MX_QDRANT_PORT=6333
MX_QDRANT_COLLECTION=table_schemas
```

### 2. Database Setup

```bash
# Run migrations
alembic upgrade head
```

### 3. Index Your Data

```bash
# Via API (recommended)
curl -X POST "http://localhost:8000/ttyd/index-mdl" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"organization": "demo", "force_rebuild": false}'
```

### 4. Start Using TTYD

```bash
# Start backend
make dev

# Test with streaming endpoint
python3 /tmp/test_answer_stream.py "Which shifts have the most overtime?"
```

## API Endpoints

### POST /ttyd/answer/stream ⭐ (Recommended)

Complete end-to-end streaming endpoint that handles everything:
- Intent classification
- SQL generation
- Query execution
- Answer generation
- Real-time streaming

**Request:**
```bash
curl -X POST "http://localhost:8000/ttyd/answer/stream" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{
    "question": "Which shifts have the most overtime?",
    "thread_id": 123  # Optional
  }' \
  --no-buffer
```

**Response (Server-Sent Events):**
```
data: {"type": "progress", "step": "intent_classification", "message": "Analyzing question..."}
data: {"type": "reasoning", "content": "Step 1: Identify relevant tables..."}
data: {"type": "tables", "content": ["manpower_statistics_fs70nx"]}
data: {"type": "sql", "content": "SELECT shift, SUM(overtime_hours) ..."}
data: {"type": "progress", "step": "execution", "message": "Executing query..."}
data: {"type": "answer", "content": "The shifts with"}
data: {"type": "answer", "content": " the most"}
data: {"type": "answer", "content": " overtime are..."}
data: {"type": "done"}
```

### POST /ttyd/ask

Generate SQL from natural language (without execution).

**Request:**
```json
{
  "question": "Which shifts have the most overtime?",
  "thread_id": 123,
  "max_tables": 10
}
```

**Response:**
```json
{
  "task_id": "uuid",
  "sql": "SELECT shift, SUM(overtime_hours) ...",
  "reasoning": "Step 1: Identify relevant tables...",
  "retrieved_tables": ["manpower_statistics_fs70nx"],
  "status": "completed"
}
```

### POST /ttyd/execute

Execute SQL query via NATS.

**Request:**
```json
{
  "sql": "SELECT * FROM manpower_statistics LIMIT 10",
  "limit": 100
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

Poll for SQL execution results.

### Conversation Thread Endpoints

```http
POST   /ttyd/threads              # Create new thread
GET    /ttyd/threads              # List user's threads
GET    /ttyd/threads/{id}/messages  # Get thread messages
```

### Admin Endpoints

```http
POST   /ttyd/index-mdl            # Index MDL from Foundation
POST   /ttyd/upload-mdl           # Upload custom MDL JSON
GET    /ttyd/export-mdl           # Export current MDL
```

## Testing

### Unit Tests
```bash
# Test answer generation
python3 test_ttyd_answer_generation.py

# Test individual components
python3 test_ttyd_direct.py
```

### API Tests
```bash
# Test complete API
python3 test_ttyd_api.py

# Test streaming endpoint
python3 /tmp/test_answer_stream.py "Your question here"

# Test single question end-to-end
python3 test_ttyd.py "Which shifts have the most overtime?"
```

### Batch Testing
```bash
# Process CSV of questions
python3 test_ttyd_batch_simple.py input.csv output.csv
```

## Performance

### Latency
- **MDL Generation**: ~30s (one-time, cached)
- **Vector Indexing**: ~2-5s per 100 tables (one-time)
- **Schema Retrieval**: ~200-500ms
- **SQL Generation**: ~2-4s
- **Answer Generation**: ~2-3s (streaming starts immediately)
- **Total (complete flow)**: ~5-10s per question

### Cost (per 1000 questions)
- **Embeddings**: $0.13
- **SQL Generation**: $15-30
- **Answer Generation**: $5-10
- **Total**: ~$20-43 per 1000 questions

## SQL Validation Process

TTYD uses a comprehensive 3-level validation process to ensure SQL correctness:

### Level 1: Syntax Validation (sqlglot)
- **Fast local check** using sqlglot parser with Trino dialect
- Validates SQL syntax before any network calls
- Catches Trino-specific incompatibilities:
  - `INTERVAL WEEK/MONTH/YEAR` → Must use `DAY` instead
  - Common syntax errors

### Level 2: Schema Validation (LocalTrinoValidator)
- **Validates against actual Trino schema**
- Checks table and column names exist
- Catches schema mismatches early
- Provides detailed error messages for correction

### Level 3: Execution Validation (NATS Dry-Run)
- **Full validation through production path**: NATS → Foundation → Trino
- Validates permissions and data access
- Ensures query will execute successfully
- Final check before actual execution

### Auto-Correction
If validation fails, TTYD automatically:
1. Analyzes the error message
2. Uses GPT-4 to correct the SQL
3. Re-validates the corrected SQL
4. Attempts up to 1 retry

## Troubleshooting

### Azure OpenAI DeploymentNotFound Error

Ensure deployment names in `.env` match your Azure OpenAI deployments:
```bash
MX_AZURE_OPENAI_DEPLOYMENT_NAME=gpt-4.1-mini  # Must match your deployment
MX_AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME=text-embedding-3-large
```

### Qdrant Connection Issues
```bash
# Check Qdrant status
docker ps | grep qdrant

# Check Qdrant logs
docker logs dai-qdrant
```

### SQL Execution Failures
```bash
# Check failed tasks
psql $DATABASE_URL -c "SELECT error_message FROM sql_task_registry WHERE status = 'FAILED' LIMIT 5;"
```

## Frontend Integration

### React Hook Example

```typescript
import { useState, useCallback } from 'react';

export function useTTYD() {
  const [sql, setSQL] = useState('');
  const [answer, setAnswer] = useState('');
  const [loading, setLoading] = useState(false);

  const askQuestion = useCallback(async (question: string) => {
    setLoading(true);
    setSQL('');
    setAnswer('');

    const response = await fetch('/ttyd/answer/stream', {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${getToken()}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ question })
    });

    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      const chunk = decoder.decode(value);
      const lines = chunk.split('\n');

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const event = JSON.parse(line.slice(6));

          if (event.type === 'sql') setSQL(event.content);
          else if (event.type === 'answer') setAnswer(prev => prev + event.content);
        }
      }
    }

    setLoading(false);
  }, []);

  return { sql, answer, loading, askQuestion };
}
```

## License

Proprietary - Internal use only

---

**Version**: 1.0
**Last Updated**: 2025-11-23
**Status**: Production Ready
