# TTYD Evaluation Framework

Live LLM evaluation tests for TTYD components, following the v1-spike evaluation pattern.

**Total Tests: 420** | **Status: COMPLETE ✅**

## Directory Structure

```
evals/
├── component_evals/       # Component-level tests (intent, SQL, schema, etc.)
│   ├── conftest.py
│   ├── compat.py
│   ├── fixtures.py
│   ├── regression_cases.py
│   └── test_*.py          # 420 tests across 17 files
│
├── answer_quality/        # Answer quality evaluation
│   ├── answer_quality.py  # Deterministic quality checkers
│   ├── data_loader.py     # Foundation data loading
│   ├── schema_provider.py # Schema metadata for Qdrant
│   ├── populate_qdrant.py # Qdrant population script
│   ├── metadata.parquet   # Foundation schema metadata
│   └── data/              # 66 parquet files (Foundation demo data)
│
├── mock_foundation.py     # NATS → Trino bridge (shared)
├── start_eval_infra.sh    # Start Docker infrastructure
├── stop_eval_infra.sh     # Stop Docker infrastructure
└── README.md
```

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
# Basic test schema (cargo_flights, hubs)
./evals/start_eval_infra.sh

# OR: Full Foundation demo data (55+ tables)
./evals/start_eval_infra.sh --foundation-data
```

### Step 3: Run Evals

```bash
export MX_OPENAI_API_KEY='your-key'

# Check connectivity first
uv run pytest evals/component_evals/test_connectivity.py -v

# Run component evals
uv run pytest evals/component_evals/ -v

# Run all evals
uv run pytest evals/ -v
```

**Note on NATS usage:**
- Most tests use **MockNATSService** (no infrastructure needed)
- Only **TestExecutionValidation** tests (4 tests in `test_sql_validation_live.py`) use real NATS

### Step 4: Stop Infrastructure

```bash
./evals/stop_eval_infra.sh
```

---

## Component Evals (`component_evals/`)

### Test Categories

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

## Answer Quality Evals (`answer_quality/`)

Systematic evaluation of TTYD answer quality using a groundtruth Q&A dataset.

### Groundtruth Dataset

The `groundtruth.json` contains 165 curated test cases:

| Category | Count | Description |
|----------|-------|-------------|
| Factual | 74 | Direct data queries |
| Analytical | 21 | Aggregations, comparisons |
| Clarification | 17 | Ambiguous questions (should ask for clarification) |
| Trap | 15 | Questions that should NOT be answered blindly |
| Recommendation | 12 | Requests for suggestions |
| Edge Case | 8 | Boundary conditions |
| Unknown | 8 | Out-of-scope questions |
| Multi-Context | 5 | Cross-dashboard queries |
| Correction | 5 | Error correction scenarios |

### Running Answer Quality Evaluation

```bash
# Start infrastructure with Foundation data
./evals/start_eval_infra.sh --foundation-data

# Test mode (uses expected values from groundtruth)
uv run python -m evals.answer_quality.eval_runner --limit 20

# Live mode (runs actual TTYD - requires infrastructure)
uv run python -m evals.answer_quality.eval_runner --live --limit 10

# Filter by category
uv run python -m evals.answer_quality.eval_runner --category Factual --sql-only

# Full evaluation with output
uv run python -m evals.answer_quality.eval_runner --live --output results.json
```

### Sample Output

```
======================================================================
ANSWER QUALITY EVALUATION REPORT
======================================================================
  Total Cases:    165
  Passed:         122 (73.9%)
  Overall Score:  65.1%
  SQL Score:      93.1%
  Answer Score:   46.4%

BY CATEGORY
----------------------------------------------------------------------
  Factual       | Overall: 63.6% | SQL: 89.1% | Answer: 38.0%
  Analytical    | Overall: 62.0% | SQL: 88.1% | Answer: 36.0%
  Clarification | Overall: 80.6% | SQL: 100%  | Answer: 80.6%
======================================================================
```

### Quality Checkers

| Checker | What it Measures |
|---------|-----------------|
| `FactualGroundingChecker` | Answer references actual data from SQL results |
| `EntityCoverageChecker` | All key entities from data appear in answer |
| `StructureChecker` | Answer follows expected structure (lists, tables) |
| `TemplateChecker` | Answer doesn't use generic placeholder patterns |
| `NLIEntailmentChecker` | Answer is logically consistent with data |

### Programmatic Usage

```python
from evals.answer_quality import check_answer_quality

report = check_answer_quality(
    question="What's the total volume?",
    sql_result={"rows": [{"total": 1000}], "columns": ["total"]},
    answer="The total volume is 1,000 units."
)
print(report.passed)  # True/False
print(report.score)   # 0.0-1.0
```

### Conversation Evaluation

Multi-turn conversation testing based on real user sessions:

```bash
# Test mode (validates scoring)
uv run python -m evals.answer_quality.conversation_eval

# Live mode (actual TTYD)
uv run python -m evals.answer_quality.conversation_eval --live

# Filter by issue type
uv run python -m evals.answer_quality.conversation_eval --issue-type hallucination
```

**Issue Types Tested:**

| Issue Type | Description |
|------------|-------------|
| `context_drift` | Answering from wrong data source |
| `correction_ignored` | Not acknowledging user corrections |
| `hallucination` | Claiming user said things they didn't |
| `cross_context` | Confusion when referencing other dashboards |
| `bad_recommendation` | Suggesting unanswerable questions |
| `context_retention` | Forgetting previous conversation turns |
| `tone` | Unprofessional language |

### Scope Evaluation

Tests TTYD's compliance with TTYDScope boundaries:

```bash
# Test all scopes
uv run python -m evals.answer_quality.scope_eval

# Filter by scope type
uv run python -m evals.answer_quality.scope_eval --scope TILE
uv run python -m evals.answer_quality.scope_eval --scope DASHBOARD

# Live mode
uv run python -m evals.answer_quality.scope_eval --live
```

**Scope Types Tested:**

| Scope | What It Tests |
|-------|---------------|
| `TILE` | Only uses tile's specific product, refuses out-of-tile requests |
| `DASHBOARD` | Uses any product from dashboard tiles, refuses out-of-dashboard |
| `ORGANIZATION` | Can access all org products, cross-dashboard analysis |
| `DEFAULT` | When no scope specified, defaults to organization |

**Test Cases:**
- Staying within scope boundaries
- Rejecting out-of-scope requests
- Scope escalation requests
- Implicit scope from conversation
- Ambiguous terms resolving within scope

### Foundation Data

The `answer_quality/` folder contains Foundation demo data for realistic testing:

- **66 parquet files** - Aviation, cargo, logistics data
- **metadata.parquet** - Schema descriptions, profiling info
- **55+ tables** - Ready to load into Trino

---

## SQL Validation (All 3 Levels)

| Level | Method | What it Validates |
|-------|--------|-------------------|
| 1 | sqlglot | SQL syntax (Trino dialect) |
| 2 | Local Trino | Tables, columns, schema exist |
| 3 | Mock Foundation → NATS → Trino | Actual query execution |

---

## Infrastructure

### Docker Services

| Service | Port | Purpose |
|---------|------|---------|
| PostgreSQL | 5432 | Task registry (query status tracking) |
| NATS | 4222 | Message broker for query requests |
| Trino | 8080 | SQL query engine |
| Qdrant | 6333 | Vector database for schema search |

### Scripts

| Script | Purpose |
|--------|---------|
| `start_eval_infra.sh` | Start all Docker services + Mock Foundation |
| `stop_eval_infra.sh` | Stop all Docker services |
| `mock_foundation.py` | NATS → Trino query executor |

### Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Eval Tests                               │
│   ┌─────────────────────┐    ┌───────────────────────────────┐  │
│   │   component_evals/  │    │      answer_quality/          │  │
│   │   420 tests         │    │   Quality checkers + data     │  │
│   └─────────────────────┘    └───────────────────────────────┘  │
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

### Test Infrastructure Files

| File | Location | Purpose |
|------|----------|---------|
| `conftest.py` | `component_evals/` | Pytest configuration and fixtures |
| `compat.py` | `component_evals/` | Mock infrastructure (InMemorySession, MockNATS) |
| `fixtures.py` | `component_evals/` | Test data (users, MDL, contexts) |
| `regression_cases.py` | `component_evals/` | Regression test case definitions |

---

## Run Specific Tests

```bash
# By layer
uv run pytest evals/component_evals/test_intent_classifier_live.py -v    # Layer 1
uv run pytest evals/component_evals/test_integration_live.py -v          # Layer 2
uv run pytest evals/component_evals/test_orchestrator_live.py -v         # Layer 3

# Advanced patterns
uv run pytest evals/component_evals/test_adversarial_live.py -v
uv run pytest evals/component_evals/test_regression_live.py -v
uv run pytest evals/component_evals/test_semantic_equivalence_live.py -v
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

## Troubleshooting

### Port 5432 already in use
```bash
docker ps | grep postgres
docker stop <container_name>
./evals/start_eval_infra.sh
```

### Mock Foundation not receiving queries
```bash
curl http://localhost:8222/healthz
tail -f /tmp/mock_foundation.log
```

### Trino tables not found
```bash
curl http://localhost:8080/v1/info
# Restart infrastructure to recreate tables
./evals/stop_eval_infra.sh
./evals/start_eval_infra.sh
```

---

## Status

**Framework: COMPLETE ✅**

| Category | Tests | Status |
|----------|-------|--------|
| Layer 1 (Component) | 242 | ✅ |
| Layer 2 (Integration) | 60 | ✅ |
| Layer 3 (End-to-End) | 59 | ✅ |
| Advanced Patterns | 59 | ✅ |
| **Total** | **420** | ✅ |
