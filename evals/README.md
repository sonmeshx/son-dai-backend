# TTYD Evaluation Framework

Live LLM evaluation tests for TTYD components, following the v1-spike evaluation pattern.

**Total Tests: 420** | **Status: COMPLETE ✅**

## Overview

This evaluation framework provides **behavioral testing** with pytest assertions (not just LLM-as-judge scoring). It tests all TTYD components comprehensively across 3 layers plus advanced testing patterns:

| Category | Tests | Description |
|----------|-------|-------------|
| Layer 1 (Component) | 242 | Intent, Schema, SQL, Capabilities, Services |
| Layer 2 (Integration) | 60 | Flows, Context, Conversation |
| Layer 3 (End-to-End) | 59 | Orchestrator, Context-Aware |
| Connectivity | 4 | API health checks |
| Adversarial | 23 | Security, Edge Cases, Robustness |
| Regression | 18 | Known Production Issues |
| Semantic Equivalence | 6 | Phrasing Equivalence |
| Stability | 17 | Intent & SQL generation consistency |

## Quick Start

### Prerequisites

1. **Docker** - Required for infrastructure services
2. **Python 3.13+ and uv** - For running tests
3. **OpenAI API Key** - For LLM calls

### Step 1: Install Dependencies

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
cd dai-backend
uv sync
```

### Step 2: Start Infrastructure

```bash
# Terminal 1: Start Docker services (PostgreSQL, NATS, Trino, Qdrant)
./evals/start_eval_infra.sh
```

### Step 3: Start Mock Foundation

```bash
# Terminal 2: Start NATS → Trino bridge
uv run python -m evals.mock_foundation
```

### Step 4: Run Evals

```bash
# Terminal 3: Run tests
export MX_OPENAI_API_KEY='your-key'  # Required for all LLM tests

# Optional: For execution validation tests (TestExecutionValidation only)
export DATABASE_URL='postgresql+asyncpg://dai_user:dai_password@localhost:5432/dashboards'
export NATS_URL='nats://localhost:4222'
export MX_LOCAL_TRINO_ENABLED=true
export MX_LOCAL_TRINO_HOST=localhost
export MX_LOCAL_TRINO_PORT=8080

# Check connectivity first
uv run pytest evals/test_connectivity.py -v

# Run all evals
uv run pytest evals/ -v
```

**Note on NATS usage:**
- Most tests use **MockNATSService** (no infrastructure needed) - they mock SQL execution validation
- Only **TestExecutionValidation** tests (4 tests in `test_sql_validation_live.py`) use real NATS
- MockNATSService returns success immediately, avoiding event loop/database issues in tests

### Step 5: Stop Infrastructure

```bash
./evals/stop_eval_infra.sh
```

### SQL Validation (All 3 Levels)

| Level | Method | What it Validates |
|-------|--------|-------------------|
| 1 | sqlglot | SQL syntax (Trino dialect) |
| 2 | Local Trino | Tables, columns, schema exist |
| 3 | Mock Foundation → NATS → Trino | Actual query execution |

### API Key Options

```bash
# Direct OpenAI
export MX_OPENAI_API_KEY="sk-..."

# Azure OpenAI
export MX_AZURE_OPENAI_ENDPOINT="https://your-endpoint.openai.azure.com"
export MX_AZURE_OPENAI_API_VERSION="your-api-version"
export MX_AZURE_OPENAI_DEPLOYMENT_NAME="your-deployment-name"
export MX_AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME="your-embedding-deployment-name"
export MX_OPENAI_API_KEY="your-azure-key"
```

### Run Specific Tests

```bash
# Run by layer
uv run pytest evals/test_intent_classifier_live.py -v    # Layer 1
uv run pytest evals/test_integration_live.py -v          # Layer 2
uv run pytest evals/test_orchestrator_live.py -v         # Layer 3

# Run advanced patterns
uv run pytest evals/test_adversarial_live.py -v
uv run pytest evals/test_regression_live.py -v
uv run pytest evals/test_semantic_equivalence_live.py -v
```

---

## Test Files

### Layer 1: Component Tests (242 tests)

| File | Tests | What it Tests |
|------|-------|---------------|
| `test_intent_classifier_live.py` | 74 | Intent classification for all 9 types + stability |
| `test_schema_retriever_live.py` | 20 | Vector search, table retrieval |
| `test_sql_generation_live.py` | 45 | SQL generation + structural assertions + safety |
| `test_sql_validation_live.py` | 17 | 3-level SQL validation |
| `test_capabilities_live.py` | 42 | All capability execution |
| `test_result_summarizer_live.py` | 14 | Result summarization for context |
| `test_answer_generator_live.py` | 17 | Natural language answer generation |
| `test_question_generator_live.py` | 13 | Suggested question generation |

### Layer 2: Integration Tests (60 tests)

| File | Tests | What it Tests |
|------|-------|---------------|
| `test_integration_live.py` | 25 | SQL generation pipeline |
| `test_context_live.py` | 15 | Context building |
| `test_conversation_live.py` | 20 | Multi-turn conversations |

### Layer 3: End-to-End Tests (59 tests)

| File | Tests | What it Tests |
|------|-------|---------------|
| `test_orchestrator_live.py` | 39 | Complete orchestrator flow + streaming events |
| `test_context_aware_live.py` | 20 | Tile/dashboard awareness |

### Advanced Testing Patterns (40 tests)

| File | Tests | What it Tests |
|------|-------|---------------|
| `test_connectivity.py` | 4 | API connectivity (run first!) |
| `test_adversarial_live.py` | 23 | SQL injection, edge cases, robustness |
| `test_regression_live.py` | 7 | Known production issues |
| `test_semantic_equivalence_live.py` | 6 | Phrasing → SQL equivalence |


---

## Infrastructure

### Docker Services

The full eval infrastructure runs via Docker Compose:

| Service | Port | Purpose |
|---------|------|---------|
| PostgreSQL | 5432 | Task registry (query status tracking) |
| NATS | 4222 | Message broker for query requests |
| Trino | 8080 | SQL query engine |
| Qdrant | 6333 | Vector database for schema search |

### Scripts

| Script | Purpose |
|--------|---------|
| `start_eval_infra.sh` | Start all Docker services |
| `stop_eval_infra.sh` | Stop all Docker services |
| `mock_foundation.py` | NATS → Trino bridge (runs separately) |

### Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Eval Tests                               │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                    SQL Validator (3 Levels)                      │
├─────────────────────────────────────────────────────────────────┤
│ Level 1: sqlglot        → Syntax check (no infra)               │
│ Level 2: LocalTrino     → Schema validation (Trino Docker)       │
│ Level 3: Mock Foundation → Execution (NATS→Trino→Results)        │
└─────────────────────────────────────────────────────────────────┘
                                │
         ┌──────────────────────┼──────────────────────┐
         ▼                      ▼                      ▼
    ┌─────────┐           ┌─────────┐           ┌─────────────┐
    │  NATS   │ ───────── │ Mock    │ ───────── │   Trino     │
    │ :4222   │  requests │Foundation│  queries  │   :8080     │
    └─────────┘           └─────────┘           └─────────────┘
                                │
                                ▼
                         ┌─────────────┐
                         │ PostgreSQL  │ (task status)
                         │   :5432     │
                         └─────────────┘
```

### Mock Foundation (`mock_foundation.py`)

The Mock Foundation bridges NATS and Trino:

1. Listens to `foundation.events.data_product.query.*` on NATS
2. Executes SQL against Trino
3. Publishes results back via NATS
4. Creates test tables (`cargo_flights`, `hubs`) in Trino's memory catalog

### Files

| File | Purpose |
|------|---------|
| `conftest.py` | Pytest configuration and fixtures |
| `compat.py` | Mock infrastructure (InMemorySession, MockNATS, etc.) |
| `fixtures.py` | Test data (users, MDL, contexts) |
| `regression_cases.py` | Regression test case definitions |
| `mock_foundation.py` | NATS → Trino query executor |
| `start_eval_infra.sh` | Start Docker infrastructure |
| `stop_eval_infra.sh` | Stop Docker infrastructure |

### Test Infrastructure (`compat.py`)

- **`InMemorySession`** - Mock database session for MDL/threads
- **`MockQdrantClient`** - Mock Qdrant with configurable points
- **`TestableTTYDOrchestrator`** - Wrapper with real OpenAI + real NATS + mock Qdrant

**Note:** Tests use real `NATSService` for SQL execution validation. Infrastructure must be running.

### Test Fixtures (`fixtures.py`)

- `get_test_user()` - AuthenticatedUser
- `get_test_organization()` - Organization name
- `get_sample_mdl()` - MDL with tables
- `get_tile_context()` - Tile context
- `get_dashboard_context()` - Dashboard context
- `get_conversation_history()` - Conversation turns
- `get_mock_table_points()` - Qdrant points

---

## Advanced Testing Patterns

### Adversarial Tests (`test_adversarial_live.py`)

Tests for security and edge cases:

| Class | Tests | What it Tests |
|-------|-------|---------------|
| `TestSQLInjection` | 5 | SQL injection resistance |
| `TestAmbiguousQueries` | 4 | Vague/ambiguous input handling |
| `TestImpossibleQueries` | 4 | Non-existent data requests |
| `TestMalformedInputs` | 6 | Empty, unicode, emoji, long inputs |
| `TestContextConfusion` | 2 | Misleading context |
| `TestRobustness` | 2 | Rapid queries, timeouts |

### Regression Tests (`test_regression_live.py`)

Tests for known production issues:

```python
# Add new regression cases in regression_cases.py:
RegressionCase(
    id="REG-SQL-XXX",
    description="Brief description",
    question="The user's question",
    failure_description="What went wrong",
    expected_patterns=[r"pattern.*to.*match"],
    forbidden_patterns=[r"pattern.*to.*avoid"],
    severity="high",  # critical, high, medium, low
)
```

### Semantic Equivalence Tests (`test_semantic_equivalence_live.py`)

Tests that different phrasings produce equivalent SQL:

```python
# Different phrasings should produce similar structure:
"What's the total volume per hub?"
"Show me volume by hub"
"Hub-wise volume totals"
→ All should have GROUP BY and SUM
```

---

## Cost Estimation

| Test File | Model | Cost per Run |
|-----------|-------|--------------|
| `test_connectivity.py` | GPT-4 | ~$0.01 |
| `test_intent_classifier_live.py` | GPT-4 | ~$0.50 |
| `test_schema_retriever_live.py` | Embeddings | ~$0.10 |
| `test_sql_generation_live.py` | GPT-4 | ~$1.50 |
| `test_sql_validation_live.py` | GPT-4 | ~$0.30 |
| `test_capabilities_live.py` | GPT-4 | ~$2.00 |
| `test_integration_live.py` | GPT-4 | ~$1.00 |
| `test_orchestrator_live.py` | GPT-4 | ~$2.50 |
| `test_adversarial_live.py` | GPT-4 | ~$1.00 |
| `test_regression_live.py` | GPT-4 | ~$0.50 |
| `test_semantic_equivalence_live.py` | GPT-4 | ~$0.50 |
| `test_result_summarizer_live.py` | GPT-4 | ~$0.30 |
| `test_answer_generator_live.py` | GPT-4 | ~$0.50 |
| `test_question_generator_live.py` | GPT-4 | ~$0.40 |
| **Total** | | **~$11-14 per run** |

---

## Pass Rate Targets

| Pass Rate | Status |
|-----------|--------|
| > 95% | Excellent |
| 85-95% | Good |
| 70-85% | Needs attention |
| < 70% | Critical issues |

---

## Common Failure Patterns

1. **Intent misclassification** - LLM classifies differently than expected
   - May indicate prompt tuning needed
   - Check if test expectations are too strict

2. **Schema retrieval misses** - Vector search doesn't find relevant tables
   - Check Qdrant collection setup
   - Verify embeddings quality

3. **SQL generation errors** - Syntax or logic errors
   - Check prompts and model
   - Review validation logs

4. **Azure authentication (401)** - Tests skip with auth error
   - Verify all Azure env vars are set
   - Check API key validity

5. **PostgreSQL connection error** - Task registry unavailable
   - Run `./evals/start_eval_infra.sh`
   - Check port 5432 isn't already in use

6. **NATS connection error** - Message broker unavailable
   - Run `./evals/start_eval_infra.sh`
   - Start Mock Foundation: `uv run python -m evals.mock_foundation`

---

## Troubleshooting Infrastructure

### Port 5432 already in use
```bash
# Check what's using it
docker ps | grep postgres

# Stop conflicting container
docker stop <container_name>

# Restart infrastructure
./evals/start_eval_infra.sh
```

### Mock Foundation not receiving queries
```bash
# Check NATS is running
curl http://localhost:8222/healthz

# Check Mock Foundation logs
uv run python -m evals.mock_foundation
# Look for "Subscribed to foundation.events.data_product.query.>"
```

### Trino tables not found
```bash
# Verify Trino is running
curl http://localhost:8080/v1/info

# Check tables exist (Mock Foundation creates them on startup)
# Restart Mock Foundation to recreate tables
```

### Tests hanging on task polling
- Ensure Mock Foundation is running
- Check DATABASE_URL is set correctly
- Verify PostgreSQL is accessible on port 5432

---

## Adding New Tests

1. Add tests to the appropriate file
2. Use existing fixtures (`intent_classifier`, `sql_generator`, etc.)
3. Follow naming: `test_<scenario>_<expected_outcome>`
4. For regression tests, add cases to `regression_cases.py`

### Example Test

```python
class TestNewFeature:
    """Tests for new feature."""
    
    @pytest.mark.asyncio
    async def test_scenario(self, fixture_name):
        """Description of what this test validates."""
        result = await fixture_name.method(param="value")
        assert result.field == expected_value
```

---

## Comparison with Unit Tests

| Aspect | Unit Tests (`test/`) | Eval Tests (`evals/`) |
|--------|----------------------|----------------------|
| API Calls | Mocked | Real |
| Speed | Fast (~ms) | Slow (~1-5s) |
| Cost | Free | ~$0.01-0.05/test |
| Purpose | Logic correctness | LLM behavior quality |
| CI/CD | Run always | Run on demand |

---

## Documentation

| File | Description |
|------|-------------|
| `README.md` | This file - main documentation |
| `SETUP.md` | Detailed setup instructions |
| `ENV_SETUP.md` | Environment variable reference |
| `SQL_TESTING_APPROACH.md` | SQL validation methodology |
| `docs/TTYD_EVALUATION_FRAMEWORK_DESIGN.md` | Original design document |

---

## Status

**Framework: COMPLETE ✅**

| Category | Tests | Target | Status |
|----------|-------|--------|--------|
| Layer 1 (Component) | 157 | ~155 | ✅ Met |
| Layer 2 (Integration) | 60 | ~60 | ✅ Met |
| Layer 3 (End-to-End) | 65 | ~65 | ✅ Met |
| Advanced Patterns | 52 | - | ✅ Bonus |
| **Total** | **334** | ~280 | **✅ Exceeded** |

### Experimental (Not Run by Default)

The following are in `evals/experimental/` and not included in the main test suite:

| File | Description |
|------|-------------|
| `answer_quality.py` | Deterministic answer quality checkers |
| `test_answer_quality_live.py` | Tests for answer quality checkers |
