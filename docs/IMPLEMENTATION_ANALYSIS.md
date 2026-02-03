# TTYD (Talk To Your Data) Implementation Analysis

> **Status**: Reference document for TTYD architecture and implementation.  
> **Related**: See [TTYD_ORCHESTRATOR_ASSESSMENT.md](TTYD_ORCHESTRATOR_ASSESSMENT.md) for orchestrator quality assessment.  
> **Testing**: See `dai-backend/evals/` for the evaluation framework (334 tests).

Comprehensive analysis of the TTYD implementation in dai-backend.

---

## Overview

TTYD is a sophisticated **Natural Language to SQL** system that converts user questions into SQL queries and generates natural language answers. It's a production-grade implementation with vector search, 3-level SQL validation, streaming responses, and a modular capability architecture.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              TTYD ARCHITECTURE                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─────────────┐   ┌──────────────────┐   ┌─────────────────────────────┐  │
│  │   FastAPI   │──▶│  TTYDOrchestrator │──▶│      Capability Registry    │  │
│  │   Routes    │   │                  │   │  ┌─────────────────────────┐ │  │
│  └─────────────┘   │  - MDL mgmt      │   │  │ SimpleCapability       │ │  │
│                    │  - Context build │   │  │ RAGCapability          │ │  │
│                    │  - Intent routing│   │  │ TileDataCapability     │ │  │
│                    └──────────────────┘   │  │ DashboardDataCapability│ │  │
│                             │             │  │ SQLCapability          │ │  │
│                             ▼             │  └─────────────────────────┘ │  │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                         SERVICE LAYER                                  │  │
│  │                                                                        │  │
│  │  ┌─────────────┐   ┌─────────────────┐   ┌────────────────────────┐  │  │
│  │  │   Intent    │   │    Schema       │   │   SQL Generation       │  │  │
│  │  │ Classifier  │   │   Retriever     │   │   (2-step process)     │  │  │
│  │  │             │   │                 │   │   ┌─────────────────┐  │  │  │
│  │  │ - TEXT_TO_SQL│   │ - Vector search │   │   │ 1. Reasoning    │  │  │  │
│  │  │ - TILE_DATA │   │ - Table ranking │   │   │    Generator    │  │  │  │
│  │  │ - DASHBOARD │   │ - DDL building  │   │   │ 2. SQL Generator │  │  │  │
│  │  │ - RAG types │   │                 │   │   └─────────────────┘  │  │  │
│  │  └─────────────┘   └─────────────────┘   └────────────────────────┘  │  │
│  │                                                                        │  │
│  │  ┌─────────────────────────────────────────────────────────────────┐  │  │
│  │  │                    SQL VALIDATION (3-Level)                      │  │  │
│  │  │  Level 1: sqlglot (Trino syntax)                                 │  │  │
│  │  │  Level 2: LocalTrinoValidator (Schema check)                     │  │  │
│  │  │  Level 3: NATS dry-run (Execution validation)                    │  │  │
│  │  │  → Auto-correction on failure                                    │  │  │
│  │  └─────────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                             │                                               │
│                             ▼                                               │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                        DATA LAYER                                      │  │
│  │                                                                        │  │
│  │  ┌────────────┐   ┌────────────┐   ┌────────────┐   ┌─────────────┐  │  │
│  │  │  PostgreSQL │   │   Qdrant   │   │    NATS    │   │ Azure OpenAI │  │  │
│  │  │ (Threads,   │   │  (Vector   │   │ (Query     │   │ (GPT-4,      │  │  │
│  │  │  Messages,  │   │   Search)  │   │  Execution)│   │  Embeddings) │  │  │
│  │  │  MDL Cache) │   │            │   │            │   │              │  │  │
│  │  └────────────┘   └────────────┘   └────────────┘   └─────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Directory Structure

```
src/ttyd/
├── capabilities/           # Pluggable intent handlers
│   ├── base.py            # Capability abstract class & registry
│   ├── simple_capability.py   # GREETING, MISLEADING
│   ├── rag_capability.py      # DASHBOARD_INFO, SCHEMA_QUESTION
│   ├── tile_data_capability.py    # TILE_DATA
│   ├── dashboard_data_capability.py   # DASHBOARD_DATA
│   └── sql_capability.py      # TEXT_TO_SQL
├── context/               # Context enrichment
│   ├── models.py          # TTYDContext, TileContext, etc.
│   └── provider.py        # ContextProvider
├── database/              # Persistence
│   ├── models.py          # SQLAlchemy models
│   └── repository.py      # TTYDRepository
├── domain/                # Domain registry
├── models/                # Pydantic models
│   ├── mdl.py            # MDL (Model Definition Language)
│   ├── requests.py       # API request models
│   └── responses.py      # API response models
├── prompts/              # LLM prompts
│   ├── intent_classification.py
│   ├── sql_generation.py
│   ├── sql_generation_reasoning.py
│   ├── sql_correction.py
│   ├── sql_rules.py
│   └── answer_generation.py
├── routes/               # FastAPI routes
│   └── api.py
└── services/             # Core services
    ├── ttyd_orchestrator.py    # Main orchestration
    ├── intent_classifier.py    # Intent classification
    ├── schema_retriever.py     # Vector search for schemas
    ├── sql_generation_reasoning.py  # Step 1: Reasoning
    ├── sql_generator.py        # Step 2: SQL generation
    ├── sql_validator.py        # 3-level validation
    ├── sql_post_processor.py   # SQL fixes
    ├── local_trino_validator.py # Local schema validation
    ├── mdl_generator.py        # MDL from Foundation
    ├── vector_indexer.py       # Schema indexing
    ├── answer_generator.py     # NL answer streaming
    ├── result_summarizer.py    # Summarize for context
    ├── question_generator.py   # Suggested questions
    ├── dashboard_tile_indexer.py
    ├── dashboard_tile_retriever.py
    └── audit_logger.py         # Audit trail
```

---

## Key Components

### 1. Intent Classification

```python
class UserIntent(str, Enum):
    # Data query intents
    TEXT_TO_SQL = "TEXT_TO_SQL"      # Convert question to SQL
    TILE_DATA = "TILE_DATA"          # Get tile values
    DASHBOARD_DATA = "DASHBOARD_DATA" # Get all tiles data
    
    # RAG intents
    DASHBOARD_INFO = "DASHBOARD_INFO"  # Questions about dashboards
    SCHEMA_QUESTION = "SCHEMA_QUESTION" # Questions about data structure
    CONTEXT_EXPLANATION = "CONTEXT_EXPLANATION"
    
    # Simple intents
    GENERAL = "GENERAL"
    GREETING = "GREETING"
    MISLEADING_QUERY = "MISLEADING_QUERY"
```

The `IntentClassifier` uses LLM to:
1. Classify user intent into one of the above categories
2. Rephrase follow-up questions with full context
3. Support compound questions with multiple intents

### 2. Capability System

Pluggable architecture for handling different intent types:

```python
class Capability(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...
    
    @property
    @abstractmethod
    def supported_intents(self) -> List[IntentType]: ...
    
    @abstractmethod
    async def can_handle(self, context, intent, question) -> bool: ...
    
    @abstractmethod
    async def execute(self, context, question, intent) -> CapabilityResult: ...
```

**Registered Capabilities:**

| Capability | Intents Handled | Description |
|------------|-----------------|-------------|
| `SimpleCapability` | GREETING, MISLEADING | Static responses |
| `RAGCapability` | DASHBOARD_INFO, SCHEMA_QUESTION, GENERAL, CONTEXT_EXPLANATION | Vector search + LLM answer |
| `TileDataCapability` | TILE_DATA | Execute tile metric SQL |
| `DashboardDataCapability` | DASHBOARD_DATA | Execute all dashboard tiles |
| `SQLCapability` | TEXT_TO_SQL | Full NL→SQL pipeline |

### 3. SQL Generation (2-Step Process)

**Step 1: Reasoning Generation** (`SQLReasoningGenerator`)
- Analyzes question + schema
- Creates step-by-step plan for SQL
- Identifies relevant tables, joins, aggregations

**Step 2: SQL Generation** (`SQLGenerator`)
- Follows reasoning plan
- Generates Trino-compatible SQL
- Handles error cases gracefully

### 4. 3-Level SQL Validation

| Level | Validator | Purpose |
|-------|-----------|---------|
| 1 | `sqlglot` | Trino syntax validation (INTERVAL, etc.) |
| 2 | `LocalTrinoValidator` | Schema validation (tables/columns exist) |
| 3 | NATS dry-run | Full execution validation through production path |

**Auto-Correction:** If validation fails, LLM attempts to correct the SQL based on error message.

```python
async def validate_sql(self, user, sql) -> Tuple[bool, Optional[str], Optional[str]]:
    # Level 1: Syntax
    syntax_valid, syntax_error = self._validate_trino_syntax(sql)
    if not syntax_valid:
        return False, f"SQL syntax error: {syntax_error}", None
    
    # Level 2: Schema
    if self.local_trino_validator:
        local_valid, local_error = self.local_trino_validator.validate_sql(sql)
        if not local_valid:
            return False, local_error, None
    
    # Level 3: Execution
    task = await self.nats_service.execute_query_task(user, sql)
    result = await self._wait_for_task_completion(user, task.task_id)
    
    if result.status == TaskStatus.COMPLETED:
        return True, None, task.task_id  # Return task_id for reuse
    else:
        return False, result.error_message, None
```

### 5. Context Enrichment

```python
class TTYDContext:
    user_id: int
    organization: str
    scope: TTYDScope  # TILE, DASHBOARD, ORGANIZATION, GLOBAL
    
    tile: Optional[TileContext]      # Tile being viewed
    dashboard: Optional[DashboardContext]  # Dashboard context
    conversation: Optional[ConversationContext]  # Thread history
    relevant_products: List[ProductContext]  # For schema boosting
    
    def get_boost_table_names(self) -> Set[str]:
        """Get table names from tile metrics to boost in retrieval"""
```

The `ContextProvider` enriches context from:
- **Tile context**: Tile name, metrics, underlying tables
- **Dashboard context**: All tiles and their tables
- **Conversation context**: Previous questions, SQL, result summaries

### 6. Schema Retrieval (Vector Search)

```python
class SchemaRetriever:
    async def retrieve_relevant_schema(
        self, question, organization, 
        conversation_history, max_tables,
        required_table_names
    ) -> Dict[str, Any]:
        # 1. Embed question with conversation context
        query_vector = await self._embed_query(query_text)
        
        # 2. Vector search for relevant tables
        table_results = self._search_tables(query_vector, org, limit)
        
        # 3. Ensure required tables included (from tile metrics)
        table_results = self._ensure_required_tables(...)
        
        # 4. Get column details
        column_chunks = self._get_column_chunks(table_names, org)
        
        # 5. Build DDL statements
        ddls = self._build_ddls(table_results, column_chunks)
        
        return {
            "tables": table_names,
            "ddls": ddls,
            "relationships": relationships,
            "metadata": {"quality_scores": ..., "display_names": ...}
        }
```

### 7. Streaming Response (SSE)

The main endpoint `/ttyd/answer/stream` returns Server-Sent Events:

```
data: {"type": "thinking", "step_id": "intent", "label": "Understanding question", "status": "in_progress"}
data: {"type": "intent", "intent": "TEXT_TO_SQL", "rephrased": "..."}
data: {"type": "thinking", "step_id": "schema", "label": "Finding relevant tables", "status": "completed"}
data: {"type": "tables", "content": ["table1", "table2"]}
data: {"type": "reasoning", "content": "Step 1: Identify..."}
data: {"type": "sql", "content": "SELECT ..."}
data: {"type": "thinking", "step_id": "execute", "label": "Running query", "status": "in_progress"}
data: {"type": "answer", "content": "The results show..."}
data: {"type": "done"}
```

---

## API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/ttyd/answer/stream` | POST | **Main endpoint** - Complete NL→SQL→Answer flow |
| `/ttyd/ask` | POST | Generate SQL only (no execution) |
| `/ttyd/execute` | POST | Execute SQL via NATS |
| `/ttyd/task/{task_id}` | GET | Poll for execution results |
| `/ttyd/threads` | GET/POST | Conversation thread management |
| `/ttyd/threads/{id}/messages` | GET/POST | Message management |
| `/ttyd/threads/{id}/recommendations` | GET/POST | Follow-up question suggestions |
| `/ttyd/index-mdl` | POST | Index schema from Foundation |
| `/ttyd/upload-mdl` | POST | Upload custom MDL JSON |
| `/ttyd/export-mdl` | GET | Export current MDL |
| `/ttyd/index-dashboards` | POST | Index dashboard/tile metadata |
| `/ttyd/suggested-questions` | GET | Generate suggested questions |

---

## Data Flow

```
User Question
    │
    ▼
┌─────────────────────────────────────────┐
│ 1. Context Building                      │
│    - Load tile/dashboard context         │
│    - Get conversation history            │
│    - Identify required tables            │
└─────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────┐
│ 2. Intent Classification                 │
│    - Determine: TEXT_TO_SQL, TILE_DATA, │
│      DASHBOARD_INFO, GREETING, etc.      │
│    - Rephrase follow-up questions        │
└─────────────────────────────────────────┘
    │
    ├──────────────────────────────────────┐
    │ (TEXT_TO_SQL path)                   │
    ▼                                      │
┌─────────────────────────────────────────┐│
│ 3. Schema Retrieval                      ││
│    - Embed question + history            ││
│    - Vector search in Qdrant             ││
│    - Include required tables from tile   ││
│    - Build DDL statements                ││
└─────────────────────────────────────────┘│
    │                                      │
    ▼                                      │
┌─────────────────────────────────────────┐│
│ 4. SQL Generation (2-step)               ││
│    a) Generate reasoning plan            ││
│    b) Generate SQL from plan             ││
└─────────────────────────────────────────┘│
    │                                      │
    ▼                                      │
┌─────────────────────────────────────────┐│
│ 5. SQL Validation (3-level)              ││
│    Level 1: sqlglot syntax               ││
│    Level 2: Local Trino schema           ││
│    Level 3: NATS dry-run                 ││
│    → Auto-correct on failure             ││
└─────────────────────────────────────────┘│
    │                                      │
    ▼                                      │
┌─────────────────────────────────────────┐│
│ 6. SQL Execution                         ││
│    - Execute via NATS → Foundation       ││
│    - Poll for results                    ││
└─────────────────────────────────────────┘│
    │                                      │
    ▼                                      │
┌─────────────────────────────────────────┐│
│ 7. Answer Generation                     ││
│    - Stream NL answer from results       ││
│    - Generate result summary             ││
│    - Save to conversation thread         ││
└─────────────────────────────────────────┘│
    │◀─────────────────────────────────────┘
    ▼
Response (SSE Stream)
```

---

## Key Design Patterns

### 1. Short-Lived Sessions
To avoid connection pool exhaustion during long-running streaming requests:

```python
# Use short-lived session for each poll
async with get_async_session_context() as session:
    tasks_service = TasksService(session)
    result = await tasks_service.get_task_result(user, task_id)
# Session closed - safe to sleep
await asyncio.sleep(1)
```

### 2. Semaphore for Concurrency Control

```python
MAX_CONCURRENT_STREAMS = 30
_streaming_semaphore = asyncio.Semaphore(MAX_CONCURRENT_STREAMS)

async def generate_stream():
    async with _streaming_semaphore:
        # ... streaming logic
```

### 3. Idempotent Message Creation

```python
user_msg, created = await repository.find_or_create_user_message(
    thread_id=request.thread_id,
    question=request.question,
)
```

### 4. Required Table Boosting
When user views a tile, those tables are always included:

```python
required_table_names = list(ttyd_context.get_boost_table_names())
schema_context = await self.schema_retriever.retrieve_relevant_schema(
    question=question,
    required_table_names=required_table_names,  # Always include
)
```

### 5. Validation Task Reuse
When validation succeeds, the task result is reused instead of re-executing:

```python
if validation_task_id:
    task_id = validation_task_id  # Reuse validation result
else:
    task_id = await orchestrator.execute_sql(user, sql)
```

---

## MDL (Model Definition Language)

MDL provides semantic metadata about the data schema:

```python
class ModelMDL(BaseModel):
    name: str                    # Table name
    columns: List[ColumnMDL]     # Column definitions
    primary_key: Optional[str]   # Primary key column
    description: Optional[str]   # Human-readable description
    display_name: Optional[str]  # User-friendly name
    
    def to_ddl(self, catalog=None, schema=None) -> str:
        """Generate DDL statement for SQL generation context"""
```

MDL is:
1. Generated from Foundation data products
2. Stored in PostgreSQL for persistence
3. Indexed in Qdrant for vector search
4. Used to build DDL context for SQL generation

---

## Performance Characteristics

| Operation | Latency |
|-----------|---------|
| Intent Classification | ~500ms |
| Schema Retrieval | ~200-500ms |
| SQL Reasoning | ~1-2s |
| SQL Generation | ~2-4s |
| SQL Validation | ~1-2s |
| Query Execution | Variable |
| Answer Generation | ~2-3s (streaming) |
| **Total** | ~5-10s per question |

### Cost Estimates (per 1000 questions)
- **Embeddings**: $0.13
- **SQL Generation**: $15-30
- **Answer Generation**: $5-10
- **Total**: ~$20-43 per 1000 questions

---

## Integration Points

### 1. Foundation/NATS
All SQL execution goes through NATS → Foundation → Trino:
```python
task = await self.nats_service.execute_query_task(
    user=user, sql_query=sql, callback=parse_callback
)
```

### 2. Qdrant
Vector storage for schema and dashboard/tile metadata:
```python
results = self.qdrant.query_points(
    collection_name=self.collection_name,
    query=query_vector,
    query_filter=Filter(...),
    limit=max_tables,
)
```

### 3. Azure OpenAI
GPT-4 for SQL generation, embeddings for search:
```python
response = await self.openai.chat.completions.create(
    model=config.azure_openai_deployment_name,
    messages=[...],
    temperature=0,
)
```

### 4. PostgreSQL
Threads, messages, MDL cache, audit logs:
```python
class TTYDRepository:
    async def create_thread(self, user_id, organization, title)
    async def add_message(self, thread_id, role, question, sql, ...)
    async def get_conversation_history(self, thread_id, limit)
    async def save_mdl(self, organization, mdl)
```

---

## Strengths

- ✅ **Production-grade architecture** with capability system
- ✅ **3-level SQL validation** prevents execution errors
- ✅ **Auto-correction** improves success rate
- ✅ **Context-aware** schema retrieval with tile/dashboard boosting
- ✅ **Streaming SSE** for real-time UX
- ✅ **Conversation threads** with result summaries for follow-ups
- ✅ **Connection pool management** with short-lived sessions
- ✅ **Audit logging** for debugging and analytics
- ✅ **MDL (Model Definition Language)** for semantic metadata
- ✅ **Idempotent operations** for reliability

---

## Integration with ttyd-eval

The `ttyd-eval` framework evaluates this implementation through the `DaiTTYD` provider:

### Provider Configuration
```yaml
# config.yaml
ttyd_providers:
  dai:
    class_name: "DaiTTYD"
    params:
      base_url: "https://api-uat.dashboards.ai"
      num_concurrent_requests: 1
      timeout_seconds: 3600.0
```

### Context Passing
The evaluation framework passes dashboard/tile context from dataset tags:

```python
# DaiTTYD provider extracts context from records
tags = record.tags or {}
dashboard_id = tags.get("dashboard_id")
tile_id = tags.get("tile_id")

payload = {
    "question": question,
    "thread_id": thread_id,
    "dashboard_id": int(dashboard_id) if dashboard_id else None,
    "tile_id": int(tile_id) if tile_id else None,
}
```

### Evaluation Datasets

| Dataset | Questions | Context | Purpose |
|---------|-----------|---------|---------|
| `cargo-flight-synthetic-qa.json` | 25 | None | General TTYD capability |
| `aviation-cargo-tile-qa.json` | 28 | Dashboard + Tile IDs | Context-aware evaluation |
| `regression.json` | 25 | None | Regression testing |

### Evaluation Scorers

| Scorer | What it Tests |
|--------|---------------|
| `SummaryGuidelines("concise")` | Answer brevity |
| `SummaryGuidelines("factual")` | Factual accuracy |
| `SummaryEquivalence` | Answer matches expectation |
| `SQLEquivalence` | SQL produces correct results |

### Caching

The eval framework caches results to `.cache/` directory, keyed by:
- Provider type (`DaiTTYD`)
- Question text
- Context tags (`dashboard_id`, `tile_id`, `session_id`)

This prevents redundant API calls during iterative development.

---

## Future Capabilities (Defined but Not Implemented)

The `IntentType` enum includes planned capabilities:

```python
class IntentType(str, Enum):
    # Future capability intents
    TREND_ANALYSIS = "trend_analysis"     # "What's the trend for X?"
    COMPARISON = "comparison"             # "Compare X vs Y"
    ANOMALY_DETECTION = "anomaly"         # "Any unusual patterns?"
    FORECAST = "forecast"                 # "Predict next month"
    INSIGHT = "insight"                   # "Tell me something interesting"
    ACTION = "action"                     # "Create an alert when..."
    CLARIFICATION = "clarification"       # "What do you mean by X?"
    FOLLOW_UP = "follow_up"              # Continue previous context
```

---

*Last Updated: 2026-02-02*
