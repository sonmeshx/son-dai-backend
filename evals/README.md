# TTYD Evaluation Framework

Live LLM evaluation tests for TTYD components, following the v1-spike evaluation pattern.

**Total Tests: 334** | **Status: COMPLETE ✅**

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

## Quick Start

### Prerequisites

1. **Install Python 3.13+ and uv:**
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   cd dai-backend
   uv sync
   ```

2. **Set API key:**
   ```bash
   export OPENAI_API_KEY="your-key-here"
   # OR
   export MX_OPENAI_API_KEY="your-key-here"
   
   # For Azure OpenAI
   export MX_AZURE_OPENAI_ENDPOINT="https://your-endpoint.openai.azure.com"
   export MX_AZURE_OPENAI_DEPLOYMENT_NAME="gpt-4"
   export MX_AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME="text-embedding-3-large"
   export MX_OPENAI_API_KEY="your-azure-key"
   ```

See [SETUP.md](SETUP.md) for detailed setup and [ENV_SETUP.md](ENV_SETUP.md) for all environment variables.

### Run Tests

```bash
# Quick connectivity check (run first!)
uv run pytest evals/test_connectivity.py -v

# Run all eval tests
uv run pytest evals/ -v

# Run by layer
uv run pytest evals/test_intent_classifier_live.py -v    # Layer 1
uv run pytest evals/test_integration_live.py -v          # Layer 2
uv run pytest evals/test_orchestrator_live.py -v         # Layer 3

# Run advanced patterns
uv run pytest evals/test_adversarial_live.py -v
uv run pytest evals/test_regression_live.py -v
uv run pytest evals/test_semantic_equivalence_live.py -v

# Run benchmark
python evals/run_benchmark.py
python evals/run_benchmark.py --compare
python evals/run_benchmark.py --history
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

---

## Infrastructure

### Files

| File | Purpose |
|------|---------|
| `conftest.py` | Pytest configuration and fixtures |
| `compat.py` | Mock infrastructure (InMemorySession, MockNATS, etc.) |
| `fixtures.py` | Test data (users, MDL, contexts) |
| `artifacts.py` | Artifact generation and collection |
| `perf_tracker.py` | Performance and cost tracking |
| `regression_cases.py` | Regression test case definitions |
| `run_benchmark.py` | Benchmark runner with history |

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

---

## Benchmark Tracking

### Running Benchmarks

```bash
python evals/run_benchmark.py              # Run and save
python evals/run_benchmark.py --compare    # Compare with last run
python evals/run_benchmark.py --history    # Show history
```

### Output

Results saved to `benchmark_results/`:
- `history.json` - Pass rate history
- `run_<timestamp>.txt` - Detailed logs

### Performance Tracking

The `perf_tracker.py` tracks:
- Latency per test
- Token usage
- Estimated cost
- Warnings for tests exceeding thresholds

---

## Artifacts

Generated artifacts are saved to `generated_artifacts/`:

```
generated_artifacts/
├── sql_queries/    # Generated SQL
├── answers/        # Generated answers
├── reasoning/      # Reasoning steps
└── logs/           # Execution logs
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
