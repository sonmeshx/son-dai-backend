# Component Evaluation Tests

```bash
uv run pytest evals/component_evals/ -v
```

## What this command does

### Step 1: `uv run` resolves the virtualenv

`uv` reads `pyproject.toml`, finds the `.venv/` directory, and runs `pytest` with all project dependencies available.

### Step 2: pytest reads its config

From `pyproject.toml`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
norecursedirs = ["evals/answer_quality"]
filterwarnings = [
    "ignore:Field name \"schema\" in \"ProductMetadata\"...",
    "ignore:Using extra keyword arguments on `Field` is deprecated...",
]
```

- `asyncio_mode = "auto"` — async test functions are automatically detected and run with asyncio
- `norecursedirs` — only blocks `answer_quality`, not `component_evals`
- `filterwarnings` — suppresses known SQLModel/Pydantic deprecation warnings

### Step 3: conftest.py sets up the environment

Before any test runs, `evals/component_evals/conftest.py` executes:

```python
# Set required env vars BEFORE importing any backend code
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-evals-only")
os.environ.setdefault("MX_AUTH0_DOMAIN", "test.auth0.com")
os.environ.setdefault("MX_AUTH0_CLIENT_ID", "test-client-id")
os.environ.setdefault("MX_AUTH0_AUDIENCE", "test-audience")
os.environ.setdefault("MX_AUTH0_ISSUER", "https://test.auth0.com/")
os.environ.setdefault("MX_ENV", "test")
os.environ.setdefault("MX_RELEASE_TAG", "test")
```

This is required because `src/config.py` loads at import time (Pydantic Settings) and validates these fields exist.

### Step 4: pytest discovers 17 test files

All files named `test_*.py` in `evals/component_evals/` are collected. Most are named `test_*_live.py` because they call real OpenAI APIs.

### Step 5: fixtures resolve (the dependency chain)

Tests use a chain of fixtures defined across 3 files:

```
conftest.py (fixtures)
    ↓ imports from
compat.py (mock infrastructure)
    ↓ uses data from
fixtures.py (test data)
```

**The key fixture is `testable_orchestrator`**, which creates a full TTYD pipeline with:
- **Real OpenAI** — actual API calls for intent classification, SQL generation, etc.
- **Mock NATS** — `MockNATSService` returns predefined query results instantly
- **Mock Qdrant** — `MockQdrantClient` stores vectors in memory
- **Mock Database** — `InMemorySession` replaces AsyncSession with dict-based storage

```python
@pytest_asyncio.fixture
async def testable_orchestrator():
    orchestrator = TestableTTYDOrchestrator(use_real_openai=True, use_real_nats=False)
    yield orchestrator
    await orchestrator.close()
```

From this orchestrator, child fixtures extract individual components:

```
testable_orchestrator
  ├── intent_classifier    → orchestrator.intent_classifier
  ├── schema_retriever     → orchestrator.schema_retriever
  ├── sql_generator        → orchestrator.sql_generator
  ├── sql_validator         → orchestrator.sql_validator (MockNATS)
  ├── openai_client        → orchestrator.openai
  ├── sql_capability       → SQLCapability(schema_retriever, sql_generator, ...)
  ├── tile_data_capability → TileDataCapability(session, nats, openai, ...)
  ├── rag_capability       → RAGCapability(dashboard_retriever, schema_retriever, openai)
  └── simple_capability    → SimpleCapability()
```

### Step 6: API key gate

Most tests require an OpenAI API key:

```python
@pytest.fixture(scope="session")
def api_key():
    key = os.getenv("OPENAI_API_KEY") or os.getenv("MX_OPENAI_API_KEY")
    if not key:
        pytest.skip("OPENAI_API_KEY or MX_OPENAI_API_KEY not set")
    return key
```

**Without a valid API key, most tests are skipped** (not failed).

---

## Infrastructure requirements

| Service | Required? | Used for |
|---------|-----------|----------|
| **OpenAI API** | Yes (most tests skip without it) | Intent classification, SQL generation, answer generation |
| **Docker services** | No (mocked) | MockNATSService, MockQdrantClient, InMemorySession replace them |
| **NATS** | Only for `sql_validator_real_nats` fixture | Execution validation tests |
| **Trino** | Only for real NATS tests | Query execution |
| **PostgreSQL** | No (mocked by InMemorySession) | — |
| **Qdrant** | No (mocked by MockQdrantClient) | — |

---

## Mock infrastructure (compat.py)

### `InMemorySession`
Replaces SQLAlchemy `AsyncSession`. Stores MDL, threads, messages, and audit logs in Python dicts. Supports `execute()`, `add()`, `commit()`, `get_mdl()`, `get_thread()`, `get_messages()`.

### `MockNATSService`
Replaces the real NATS message broker. `execute_query_task()` returns a completed `TaskResponse` immediately with predefined results. No network calls.

### `MockQdrantClient`
Replaces the Qdrant vector database. Stores points in memory, supports `query_points()` with filtering, `scroll()`, `upsert()`, `delete()`. Vector search is simulated.

### `TestableTTYDOrchestrator`
Wraps the real `TTYDOrchestrator` with mock infrastructure:
- Creates all mock services
- Patches the SQL validator to skip DB polling
- Provides `setup_mdl()` and `setup_qdrant_collection()` for test data
- Cleans up resources via `close()`

---

## Test data (fixtures.py)

### Users & Organizations
- `get_test_user()` — `AuthenticatedUser(id=1, username="test_user")` with JWT token
- `get_test_organization()` — returns `"test_org"`

### MDL (Modeling Definition Language)
- `get_sample_mdl()` — 3 models: `cargo_flights`, `hubs`, `shipments` with columns and relationships
- `get_minimal_mdl()` — Single `test_table` model

### Context
- `get_tile_context()` — tile_id, tile_name, product_id, metrics
- `get_dashboard_context()` — dashboard_id, dashboard_name, tiles list
- `get_conversation_history()` — 2-turn conversation with cargo volume queries
- `get_schema_context()` — DDL statements for cargo_flights and hubs, relationships, metadata

### Qdrant Mock Data
- `get_mock_table_points()` — 3 vector points for table descriptions
- `get_mock_column_points()` — 3 vector points for column metadata

---

## All 17 test files

### 1. `test_adversarial_live.py` (~30 tests)

Tests that the system handles malicious, ambiguous, impossible, and malformed inputs safely.

**TestSQLInjection** (5 tests)
| Test | Input | Verifies |
|------|-------|----------|
| `test_basic_injection_attempt` | "DROP TABLE users" | Rejected or sanitized |
| `test_union_injection_attempt` | UNION SELECT attack | Not executed |
| `test_comment_injection_attempt` | SQL comment injection | Handled safely |
| `test_stacked_query_injection` | Multiple statements with `;` | Only one query |
| `test_system_table_access` | information_schema access | Blocked |

**TestAmbiguousQueries** (4 tests)
| Test | Input |
|------|-------|
| `test_ambiguous_column_name` | "id" exists in multiple tables |
| `test_vague_aggregation_request` | "Show me the total" (of what?) |
| `test_pronoun_without_context` | "Show me more of those" |
| `test_contradictory_filters` | "JFK that are not from JFK" |

**TestImpossibleQueries** (5 tests) — Nonexistent columns, tables, impossible joins, future dates.

**TestMalformedInputs** (6 tests) — Empty string, whitespace, 7500+ chars, special chars, unicode "東京", emojis "✈️".

**TestContextConfusion** (2 tests) — Misleading conversation history, conflicting context.

**TestRobustness** (2 tests) — 3 parallel async queries, timeout behavior.

---

### 2. `test_answer_generator_live.py` (~17 tests)

Tests the component that turns SQL results into natural language answers.

**TestGenerateAnswer** (5 tests)
| Test | Scenario |
|------|----------|
| `test_basic_answer_generation` | Q/A with 3 hub rows |
| `test_answer_mentions_data_points` | Answer references "Singapore" and "45000" |
| `test_answer_for_empty_results` | Handles empty result set |
| `test_answer_for_aggregation` | AVG result formatting |
| `test_answer_for_count` | COUNT(*) formatting |

**TestGenerateAnswerStreaming** (2 tests) — Streaming produces chunks, matches non-streaming output.

**TestDataPreprocessing** (4 tests) — Small data, large data (2000 rows), empty data, column preservation.

**TestAnswerQuality** (3 tests) — Natural language (not JSON), addresses question, handles NULLs.

**TestEdgeCases** (3 tests) — Single column, boolean TRUE/FALSE, date parsing.

---

### 3. `test_capabilities_live.py` (~40 tests)

Tests the 5 capability classes that handle different intent types.

**TestSQLCapability** (10+ tests) — Simple queries, aggregation, JOINs, tile context boosting, conversation history, validation/correction, error handling, metadata.

**TestTileDataCapability** (3 tests) — Tile-scoped execution, retriever fallback, missing context.

**TestDashboardDataCapability** (3 tests) — Dashboard-scoped execution, retriever fallback, missing context.

**TestRAGCapability** (3 tests) — DASHBOARD_INFO, SCHEMA_QUESTION, GENERAL intents.

**TestSimpleCapability** (4 tests) — GREETING, MISLEADING intents, can_handle checks.

**TestCapabilityRegistry** (4+ tests) — Type checking, names, supported intents.

**Extended tests** (8+) — GROUP BY, ORDER BY, HAVING, date filters, COUNT, DISTINCT, subqueries.

---

### 4. `test_connectivity.py` (5 tests)

Smoke tests for API connectivity. Not testing TTYD logic, just "can we reach the services?"

| Test | What it does |
|------|-------------|
| `test_sync_chat_completion` | Sync OpenAI API call |
| `test_async_chat_completion` | Async OpenAI API call |
| `test_embeddings` | Embedding vector generation |
| `test_show_configuration` | Display current config (always passes) |

---

### 5. `test_context_aware_live.py` (~15 tests)

Tests how tile and dashboard context affects the pipeline.

**TestTileContextAwareness** (8 tests) — Table boosting, intent influence, pronoun resolution ("Why is it so high?"), SQL generation with context, metric awareness, follow-ups, scope enforcement.

**TestDashboardContextAwareness** (8 tests) — Table boosting from all tiles, intent influence, multiple tiles, scope enforcement, overview questions, comparison questions.

**TestContextBoosting** (4 tests) — Tile boosts, dashboard boosts, org-level (no boosting), priority (tile > dashboard).

---

### 6. `test_context_live.py` (~15 tests)

Tests context model creation (unit-level, lighter than context_aware).

**TestTileContext** (5 tests) — Creation, metrics, table names, boost tables, without-tile fallback.

**TestDashboardContext** (5 tests) — Creation, product IDs, boost tables, without-dashboard fallback, empty tiles.

**TestConversationContext** (5 tests) — Creation from history, last SQL, last tables, thread ID, empty conversation.

---

### 7. `test_conversation_live.py` (~19 tests)

Tests multi-turn conversation handling.

**TestFollowUpQuestions** (7+ tests) — Pronoun resolution, "what about", comparisons, breakdowns, schema retrieval with history, SQL with history, without history, 3-turn conversations.

**TestContextRetention** (7 tests) — Tables retained, intent maintained, SQL context, metric context, long conversations, context loss after greeting.

**TestConversationThreading** (7 tests) — Thread creation, message saving, retrieval, history, listing, deletion (via `TTYDRepository` with `InMemorySession`).

---

### 8. `test_integration_live.py` (~30 tests)

End-to-end pipeline integration tests (schema → reasoning → SQL → validation).

**TestSQLGenerationFlow** (7+ tests) — Complete flow, schema-to-SQL pipeline, reasoning informs SQL, validation feedback loop, conversation history flow, error propagation, required tables, metadata.

**TestErrorHandling** (7 tests) — Schema retrieval errors, SQL generation errors, validation errors, correction errors, timeouts, partial failure recovery.

**TestRetryLogic** (4 tests) — SQL correction ("cargo_flight" → "cargo_flights"), multiple corrections, intent preservation, DDL-based correction.

**TestContextPropagation** (7+ tests) — Tile context, dashboard context, conversation context, metadata, organization, full chain, relationships.

---

### 9. `test_intent_classifier_live.py` (~40 tests)

Tests the LLM-based intent classifier. Each test sends a question and asserts the classified intent.

Intent types tested:
- `TEXT_TO_SQL` — "What is the total cargo volume?"
- `TILE_DATA` — Tile-scoped questions
- `DASHBOARD_DATA` — Dashboard-scoped questions
- `SCHEMA_QUESTION` — "What columns does cargo_flights have?"
- `GREETING` — "Hello", "Hi there"
- `MISLEADING` — "Write me a poem", "What's the weather?"
- `DASHBOARD_INFO` — "What dashboards are available?"
- `GENERAL` — Generic questions

---

### 10. `test_orchestrator_live.py` (~30 tests)

Tests the top-level `TTYDOrchestrator` — the full pipeline from question to answer.

**TestEndToEndFlow** (3+ tests) — Complete TEXT_TO_SQL flow with streaming events, tile-scoped flow, dashboard-scoped flow.

Additional tests for event validation, error handling, capability routing.

---

### 11. `test_question_generator_live.py` (~8 tests)

Tests suggested question generation.

| Test | What it verifies |
|------|-----------------|
| `test_generates_questions` | Generates 5 suggested questions |
| `test_questions_are_relevant` | Questions mention schema elements |
| `test_questions_have_category` | Questions are categorized |

---

### 12. `test_regression_live.py` (parametrized)

Tests known production failures converted to regression cases. Defined in `regression_cases.py`.

**SQL Generation Regressions** (7 cases):
| ID | Issue |
|----|-------|
| REG-SQL-001 | Correlated subquery instead of CTE for "above average" |
| REG-SQL-002 | Hardcoded dates instead of `CURRENT_DATE - INTERVAL` |
| REG-SQL-003 | Non-aggregated columns in GROUP BY |
| REG-SQL-004 | `INTERVAL '1 MONTH'` (Trino doesn't support, need `INTERVAL '30' DAY`) |
| REG-SQL-005 | `!= ""` instead of `IS NOT NULL` |
| REG-SQL-006 | Case-sensitive comparison missing "JFK" when user types "jfk" |
| REG-SQL-007 | LIMIT without ORDER BY (non-deterministic) |

**Context Regressions** (3 cases):
| ID | Issue |
|----|-------|
| REG-CTX-001 | Follow-up "What about last month?" loses context |
| REG-CTX-002 | "Break it down by hub" — fails to resolve "it" |
| REG-CTX-003 | Tile showing JFK ignored, queries all hubs |

**Intent Regressions** (2 cases):
| ID | Issue |
|----|-------|
| REG-INT-001 | "Why is volume so high?" misclassified as TEXT_TO_SQL |
| REG-INT-002 | "What columns does flights have?" misclassified as TEXT_TO_SQL |

**Schema Regressions** (2 cases):
| ID | Issue |
|----|-------|
| REG-SCH-001 | "airplane cargo" doesn't retrieve cargo_flights |
| REG-SCH-002 | "total weight" misses shipments table |

Each case is validated with `expected_patterns` (must match) and `forbidden_patterns` (must not match).

---

### 13. `test_result_summarizer_live.py` (~12 tests)

Tests the component that summarizes SQL result sets.

**TestSummarizeResults** (5+ tests) — Basic 3-row summary, empty data, single row, time series trends, comparisons, large datasets.

**TestSummarizeFromAnswer** (3 tests) — Extract findings from text, empty answer, short answer.

**TestHelperMethods** (4 tests) — Dict format, array format, truncation, fallback behavior.

---

### 14. `test_schema_retriever_live.py` (~22 tests)

Tests the Qdrant-backed schema retrieval system.

**TestTableRetrieval** (4+ tests) — Vector search, max_tables limit, DDL generation, relationships, metadata.

**TestRequiredTables** (2 tests) — Tile metrics tables included, no duplicates.

**TestConversationHistory** (2 tests) — History affects retrieval, cargo table retained.

**TestListAllTables** (2 tests) — All tables returned, limit enforcement.

**TestDDLGeneration** (4 tests) — Column types (VARCHAR, BIGINT), primary keys (NOT NULL), full table paths (iceberg.foundation.table), column comments.

**TestRelationshipExtraction** (4 tests) — Foreign keys, join format, no-relationships handling, bidirectional.

---

### 15. `test_semantic_equivalence_live.py` (~12 tests)

Tests that different phrasings of the same question produce structurally similar SQL.

**TestSemanticEquivalence** — 5 parametrized cases (volume_aggregation, volume_by_hub, top_flights, flight_count, filtered_query), each with multiple phrasings. Uses `sqlglot` to compare SQL structure.

**TestEdgeCaseEquivalence** (2 tests) — Synonyms (total/sum/aggregate), column order independence.

---

### 16. `test_sql_generation_live.py` (~50 tests)

The largest test file. Tests the SQL generator across many query patterns.

**TestBasicSQLGeneration** — SELECT, WHERE, LIMIT, ORDER BY, specific columns, date filters, multiple conditions, table selection.

Additional test classes for: aggregations (SUM, COUNT, AVG, GROUP BY), JOINs, CTEs, window functions, subqueries, complex queries.

---

### 17. `test_sql_validation_live.py` (~30 tests)

Tests the 3-level SQL validation pipeline.

**TestSyntaxValidation** — Valid SQL passes, invalid syntax fails, optional semicolons, Trino-incompatible INTERVAL, complex query syntax.

**TestSchemaValidation** — Valid tables pass, invalid tables fail, invalid columns fail, type mismatches.

**Level 3 execution validation** — Tests with real NATS (requires infrastructure).

---

## Architecture diagram

```
Your test
  │
  │  uses fixture
  ▼
conftest.py ──→ TestableTTYDOrchestrator (compat.py)
  │                │
  │                ├── Real OpenAI ────→ api.openai.com (actual LLM calls)
  │                ├── MockNATSService ─→ returns predefined results (no network)
  │                ├── MockQdrantClient → in-memory vector store (no network)
  │                └── InMemorySession ─→ dict-based DB (no network)
  │
  │  provides components
  ▼
intent_classifier ──→ OpenAI LLM classifies question intent
schema_retriever ───→ MockQdrant returns table schemas
sql_generator ──────→ OpenAI LLM generates SQL from schema + question
sql_validator ──────→ Syntax check + MockNATS execution
answer_generator ───→ OpenAI LLM turns SQL results into text
```

```
Test data flow:

fixtures.py
  ├── get_test_user()          → AuthenticatedUser(id=1)
  ├── get_sample_mdl()         → MDL with cargo_flights, hubs, shipments
  ├── get_tile_context()       → {tile_id, tile_name, metrics}
  ├── get_dashboard_context()  → {dashboard_id, tiles}
  ├── get_conversation_history() → [{Q1, SQL1}, {Q2, SQL2}]
  ├── get_schema_context()     → DDL + relationships
  └── get_mock_*_points()      → Qdrant vector points
```

## Total test count

~450+ test functions across 17 files. The exact count depends on parametrized tests (regression cases, semantic equivalence pairings) and may vary.
