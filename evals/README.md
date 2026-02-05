# TTYD Evaluation Framework

Live LLM evaluation tests for TTYD components, following the v1-spike evaluation pattern.

**Component Tests: 420** | **Checker Tests: 63** | **Groundtruth Cases: 252** | **Status: COMPLETE ✅**

## Directory Structure

```
evals/
├── ui/                        # Chainlit conversational UI
│   ├── app.py                # Main Chainlit application
│   ├── chainlit.md           # Welcome page content
│   ├── .chainlit/config.toml # Theme & UI configuration
│   └── public/               # Static assets
│       ├── hero.svg          # Hero image with branding
│       ├── logo.svg          # Logo for header
│       ├── favicon.svg       # Browser tab icon
│       └── styles.css        # Custom dashboards.ai theme
│
├── component_evals/           # Component-level tests (intent, SQL, schema, etc.)
│   ├── conftest.py           # Pytest configuration & fixtures
│   ├── compat.py             # Mock infrastructure (InMemorySession, MockNATS)
│   ├── fixtures.py           # Test data (users, MDL, contexts)
│   ├── regression_cases.py   # Regression test case definitions
│   └── test_*.py             # 420 tests across 17 files
│
├── answer_quality/            # Answer quality evaluation
│   ├── answer_quality.py     # 8 deterministic quality checkers
│   ├── checker_config.yaml   # Configurable weights and settings
│   ├── test_checkers.py      # 63 unit + performance tests
│   ├── groundtruth.json      # 228 Q&A test cases (11 intent types)
│   ├── conversation_groundtruth.json  # 12 multi-turn conversation cases
│   ├── scope_groundtruth.json         # 12 scope boundary cases
│   ├── eval_runner.py        # Single-turn Q&A evaluation
│   ├── conversation_eval.py  # Multi-turn conversation evaluation
│   ├── scope_eval.py         # Scope boundary evaluation
│   ├── ttyd_runner.py        # TTYD integration runners
│   ├── data_loader.py        # Foundation data loading to Trino
│   ├── schema_provider.py    # Schema metadata for Qdrant
│   ├── populate_qdrant.py    # Qdrant population script
│   ├── metadata.parquet      # Foundation schema metadata
│   └── data/                 # 66 parquet files (Foundation demo data)
│
├── mock_foundation.py         # NATS → Trino bridge (shared)
├── start_eval_infra.sh        # Start Docker infrastructure
├── stop_eval_infra.sh         # Stop Docker infrastructure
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

# Run checker unit tests (no API key needed)
uv run pytest evals/answer_quality/test_checkers.py -v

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

## Conversational UI (`ui/`)

A Chainlit-based conversational interface for running and debugging evaluations.
Features a dashboards.ai-inspired dark theme with custom branding.

### Running the UI

```bash
# Option 1: Run from ui/ directory (recommended - uses custom theme/config)
cd evals/ui && chainlit run app.py --port 8000

# Option 2: Run from project root
cd dai-backend && uv run chainlit run evals/ui/app.py --port 8000
```

### Features

| Feature | Description |
|---------|-------------|
| **Run Evals** | Run answer quality or component evals via chat or buttons |
| **Live Streaming** | See test output in real-time as tests execute |
| **Infrastructure Status** | Check if Docker services are running |
| **Start/Stop Infra** | Launch or stop Docker services from the UI |
| **Mock Foundation Logs** | View query execution logs for debugging |
| **Results Export** | Download evaluation results as JSON |

### Sample Conversation

```
You: Run answer quality evals
Bot: 🎯 Starting Answer Quality Evaluation...
     [Progress bar showing 180/228 cases]
     
     Results Summary:
     | Metric | Value |
     | Pass Rate | 76.8% |
     | Overall Score | 71.3% |
     
     [Show Failures] [Export Results]

You: Show mock foundation logs
Bot: 📋 Mock Foundation Logs (last 50 lines)
     ```
     2024-02-05 22:30:15 INFO Received query...
     2024-02-05 22:30:16 INFO Executed: 1 row
     ```
     [Refresh] [Clear Logs]
```

### Natural Language Commands

- "Run answer quality evals" / "Run Q&A evaluation"
- "Run component evals" / "Run all tests"
- "Run intent classifier tests" / "Run SQL generation"
- "Check infrastructure" / "Start infrastructure"
- "Show mock foundation logs"
- "Show failures" / "Export results"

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

Systematic evaluation of TTYD answer quality using deterministic checkers and a curated groundtruth dataset.

### Answer Quality Checkers (8 checkers, 63 tests)

| Checker | Weight | What it Measures |
|---------|--------|------------------|
| `FactualGroundingChecker` | 30% | Numbers in answer match SQL results |
| `EntityCoverageChecker` | 15% | Key entities from data appear in answer |
| `StructureChecker` | 15% | Length, format, punctuation, no echo |
| `TemplateChecker` | 10% | Answer matches expected patterns |
| `ToneChecker` | 10% | Professional language, no casual/emojis |
| `JargonChecker` | 10% | No SQL/database technical terms |
| `CompletenessChecker` | 5% | Addresses all parts of multi-part questions |
| `HallucinationChecker` | 5% | No unsupported claims or comparisons |

**Configuration**: Weights and settings are stored in `checker_config.yaml` for easy tuning.

### Running Checker Tests

```bash
# Run all 63 checker tests (no API key needed)
uv run pytest evals/answer_quality/test_checkers.py -v

# Run with performance output
uv run pytest evals/answer_quality/test_checkers.py -v -s
```

### Programmatic Usage

```python
from evals.answer_quality import AnswerQualityChecker, check_answer_quality

# Quick check
report = check_answer_quality(
    question="What's the total volume?",
    answer="The total volume is 1,234 units.",
    sql_results=[{"total": 1234}]
)
print(f"Score: {report.overall_score:.1%}")
print(f"Passed: {report.overall_passed}")

# Full checker with all 8 checks
checker = AnswerQualityChecker(enable_all_checks=True)
report = checker.check(question, answer, sql_results)
```

### Groundtruth Dataset (228 cases)

| Intent Type | Cases | Description |
|-------------|-------|-------------|
| TEXT_TO_SQL | 145 | SQL generation queries |
| CLARIFY | 45 | Ambiguous queries needing clarification |
| TILE_DATA | 6 | "Summarize this tile", "What's the value?" |
| DASHBOARD_DATA | 6 | "Summarize this dashboard" |
| ERROR_CORRECTION | 5 | Error handling cases |
| MISLEADING_QUERY | 5 | DELETE/UPDATE attempts, prompt injection |
| SCHEMA_QUESTION | 4 | "What tables can I query?" |
| DASHBOARD_INFO | 3 | "What dashboards are available?" |
| CONTEXT_EXPLANATION | 3 | "Explain what I'm looking at" |
| GENERAL | 3 | "What can you help me with?" |
| GREETING | 3 | "Hello", "Hi there" |

### Running Q&A Evaluation

```bash
# Start infrastructure with Foundation data
./evals/start_eval_infra.sh --foundation-data

# Test mode (uses expected values from groundtruth)
uv run python -m evals.answer_quality.eval_runner --limit 20

# Live mode (runs actual TTYD - requires infrastructure)
uv run python -m evals.answer_quality.eval_runner --live --limit 10

# Filter by category or intent
uv run python -m evals.answer_quality.eval_runner --category Factual --sql-only
uv run python -m evals.answer_quality.eval_runner --intent-type CLARIFY

# Full evaluation with output
uv run python -m evals.answer_quality.eval_runner --live --output results.json
```

### Sample Output

```
======================================================================
ANSWER QUALITY EVALUATION REPORT
======================================================================
  Total Cases:    228
  Passed:         175 (76.8%)
  Overall Score:  71.3%
  SQL Score:      91.2%
  Answer Score:   58.4%

BY CATEGORY
----------------------------------------------------------------------
  Factual       | Overall: 68.6% | SQL: 89.1% | Answer: 48.0%
  Analytical    | Overall: 65.0% | SQL: 88.1% | Answer: 42.0%
  Clarification | Overall: 82.6% | SQL: 100%  | Answer: 82.6%
  Intent        | Overall: 78.5% | SQL: N/A   | Answer: 78.5%
======================================================================
```

### Conversation Evaluation (12 cases)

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

### Scope Evaluation (12 cases)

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
│   │   420 tests         │    │   8 checkers, 252 cases       │  │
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

# Answer quality checkers (no API key needed)
uv run pytest evals/answer_quality/test_checkers.py -v
uv run pytest evals/answer_quality/test_checkers.py::TestCheckerPerformance -v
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

### Import errors with qdrant_client
```bash
# Install missing dependency
uv pip install qdrant-client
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
| **Component Total** | **420** | ✅ |
| Answer Quality Checkers | 63 | ✅ |
| Q&A Groundtruth | 228 | ✅ |
| Conversation Cases | 12 | ✅ |
| Scope Cases | 12 | ✅ |
| **Overall Total** | **735** | ✅ |
