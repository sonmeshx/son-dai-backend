# Evaluation Framework Analysis

Comparative analysis of two evaluation implementations: `ttyd-eval` and `v1-spike/evals`.

---

## 1. TTYD-Eval (`/home/fernando/ttyd-eval`)

### Purpose
A **domain-specific evaluation framework** for "Talk-to-Your-Data" (TTYD) services. It evaluates the quality of natural language to SQL/answer generation systems.

### Architecture

```
┌─────────────────┐     ┌────────────────┐     ┌─────────────────┐
│    Dataset      │────▶│  TTYD Provider │────▶│   LLM Judges    │
│   (MLflow)      │     │  (WrenAI/DAI)  │     │  (MLflow GenAI) │
└─────────────────┘     └────────────────┘     └─────────────────┘
                               │
                               ▼
                        ┌────────────┐
                        │  DiskCache │
                        │  (.cache/) │
                        └────────────┘
```

### Directory Structure

```
ttyd-eval/
├── config.yaml              # Experiment configurations
├── eval.py                  # Main evaluation script
├── requirements.txt         # Dependencies
├── start_mlflow.sh          # MLflow server startup
├── data/                    # Datasets
│   ├── aviation-cargo-tile-qa.json   # 28 tile-context questions
│   ├── cargo-flight-synthetic-qa.json # 25 synthetic questions
│   ├── cargo-flight-tile-qa.json      # Tile-specific questions
│   ├── regression.json               # Regression test set
│   └── test-qa.json                  # Quick test dataset
├── notebooks/
│   └── test_api.ipynb       # API testing notebook
└── ttyd_eval/               # Core module
    ├── providers.py         # TTYD provider implementations
    └── scorers.py           # LLM-based quality judges
```

### Key Components

| Component | File | Purpose |
|-----------|------|---------|
| **Main Entry** | `eval.py` | Orchestrates evaluation pipeline with caching |
| **Providers** | `ttyd_eval/providers.py` | Abstract interface for TTYD backends (WrenAI, DAI) |
| **Scorers** | `ttyd_eval/scorers.py` | LLM-based quality judges (4 scorers) |
| **Config** | `config.yaml` | MLflow servers, providers, experiments |

### Provider Abstraction

```python
class TTYDProvider(ABC):
    async def ask(self, records: list) -> list[TTYD_QnA]:
        """
        Ask questions from records.
        Records contain inputs['question'] and optional tags (dashboard_id, tile_id).
        Returns: list of TTYD_QnA(question, sql, summary)
        """
```

Two implementations:

| Provider | API Style | Context Support |
|----------|-----------|-----------------|
| **WrenAI** | Polling (ask → SQL → summary) | Conversation history |
| **DaiTTYD** | SSE streaming | Dashboard ID, Tile ID, Thread ID |

**DaiTTYD Context Passing:**
```python
payload = {
    "question": question,
    "thread_id": thread_id,
    "dashboard_id": int(dashboard_id) if dashboard_id else None,
    "tile_id": int(tile_id) if tile_id else None,
}
```

### Evaluation Flow

```python
# 1. Load configuration and MLflow experiment
config, experiment_config, mlflow_client, mlflow_experiment = get_experiment_configs()

# 2. Load/create dataset in MLflow
dataset = open_dataset(mlflow_client, mlflow_experiment, experiment_config)

# 3. Generate answers with caching
async with create_provider(provider_config) as ttyd:
    evaluate_data = await generate_answers(dataset, ttyd)

# 4. Score with LLM judges
scorers = get_scorers(experiment_config)
mlflow.genai.evaluate(data=evaluate_data, scorers=scorers)
```

### Caching System

Answers are cached to avoid redundant API calls:

```python
import diskcache
cache = diskcache.Cache(".cache")

def get_cache_key(records, ttyd):
    """Hash of provider type + questions + context tags"""
    session_data = {
        "provider": type(ttyd).__name__,
        "records": [
            {
                "question": record.inputs.get("question", ""),
                "tags": {k: v for k, v in (record.tags or {}).items() 
                        if k in ["dashboard_id", "tile_id", "session_id"]}
            }
            for record in records
        ]
    }
    return hashlib.sha256(json.dumps(session_data, sort_keys=True).encode()).hexdigest()
```

### Scorers (LLM Judges)

| Scorer | What it Evaluates | Output |
|--------|-------------------|--------|
| **SummaryGuidelines("concise")** | Answer conciseness | YES/NO |
| **SummaryGuidelines("factual")** | Factual accuracy and reasoning | YES/NO |
| **SummaryEquivalence** | Semantic match to expected answer | YES/NO + rationale |
| **SQLEquivalence** | SQL produces same/superset results | YES/NO + rationale |

**SQLEquivalence Details:**
```python
class SQLEquivalence(Scorer):
    """
    Compare SQL queries for equivalence:
    - Actual query should return same or MORE data than expected
    - Ignores syntactic differences (joins, ordering, subqueries)
    - Ignores table name suffixes (e.g., _kaa22u)
    - Supports multiple acceptable SQL alternatives in expectations
    """
```

### Dataset Format (MLflow)

```json
{
    "name": "Dataset Name",
    "records": [
        {
            "inputs": { "question": "What is the RCS compliance rate?" },
            "expectations": {
                "sql": ["SELECT ... FROM table1", "SELECT ... FROM table2"],
                "summary": "The RCS compliance rate is XXX%"
            },
            "source": { "source_type": "HUMAN", "source_data": {...} },
            "tags": {
                "category": "Metric Query",
                "dashboard_id": "20",
                "tile_id": "35",
                "session_id": "s1"
            }
        }
    ]
}
```

**Key Features:**
- `expectations.sql` and `expectations.summary` can be **strings or lists** (multiple acceptable answers)
- `dashboard_id` and `tile_id` tags provide context for tile-aware evaluation
- `session_id` groups questions into multi-turn conversations
- `XXX` in expected summaries is ignored (placeholder for dynamic values)

### Available Datasets

| Dataset | Records | Purpose | Context |
|---------|---------|---------|---------|
| `cargo-flight-synthetic-qa.json` | 25 | General TTYD questions | None |
| `aviation-cargo-tile-qa.json` | 28 | Tile-context questions | Dashboard + Tile IDs |
| `regression.json` | 25 | Regression testing | None |
| `test-qa.json` | 2 | Quick local testing | Mixed |

**`aviation-cargo-tile-qa.json` Categories:**

| Category | Count | Description |
|----------|-------|-------------|
| Tile Understanding | 3 | "What does this tile show?" |
| Trend Analysis | 2 | "How is X trending?" |
| Metric Query | 5 | "What is the value of X?" |
| Comparison | 3 | "Compare X vs Y" |
| Analysis | 2 | "What are the top drivers?" |
| Follow-up | 6 | Multi-turn continuations |
| Dashboard Discovery | 2 | "What tiles are available?" |
| Metadata | 2 | "What is the data source?" |
| Performance | 2 | "Are we meeting targets?" |

### Configuration (`config.yaml`)

```yaml
# MLflow Server Configuration
mlflow_servers:
  local:
    tracking_uri: "sqlite:///output/mlflow.db"
  uat:
    tracking_uri: "https://mlflow-uat.dashboards.ai/"

# TTYD Provider Configuration
ttyd_providers:
  wrenai:
    class_name: "WrenAI"
    params:
      base_url: "https://wren-uat.dashboards.ai/api/v1"
      mdl_hash: "..."
  dai:
    class_name: "DaiTTYD"
    params:
      base_url: "https://api-uat.dashboards.ai"
      num_concurrent_requests: 1
      timeout_seconds: 3600.0

# Experiments
evaluation:
  experiments:
    wrenai:
      name: "WrenAI"
      mlflow_server: "local"
      ttyd_provider: "wrenai"
      dataset_path: "data/cargo-flight-synthetic-qa.json"
      judge_model: "gemini:/gemini-2.0-flash"
    dai-ttyd:
      name: "DAI TTYD"
      mlflow_server: "uat"
      ttyd_provider: "dai"
      dataset_path: "data/cargo-flight-synthetic-qa.json"
      judge_model: "anthropic:/claude-haiku-4-5-20251001"
    regression:
      name: "Regression"
      mlflow_server: "local"
      ttyd_provider: "dai"
      dataset_path: "data/regression.json"
      judge_model: "anthropic:/claude-haiku-4-5-20251001"
    test-local:
      name: "Test Local LLM"
      mlflow_server: "local"
      ttyd_provider: "dai"
      dataset_path: "data/test-qa.json"
      judge_model: "ollama:/phi3"  # Local LLM option
  experiment: "dai-ttyd"  # Default experiment
```

### Local Development Setup

```bash
# Start local LLM (Ollama with phi3)
docker run -d --name ollama -p 11434:11434 -v ollama:/root/.ollama ollama/ollama
docker exec ollama ollama pull phi3

# Run test evaluation
python eval.py -e test-local
```

### Strengths
- ✅ MLflow integration for experiment tracking
- ✅ Pluggable provider architecture
- ✅ **Tile/dashboard context support** for realistic evaluation
- ✅ Session-based multi-turn evaluation
- ✅ **4 LLM judges** (concise, factual, summary equivalence, SQL equivalence)
- ✅ **Answer caching** to reduce API costs
- ✅ **Multiple MLflow server** support (local/UAT)
- ✅ **Local LLM support** via Ollama
- ✅ Async/concurrent session processing

### Limitations
- ⚠️ No annotation tooling yet (README: "TODO")
- ⚠️ Many expectations still empty in datasets
- ⚠️ No execution-based SQL validation (relies on LLM judge)

---

## 2. V1-Spike Evals (`/home/fernando/v1-collab/v1-spike/evals`)

### Purpose
A **comprehensive behavioral testing framework** for an AI assistant that builds business cases. Tests LLM behavior in conversation analysis and artifact generation.

### Architecture

```
┌─────────────────┐     ┌────────────────────┐     ┌─────────────────┐
│  Test Fixtures  │────▶│  InteractionAnalyzer│────▶│  Assertions     │
│  (Mock Models)  │     │  BusinessCaseAgent  │     │  (pytest)       │
└─────────────────┘     └────────────────────┘     └─────────────────┘
```

### Key Components

| Component | File | Purpose |
|-----------|------|---------|
| **Compatibility Layer** | `compat.py` | Mock models for DB-free testing |
| **Analyzer Tests** | `test_interaction_analyzer_live.py` | Intent/mode detection (58 tests) |
| **Orchestrator Tests** | `test_orchestrator_live.py` | Full response generation (20 tests) |
| **Artifact Tests** | `test_artifacts_live.py` | Business case creation (23 tests) |
| **Benchmark Runner** | `run_benchmark.py` | Track results over time |

### Test Categories

#### Layer 1: InteractionAnalyzer (58 tests)
Tests **conversation understanding** - given a message and context, determine:

| Test Class | Count | What it Tests |
|------------|-------|---------------|
| TestRespondMode | 10 | Direct questions → RESPOND |
| TestClarifyMode | 5 | Vague input → CLARIFY |
| TestSuggestMode | 6 | Uncertainty → SUGGEST |
| TestChallengeMode | 4 | Unrealistic claims → CHALLENGE |
| TestSynthesizeMode | 7 | Ready to consolidate → SYNTHESIZE |
| TestHandoffMode | 4 | External stakeholder needed → HANDOFF |
| TestConversationPhase | 8 | Phase detection (exploring → defining → deep_diving) |
| TestEngagementLevel | 7 | User engagement (low/medium/high) |
| TestEdgeCases | 8 | Robustness (empty, long, emoji, code) |
| TestMultiTurnConversations | 5 | Context from history |

#### Layer 2: BusinessCaseAgent (20 tests)
Tests **end-to-end response generation**:

| Test Class | Count | What it Tests |
|------------|-------|---------------|
| TestEndToEndResponses | 4 | Full response flow |
| TestModeBehavior | 3 | Mode-specific outputs |
| TestAutonomyLevels | 2 | Different autonomy settings |
| TestConversationContinuity | 2 | Multi-turn context |
| TestResponseQuality | 4 | Relevance and length |
| TestAnalysisQuality | 2 | Analysis object validity |
| TestStress | 2 | Long history, complex questions |
| TestProactiveBehavior | 1 | is_proactive flag accuracy |

#### Layer 3: Artifact Generation (23 tests)
Tests **business case document creation**:

| Test Class | Count | What it Tests |
|------------|-------|---------------|
| TestBusinessCaseSectionCreation | 6 | Create each section type |
| TestBusinessCaseSectionUpdates | 6 | Update existing sections |
| TestOptionalSections | 2 | Data/Technical, Organizational |
| TestProgressiveBusinessCaseBuilding | 2 | Multi-section building |
| TestSectionCreationTriggers | 3 | When to create vs not create |
| TestCompleteBusinessCaseEndToEnd | 4 | Full business case generation |

### Mock Infrastructure

```python
# compat.py provides DB-free testing
class InMemorySession:
    """Mimics SQLAlchemy AsyncSession"""
    artifacts: Dict[UUID, MockArtifact] = {}
    
class TestableAgent:
    """Wrapper around BusinessCaseAgent with mock models"""
```

### Benchmark Tracking

```python
# run_benchmark.py
class BenchmarkPlugin:
    """Pytest plugin to collect results"""
    results = {}  # test_name → passed/failed
    
# Saves to evals/benchmark_results/history.json
# Supports --compare and --history modes
```

### Generated Artifacts
Complete business case documents are saved to `evals/generated_artifacts/`:
- Individual sections as JSON
- Complete business cases as Markdown + JSON

### Strengths
- ✅ Comprehensive behavioral testing (101 tests)
- ✅ Multi-layer testing (analyzer → orchestrator → artifacts)
- ✅ Mock infrastructure for fast, DB-free testing
- ✅ Historical tracking and comparison
- ✅ Generated artifacts for manual inspection
- ✅ Detailed documentation (guides for each test category)
- ✅ Cost estimation (~$3-6 per full run)

### Limitations
- ⚠️ Real API required (no mocking of LLM calls)
- ⚠️ Tests may flake due to LLM variability
- ⚠️ High cost for frequent runs

---

## Comparison Summary

| Aspect | TTYD-Eval | V1-Spike Evals |
|--------|-----------|----------------|
| **Domain** | Data Q&A (SQL generation) | Business case building |
| **Test Type** | Output quality scoring | Behavioral assertions |
| **Framework** | MLflow GenAI | pytest + custom |
| **LLM Role** | System under test + Judge | System under test |
| **Scoring** | LLM-as-judge (4 scorers) | pytest assertions |
| **Data Format** | MLflow datasets (JSON) | Test fixtures |
| **Context Support** | Dashboard/Tile IDs | Conversation history |
| **Multi-turn** | Session grouping | Conversation history |
| **Tracking** | MLflow experiments | JSON history file |
| **Caching** | DiskCache (.cache/) | None |
| **Test Count** | Dataset-driven (28+ questions) | 101 explicit tests |
| **Artifacts** | Answers + scores | Business case documents |
| **Local Dev** | Ollama support | Real API only |
| **Cost** | Per question ($0.001-0.01) | Per test ($0.001-0.10) |

### Key Architectural Differences

1. **TTYD-Eval** uses **LLM-as-judge** for scoring - the LLM evaluates quality of answers
2. **V1-Spike** uses **assertions on LLM behavior** - specific expected modes, flags, content

3. **TTYD-Eval** is **dataset-driven** - questions come from JSON files with context
4. **V1-Spike** is **test-driven** - each test defines its own scenario

5. **TTYD-Eval** focuses on **output quality** - is the answer concise, factual, equivalent?
6. **V1-Spike** focuses on **behavioral correctness** - did it pick the right mode? Did it create the right artifact?

7. **TTYD-Eval** supports **tile/dashboard context** - realistic evaluation of context-aware queries
8. **V1-Spike** supports **artifact generation** - tests document creation workflow

---

## Recommendations for TTYD Evaluation

Based on the analysis, here are recommendations for improving TTYD evaluation:

### From V1-Spike (adopt these patterns):
1. **Behavioral tests** - Add tests for intent classification accuracy
2. **Mock infrastructure** - Create in-memory session for faster unit tests
3. **Benchmark tracking** - Track pass rates over time (beyond MLflow)
4. **Generated artifact inspection** - Save SQL/answers for manual review

### From Current TTYD-Eval (keep these):
1. **LLM-as-judge** - Good for subjective quality assessment
2. **Dataset-driven** - Easy to add new test cases
3. **Session grouping** - Multi-turn evaluation is valuable
4. **Context passing** - Dashboard/tile context is critical
5. **Answer caching** - Reduces costs during development
6. **SQL equivalence** - Compares semantic SQL correctness

### Hybrid Approach Example:
```python
# 1. Behavioral tests (pytest assertions)
def test_intent_classification_text_to_sql():
    result = classifier.classify("Which hubs have the most volume?")
    assert result.intent == UserIntent.TEXT_TO_SQL

# 2. Quality tests (LLM-as-judge)  
@mlflow_scorer
def test_answer_quality():
    answer = ttyd.ask("Which hubs have the most volume?")
    return meets_guidelines(answer, ["factual", "concise"])

# 3. SQL equivalence tests
def test_sql_equivalence():
    result = ttyd.ask([record_with_expected_sql])
    assert SQLEquivalence().evaluate(result) == "YES"

# 4. Context-aware tests
def test_tile_context_query():
    record = {"question": "What does this tile show?", 
              "tags": {"dashboard_id": "20", "tile_id": "26"}}
    result = ttyd.ask([record])
    assert "cargo weight" in result.summary.lower()
```

---

*Last Updated: 2026-02-02*
