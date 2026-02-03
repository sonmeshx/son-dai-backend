# TTYD Evaluation Framework Design

**Goal**: Build a v1-spike-style evaluation framework for TTYD that tests all components and behaviors comprehensively.

**Pattern**: Behavioral testing with pytest assertions (like v1-spike), not just LLM-as-judge scoring (like current ttyd-eval).

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    TTYD Evaluation Framework                     │
│                                                                   │
│  Layer 1: Component Tests (Unit-level behavior)                 │
│    ├─ IntentClassifier Tests                                    │
│    ├─ SchemaRetriever Tests                                     │
│    ├─ SQLGenerator Tests                                        │
│    ├─ SQLValidator Tests                                        │
│    └─ Capability Tests (SQL, Tile, Dashboard, RAG, Simple)      │
│                                                                   │
│  Layer 2: Integration Tests (Service-level behavior)            │
│    ├─ SQL Generation Flow Tests                                 │
│    ├─ Context Building Tests                                    │
│    ├─ Multi-turn Conversation Tests                             │
│    └─ Error Handling Tests                                      │
│                                                                   │
│  Layer 3: End-to-End Tests (Orchestrator-level)                 │
│    ├─ Full Question → Answer Flow                               │
│    ├─ Streaming Response Tests                                  │
│    ├─ Context-Aware Tests (Tile/Dashboard)                     │
│    └─ Stress Tests (Long history, complex questions)             │
│                                                                   │
│  Infrastructure:                                                 │
│    ├─ Mock Infrastructure (DB-free testing)                     │
│    ├─ Test Fixtures (Users, Organizations, MDL, etc.)            │
│    ├─ Benchmark Tracking (Pass rates over time)                 │
│    └─ Artifact Generation (SQL, answers, logs)                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Directory Structure

```
dai-backend/
├── evals/                          # New evaluation directory
│   ├── __init__.py
│   ├── conftest.py                 # Pytest configuration and fixtures
│   ├── compat.py                   # Compatibility layer (mock infrastructure)
│   ├── fixtures.py                 # Test data fixtures
│   ├── run_benchmark.py            # Benchmark runner with history tracking
│   │
│   ├── test_intent_classifier_live.py    # Layer 1: Intent classification (50+ tests)
│   ├── test_schema_retriever_live.py     # Layer 1: Schema retrieval (20+ tests)
│   ├── test_sql_generation_live.py        # Layer 1: SQL generation (30+ tests)
│   ├── test_sql_validation_live.py       # Layer 1: SQL validation (15+ tests)
│   ├── test_capabilities_live.py         # Layer 1: All capabilities (40+ tests)
│   │
│   ├── test_integration_live.py           # Layer 2: Integration tests (25+ tests)
│   ├── test_context_live.py               # Layer 2: Context building (15+ tests)
│   ├── test_conversation_live.py          # Layer 2: Multi-turn (20+ tests)
│   │
│   ├── test_orchestrator_live.py          # Layer 3: End-to-end (30+ tests)
│   ├── test_streaming_live.py             # Layer 3: Streaming (15+ tests)
│   ├── test_context_aware_live.py          # Layer 3: Tile/Dashboard context (20+ tests)
│   │
│   ├── benchmark_results/                 # Benchmark history
│   │   ├── history.json                  # Pass rate history
│   │   └── run_<timestamp>.txt           # Detailed run logs
│   │
│   └── generated_artifacts/              # Generated SQL/answers for inspection
│       ├── sql_queries/                   # Generated SQL queries
│       ├── answers/                       # Generated answers
│       └── logs/                          # Execution logs
│
└── test/                                # Existing unit tests (keep separate)
    └── unit/ttyd/                        # Unit tests with mocks
```

---

## Test Categories by Layer

### Layer 1: Component Tests (~155 tests)

#### 1. Intent Classifier Tests (`test_intent_classifier_live.py`) - 50+ tests

**Purpose**: Test intent classification accuracy for all intent types.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestTextToSqlIntent` | 10 | Questions that should trigger TEXT_TO_SQL |
| `TestTileDataIntent` | 8 | Questions about current tile values |
| `TestDashboardDataIntent` | 8 | Questions about dashboard overview |
| `TestDashboardInfoIntent` | 5 | Questions about available dashboards |
| `TestSchemaQuestionIntent` | 5 | Questions about data structure |
| `TestGreetingIntent` | 4 | Greetings and social interactions |
| `TestMisleadingIntent` | 4 | Off-topic questions |
| `TestCompoundIntent` | 6 | Questions with multiple intents |

**Example Test:**
```python
class TestTextToSqlIntent:
    """Tests for TEXT_TO_SQL intent classification."""
    
    @pytest.mark.asyncio
    async def test_simple_data_question(self, intent_classifier):
        """Simple data question should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="Which hubs have the most volume?",
            conversation_history=[],
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
        assert "hub" in result.rephrased_question.lower()
        assert result.reasoning  # Should have reasoning
    
    @pytest.mark.asyncio
    async def test_aggregation_question(self, intent_classifier):
        """Aggregation questions should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="What's the total revenue by region?",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_why_question_with_tile_context(self, intent_classifier, tile_context):
        """'Why' questions with tile context should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="Why is it up today?",
            tile_context=tile_context,
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
        # Should rephrase to include tile context
        assert tile_context["tile_name"] in result.rephrased_question
```

#### 2. Schema Retriever Tests (`test_schema_retriever_live.py`) - 20+ tests

**Purpose**: Test vector search accuracy and table retrieval.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestTableRetrieval` | 8 | Relevant table retrieval accuracy |
| `TestRequiredTables` | 4 | Required tables from tile metrics included |
| `TestDDLGeneration` | 4 | DDL generation from retrieved tables |
| `TestRelationshipExtraction` | 4 | Relationship extraction from schema |

**Example Test:**
```python
class TestTableRetrieval:
    """Tests for table retrieval via vector search."""
    
    @pytest.mark.asyncio
    async def test_retrieves_relevant_tables(self, schema_retriever, organization):
        """Should retrieve tables semantically similar to question."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Which hubs have the most cargo volume?",
            organization=organization,
            max_tables=10,
        )
        assert len(result["tables"]) > 0
        assert len(result["tables"]) <= 10
        assert "ddls" in result
        assert len(result["ddls"]) == len(result["tables"])
        # Should include hub/cargo related tables
        table_names = " ".join(result["tables"]).lower()
        assert "hub" in table_names or "cargo" in table_names
    
    @pytest.mark.asyncio
    async def test_includes_required_tables(self, schema_retriever, organization, tile_context):
        """Should include required tables from tile metrics even if not semantically similar."""
        required_tables = ["iceberg.foundation.cargo_flights"]
        result = await schema_retriever.retrieve_relevant_schema(
            question="What's the trend?",
            organization=organization,
            required_table_names=required_tables,
        )
        assert "cargo_flights" in result["tables"]
```

#### 3. SQL Generation Tests (`test_sql_generation_live.py`) - 30+ tests

**Purpose**: Test SQL generation quality and correctness.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestBasicSQLGeneration` | 8 | Simple SELECT queries |
| `TestAggregationSQL` | 6 | SUM, COUNT, AVG queries |
| `TestJoinSQL` | 6 | Multi-table joins |
| `TestTimeFilterSQL` | 5 | Date/time filtering |
| `TestRankingSQL` | 5 | TOP N, ranking queries |

**Example Test:**
```python
class TestBasicSQLGeneration:
    """Tests for basic SQL generation."""
    
    @pytest.mark.asyncio
    async def test_simple_select(self, sql_generator, schema_context):
        """Should generate simple SELECT query."""
        sql, reasoning = await sql_generator.generate_sql(
            question="Show me all hubs",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            reasoning_plan="Step 1: Select from hubs table",
        )
        assert sql
        assert "SELECT" in sql.upper()
        assert "FROM" in sql.upper()
        assert "hub" in sql.lower()
        assert reasoning
    
    @pytest.mark.asyncio
    async def test_with_limit(self, sql_generator, schema_context):
        """Should add LIMIT when 'top N' is mentioned."""
        sql, _ = await sql_generator.generate_sql(
            question="Show me top 10 hubs by volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            reasoning_plan="Step 1: Select top 10 hubs",
        )
        assert "LIMIT 10" in sql.upper() or "LIMIT" in sql.upper()
```

#### 4. SQL Validation Tests (`test_sql_validation_live.py`) - 15+ tests

**Purpose**: Test SQL validation at all 3 levels.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestSyntaxValidation` | 5 | sqlglot syntax validation |
| `TestSchemaValidation` | 5 | Local Trino schema validation |
| `TestExecutionValidation` | 5 | NATS dry-run validation |

**Example Test:**
```python
class TestSchemaValidation:
    """Tests for schema-level SQL validation."""
    
    @pytest.mark.asyncio
    async def test_validates_table_exists(self, sql_validator, local_trino_validator):
        """Should catch missing table errors."""
        invalid_sql = "SELECT * FROM iceberg.foundation.nonexistent_table"
        is_valid, error = await sql_validator.validate_sql(
            sql=invalid_sql,
            local_trino_validator=local_trino_validator,
        )
        assert not is_valid
        assert "table" in error.lower() or "cannot be resolved" in error.lower()
    
    @pytest.mark.asyncio
    async def test_validates_column_exists(self, sql_validator, local_trino_validator):
        """Should catch missing column errors."""
        invalid_sql = "SELECT nonexistent_column FROM iceberg.foundation.cargo_flights"
        is_valid, error = await sql_validator.validate_sql(
            sql=invalid_sql,
            local_trino_validator=local_trino_validator,
        )
        assert not is_valid
        assert "column" in error.lower()
```

#### 5. Capability Tests (`test_capabilities_live.py`) - 40+ tests

**Purpose**: Test each capability in isolation.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestSQLCapability` | 12 | SQL generation and execution |
| `TestTileDataCapability` | 8 | Tile value retrieval |
| `TestDashboardDataCapability` | 8 | Dashboard overview |
| `TestRAGCapability` | 8 | RAG-based answers |
| `TestSimpleCapability` | 4 | Greetings and off-topic |

**Example Test:**
```python
class TestSQLCapability:
    """Tests for SQLCapability."""
    
    @pytest.mark.asyncio
    async def test_generates_and_executes_sql(self, sql_capability, ttyd_context):
        """Should generate SQL and execute it."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="Which hubs have the most volume?",
            intent=IntentType.TEXT_TO_SQL,
        )
        assert result.success
        assert result.sql
        assert result.retrieved_tables
        assert result.data is not None  # Query results
        assert result.answer  # Natural language answer
    
    @pytest.mark.asyncio
    async def test_handles_sql_errors(self, sql_capability, ttyd_context):
        """Should handle SQL errors gracefully."""
        # Mock SQL that will fail
        result = await sql_capability.execute(
            context=ttyd_context,
            question="SELECT * FROM nonexistent_table",
            intent=IntentType.TEXT_TO_SQL,
        )
        # Should attempt correction or return error
        if not result.success:
            assert result.error
```

---

### Layer 2: Integration Tests (~60 tests)

#### 6. Integration Tests (`test_integration_live.py`) - 25+ tests

**Purpose**: Test service interactions and workflows.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestSQLGenerationFlow` | 8 | Complete SQL generation pipeline |
| `TestErrorHandling` | 6 | Error propagation and handling |
| `TestRetryLogic` | 5 | SQL correction and retry |
| `TestContextPropagation` | 6 | Context passing between services |

#### 7. Context Tests (`test_context_live.py`) - 15+ tests

**Purpose**: Test context building and enrichment.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestTileContext` | 5 | Tile context building |
| `TestDashboardContext` | 5 | Dashboard context building |
| `TestConversationContext` | 5 | Conversation history context |

#### 8. Conversation Tests (`test_conversation_live.py`) - 20+ tests

**Purpose**: Test multi-turn conversations.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestFollowUpQuestions` | 8 | Follow-up question handling |
| `TestContextRetention` | 6 | Context retention across turns |
| `TestConversationThreading` | 6 | Thread management |

---

### Layer 3: End-to-End Tests (~65 tests)

#### 9. Orchestrator Tests (`test_orchestrator_live.py`) - 30+ tests

**Purpose**: Test complete orchestrator flow.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestEndToEndFlow` | 8 | Complete question → answer flow |
| `TestIntentRouting` | 6 | Intent-based routing to capabilities |
| `TestErrorRecovery` | 5 | Error handling and recovery |
| `TestStreamingResponse` | 6 | Streaming event generation |
| `TestAuditLogging` | 5 | Audit log creation |

#### 10. Streaming Tests (`test_streaming_live.py`) - 15+ tests

**Purpose**: Test streaming response behavior.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestEventSequence` | 5 | Event emission order |
| `TestEventTypes` | 5 | All event types emitted |
| `TestStreamingErrors` | 5 | Error handling in streaming |

#### 11. Context-Aware Tests (`test_context_aware_live.py`) - 20+ tests

**Purpose**: Test tile/dashboard context awareness.

**Test Classes:**

| Class | Count | What it Tests |
|-------|-------|---------------|
| `TestTileContextAwareness` | 8 | Questions with tile context |
| `TestDashboardContextAwareness` | 8 | Questions with dashboard context |
| `TestContextBoosting` | 4 | Context-based table boosting |

---

## Mock Infrastructure

### Compatibility Layer (`evals/compat.py`)

**Purpose**: Provide DB-free testing infrastructure (like v1-spike's `compat.py`).

**Components:**

```python
# Mock database session
class InMemorySession:
    """Mimics SQLAlchemy AsyncSession for testing."""
    def __init__(self):
        self.mdl_storage = {}  # organization → MDL
        self.threads = {}      # thread_id → Thread
        self.messages = {}     # message_id → Message
    
    async def execute(self, stmt):
        # In-memory query execution
        pass
    
    async def commit(self):
        pass

# Mock NATS service
class MockNATSService:
    """Mock NATS service for testing."""
    async def execute_query_task(self, user, sql, callback):
        # Return mock task result
        return MockTaskResult(sql=sql, status="completed", data=[])

# Mock Qdrant client
class MockQdrantClient:
    """Mock Qdrant client for testing."""
    def query_points(self, collection_name, query, query_filter, limit):
        # Return mock vector search results
        return MockQueryResult(points=[...])
    
    def scroll(self, collection_name, scroll_filter, limit):
        # Return mock scroll results
        return ([...], None)

# Testable orchestrator wrapper
class TestableTTYDOrchestrator:
    """Wrapper around TTYDOrchestrator with mock dependencies."""
    def __init__(self):
        self.session = InMemorySession()
        self.nats = MockNATSService()
        self.qdrant = MockQdrantClient()
        self.openai = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.orchestrator = TTYDOrchestrator(
            nats_service=self.nats,
            qdrant_client=self.qdrant,
            openai_client=self.openai,
        )
    
    async def close(self):
        """Cleanup resources."""
        pass
```

---

## Test Fixtures (`evals/fixtures.py`)

**Purpose**: Provide reusable test data.

**Fixtures:**

```python
@pytest.fixture
def test_user():
    """Test user for evaluation."""
    return AuthenticatedUser(
        user_id=1,
        email="test@example.com",
        organization="test_org",
    )

@pytest.fixture
def test_organization():
    """Test organization."""
    return "test_org"

@pytest.fixture
def sample_mdl():
    """Sample MDL for testing."""
    return MDL(
        catalog="iceberg",
        schema="foundation",
        models=[
            ModelMDL(
                name="cargo_flights",
                columns=[
                    ColumnMDL(name="hub", type="VARCHAR"),
                    ColumnMDL(name="volume", type="DOUBLE"),
                    ...
                ],
            ),
            ...
        ],
    )

@pytest.fixture
def tile_context():
    """Sample tile context."""
    return {
        "tile_id": 1,
        "tile_name": "Cargo Volume",
        "product_id": "product_123",
        "product_name": "Cargo Flights",
        "metrics": ["total_volume"],
    }

@pytest.fixture
def dashboard_context():
    """Sample dashboard context."""
    return {
        "dashboard_id": 1,
        "dashboard_name": "Aviation Cargo",
        "tiles": [
            {"tile_id": 1, "tile_name": "Cargo Volume"},
            {"tile_id": 2, "tile_name": "Flight Count"},
        ],
    }

@pytest.fixture
def conversation_history():
    """Sample conversation history."""
    return [
        {"question": "What's the total cargo volume?", "sql": "SELECT SUM(volume)..."},
        {"question": "Which hub has the most?", "sql": "SELECT hub, SUM(volume)..."},
    ]
```

---

## Benchmark Tracking (`evals/run_benchmark.py`)

**Purpose**: Track pass rates over time (like v1-spike).

**Features:**

```python
class BenchmarkPlugin:
    """Pytest plugin to collect benchmark results."""
    def __init__(self):
        self.results = {}  # test_name → passed/failed
    
    def pytest_runtest_logreport(self, report):
        """Collect test results."""
        if report.when == "call":
            self.results[report.nodeid] = report.outcome

def run_benchmark(compare=False, history=False):
    """Run benchmark and track results."""
    # Run all eval tests
    # Save to benchmark_results/history.json
    # Compare with previous run if --compare
    # Show history if --history
```

**Output Format:**

```json
{
  "run_id": "2025-01-15T10:30:00",
  "total_tests": 280,
  "passed": 265,
  "failed": 15,
  "pass_rate": 0.946,
  "by_category": {
    "intent_classifier": {"total": 50, "passed": 48, "pass_rate": 0.96},
    "sql_generation": {"total": 30, "passed": 28, "pass_rate": 0.93},
    ...
  },
  "failures": [
    {
      "test": "test_intent_classifier_live.py::TestTextToSqlIntent::test_why_question",
      "error": "AssertionError: Expected TEXT_TO_SQL, got TILE_DATA"
    }
  ]
}
```

---

## Artifact Generation

**Purpose**: Save generated SQL, answers, and logs for manual inspection.

**Structure:**

```
evals/generated_artifacts/
├── sql_queries/
│   ├── test_sql_generation_live.py::TestBasicSQLGeneration::test_simple_select.sql
│   └── ...
├── answers/
│   ├── test_orchestrator_live.py::TestEndToEndFlow::test_complete_flow.txt
│   └── ...
└── logs/
    ├── test_intent_classifier_live.py::TestTextToSqlIntent::test_simple_data_question.log
    └── ...
```

**Implementation:**

```python
@pytest.fixture(autouse=True)
def save_artifacts(request):
    """Auto-save artifacts after each test."""
    yield
    # Save SQL if test generated SQL
    if hasattr(request, "sql"):
        save_sql_artifact(request.nodeid, request.sql)
    # Save answer if test generated answer
    if hasattr(request, "answer"):
        save_answer_artifact(request.nodeid, request.answer)
```

---

## Test Execution

### Running Tests

```bash
# Run all eval tests
pytest evals/ -v

# Run specific layer
pytest evals/test_intent_classifier_live.py -v  # Layer 1
pytest evals/test_integration_live.py -v        # Layer 2
pytest evals/test_orchestrator_live.py -v       # Layer 3

# Run specific test class
pytest evals/test_intent_classifier_live.py::TestTextToSqlIntent -v

# Run specific test
pytest evals/test_intent_classifier_live.py::TestTextToSqlIntent::test_simple_data_question -v

# Run benchmark
python evals/run_benchmark.py

# Compare with previous run
python evals/run_benchmark.py --compare

# View history
python evals/run_benchmark.py --history
```

### Cost Estimation

| Test File | Model | Cost per Run |
|-----------|-------|--------------|
| `test_intent_classifier_live.py` | GPT-4 | ~$0.50 |
| `test_schema_retriever_live.py` | Embeddings | ~$0.10 |
| `test_sql_generation_live.py` | GPT-4 | ~$1.50 |
| `test_sql_validation_live.py` | GPT-4 (if correction) | ~$0.30 |
| `test_capabilities_live.py` | GPT-4 | ~$2.00 |
| `test_integration_live.py` | GPT-4 | ~$1.00 |
| `test_orchestrator_live.py` | GPT-4 | ~$2.50 |
| **Total** | | **~$8-10 per full run** |

---

## Key Design Decisions

### 1. Behavioral Testing vs. LLM-as-Judge

**Decision**: Use **behavioral testing** (pytest assertions) like v1-spike, not just LLM-as-judge.

**Rationale:**
- More deterministic (assertions vs. subjective scoring)
- Faster feedback (immediate pass/fail)
- Better for regression testing
- Can still use LLM-as-judge for quality assessment (separate)

### 2. Mock Infrastructure

**Decision**: Create **mock infrastructure** for DB-free testing.

**Rationale:**
- Faster tests (no DB setup)
- Isolated testing (no side effects)
- Easier CI/CD integration
- Still test real LLM behavior

### 3. Three-Layer Testing

**Decision**: Test at **3 layers** (component, integration, end-to-end).

**Rationale:**
- Component tests: Fast, isolated
- Integration tests: Service interactions
- E2E tests: Full user experience
- Catches issues at different levels

### 4. Artifact Generation

**Decision**: **Save artifacts** (SQL, answers) for manual inspection.

**Rationale:**
- Debug failing tests
- Understand LLM behavior
- Track quality over time
- Share with team for review

### 5. Benchmark Tracking

**Decision**: **Track pass rates** over time with history.

**Rationale:**
- Detect regressions
- Measure improvements
- Compare runs
- Set quality targets

---

## Implementation Phases

### Phase 1: Infrastructure (Week 1)

**Tasks:**
- [ ] Create `evals/` directory structure
- [ ] Implement `compat.py` (mock infrastructure)
- [ ] Implement `fixtures.py` (test data)
- [ ] Implement `conftest.py` (pytest configuration)
- [ ] Implement `run_benchmark.py` (benchmark tracking)

**Deliverables:**
- Mock infrastructure working
- Test fixtures ready
- Benchmark runner functional

### Phase 2: Layer 1 Tests (Week 2)

**Tasks:**
- [ ] Implement `test_intent_classifier_live.py` (50+ tests)
- [ ] Implement `test_schema_retriever_live.py` (20+ tests)
- [ ] Implement `test_sql_generation_live.py` (30+ tests)
- [ ] Implement `test_sql_validation_live.py` (15+ tests)
- [ ] Implement `test_capabilities_live.py` (40+ tests)

**Deliverables:**
- ~155 component tests
- All components tested in isolation

### Phase 3: Layer 2 & 3 Tests (Week 3)

**Tasks:**
- [ ] Implement `test_integration_live.py` (25+ tests)
- [ ] Implement `test_context_live.py` (15+ tests)
- [ ] Implement `test_conversation_live.py` (20+ tests)
- [ ] Implement `test_orchestrator_live.py` (30+ tests)
- [ ] Implement `test_streaming_live.py` (15+ tests)
- [ ] Implement `test_context_aware_live.py` (20+ tests)

**Deliverables:**
- ~125 integration and E2E tests
- Complete test coverage

### Phase 4: Artifact Generation & Documentation (Week 4)

**Tasks:**
- [ ] Implement artifact saving
- [ ] Add documentation
- [ ] Create test execution guide
- [ ] Set up CI/CD integration (optional)

**Deliverables:**
- Artifacts saved automatically
- Complete documentation
- Ready for use

---

## Success Criteria

### Quantitative

- ✅ **280+ tests** covering all components
- ✅ **>90% pass rate** on first run
- ✅ **<10% flakiness** (tests that occasionally fail)
- ✅ **<10 minutes** to run full suite
- ✅ **~$8-10 cost** per full run

### Qualitative

- ✅ **Comprehensive coverage** of all TTYD components
- ✅ **Clear test organization** by layer and component
- ✅ **Easy to add new tests** (good fixtures and patterns)
- ✅ **Useful artifacts** for debugging
- ✅ **Actionable benchmark** results

---

## Next Steps

1. **Review and Approve Design** (1 day)
   - Stakeholder review
   - Confirm test categories
   - Adjust scope if needed

2. **Begin Phase 1** (Week 1)
   - Set up infrastructure
   - Create mock layer
   - Set up fixtures

3. **Iterative Development** (Weeks 2-4)
   - Build tests incrementally
   - Run and refine
   - Add documentation

---

## Comparison with Current ttyd-eval

| Aspect | Current ttyd-eval | New Framework |
|--------|-------------------|---------------|
| **Test Type** | LLM-as-judge scoring | Behavioral assertions |
| **Test Count** | Dataset-driven (28+) | Explicit tests (280+) |
| **Coverage** | End-to-end only | Component + Integration + E2E |
| **Determinism** | Subjective scoring | Pass/fail assertions |
| **Speed** | Slow (LLM judges) | Faster (direct assertions) |
| **Cost** | ~$0.20 per run | ~$8-10 per run (more comprehensive) |
| **Artifacts** | Answers + scores | SQL + answers + logs |
| **Tracking** | MLflow experiments | Benchmark history JSON |

**Recommendation**: Keep both - use new framework for behavioral testing, keep ttyd-eval for quality scoring.

---

## Conclusion

This evaluation framework will provide:

1. **Comprehensive testing** of all TTYD components
2. **Behavioral validation** with clear pass/fail criteria
3. **Regression detection** through benchmark tracking
4. **Artifact inspection** for debugging and quality assessment
5. **Easy maintenance** with good structure and fixtures

**Estimated Timeline**: 4 weeks  
**Estimated Tests**: 280+  
**Estimated Cost**: ~$8-10 per full run
