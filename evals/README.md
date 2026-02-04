# TTYD Evaluation Framework

Live LLM evaluation tests for TTYD components, following the v1-spike evaluation pattern.

**Total Tests: 370+** | **Status: COMPLETE ✅**

## Overview

This evaluation framework provides **behavioral testing** with pytest assertions (not just LLM-as-judge scoring). It tests all TTYD components comprehensively across 3 layers plus advanced testing patterns:

| Category | Tests | Description |
|----------|-------|-------------|
| Layer 1 (Component) | 157 | Intent, Schema, SQL, Capabilities |
| Layer 2 (Integration) | 60 | Flows, Context, Conversation |
| Layer 3 (End-to-End) | 65 | Orchestrator, Streaming, Context-Aware |
| Connectivity | 4 | API health checks |
| Adversarial | 23 | Security, Edge Cases, Robustness |
| Regression | 16 | Known Production Issues |
| Semantic Equivalence | 8 | Phrasing Equivalence |
| Answer Quality | 40+ | Deterministic answer evaluation |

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
export DATABASE_URL='postgresql+asyncpg://dai_user:dai_password@localhost:5432/dashboards'
export MX_LOCAL_TRINO_ENABLED=true
export MX_LOCAL_TRINO_HOST=localhost
export MX_LOCAL_TRINO_PORT=8080
export MX_OPENAI_API_KEY='your-key'

# Check connectivity first
uv run pytest evals/test_connectivity.py -v

# Run all evals
uv run pytest evals/ -v
```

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

### Layer 1: Component Tests (157 tests)

| File | Tests | What it Tests |
|------|-------|---------------|
| `test_intent_classifier_live.py` | 50 | Intent classification for all types |
| `test_schema_retriever_live.py` | 20 | Vector search, table retrieval |
| `test_sql_generation_live.py` | 30 | SQL generation quality |
| `test_sql_validation_live.py` | 17 | 3-level SQL validation |
| `test_capabilities_live.py` | 40 | All capability execution |

### Layer 2: Integration Tests (60 tests)

| File | Tests | What it Tests |
|------|-------|---------------|
| `test_integration_live.py` | 25 | SQL generation pipeline |
| `test_context_live.py` | 15 | Context building |
| `test_conversation_live.py` | 20 | Multi-turn conversations |

### Layer 3: End-to-End Tests (65 tests)

| File | Tests | What it Tests |
|------|-------|---------------|
| `test_orchestrator_live.py` | 30 | Complete orchestrator flow |
| `test_streaming_live.py` | 15 | Streaming event behavior |
| `test_context_aware_live.py` | 20 | Tile/dashboard awareness |

### Advanced Testing Patterns (51 tests)

| File | Tests | What it Tests |
|------|-------|---------------|
| `test_connectivity.py` | 4 | API connectivity (run first!) |
| `test_adversarial_live.py` | 23 | SQL injection, edge cases, robustness |
| `test_regression_live.py` | 16 | Known production issues |
| `test_semantic_equivalence_live.py` | 8 | Phrasing → SQL equivalence |

### Answer Quality Tests (40+ tests)

| File | Tests | What it Tests |
|------|-------|---------------|
| `test_answer_quality_live.py` | 40+ | Deterministic answer validation |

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
| `perf_tracker.py` | Performance and cost tracking |
| `regression_cases.py` | Regression test case definitions |
| `answer_quality.py` | Deterministic answer quality checkers |
| `mock_foundation.py` | NATS → Trino query executor |
| `start_eval_infra.sh` | Start Docker infrastructure |
| `stop_eval_infra.sh` | Stop Docker infrastructure |

### Mock Infrastructure (`compat.py`)

- **`InMemorySession`** - Mock database session
- **`MockNATSService`** - Mock NATS with query results
- **`MockQdrantClient`** - Mock Qdrant with configurable points
- **`TestableTTYDOrchestrator`** - Wrapper with mocks + real OpenAI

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

### Answer Quality Checkers (`answer_quality.py`)

Deterministic (non-LLM) approaches to evaluate text answer quality:

| Checker | What it Tests | Reliability |
|---------|---------------|-------------|
| **FactualGroundingChecker** | Numbers in answer match SQL results | ⭐⭐⭐⭐⭐ |
| **EntityCoverageChecker** | Key entities from question/data appear | ⭐⭐⭐⭐ |
| **StructureChecker** | Length, punctuation, completeness | ⭐⭐⭐⭐⭐ |
| **TemplateChecker** | Answer matches expected pattern | ⭐⭐⭐⭐⭐ |
| **NLIEntailmentChecker** | Answer entailed by data (requires transformers) | ⭐⭐⭐⭐ |

#### Usage Example

```python
from evals.answer_quality import check_answer_quality, AnswerQualityChecker

# Quick check
report = check_answer_quality(
    question="What is the volume by hub?",
    answer="JFK has 5000 volume, LAX has 3500.",
    sql_results=[{"hub": "JFK", "volume": 5000}, {"hub": "LAX", "volume": 3500}],
)

if not report.overall_passed:
    print(f"Quality issues: {report.factual_grounding.issues}")
```

#### Answer Types for Template Matching

```python
from evals.answer_quality import AnswerType

# Auto-inferred from question:
AnswerType.AGGREGATION  # "total", "sum", "count" questions
AnswerType.COMPARISON   # "compare", "higher", "lower" questions
AnswerType.LISTING      # "list", "show all" questions
AnswerType.EXPLANATION  # "why", "explain" questions
AnswerType.ERROR        # Error/inability responses
```

#### Factual Grounding (Catches Hallucinations)

```python
# SQL returns: [{"hub": "JFK", "volume": 5000}]
# Answer: "JFK has 7500 volume" ❌ Hallucinated number!

from evals.answer_quality import FactualGroundingChecker

checker = FactualGroundingChecker(tolerance=0.01)  # 1% tolerance
result = checker.check(answer, sql_results)
assert result.passed, f"Ungrounded: {result.details['ungrounded']}"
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
| **Total** | | **~$10-12 per run** |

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
| Answer Quality | 40+ | - | ✅ Bonus |
| **Total** | **370+** | ~280 | **✅ Exceeded** |
