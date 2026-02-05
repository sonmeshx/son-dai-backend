# TTYD Evaluation Coverage Report

This document tracks what parts of the TTYD architecture are tested and what gaps remain.

## Test Summary

| Category | Tests/Cases | Status |
|----------|-------------|--------|
| Component Evals | 420 tests | ✅ Complete |
| Answer Quality Checker Tests | 63 tests | ✅ Complete |
| Q&A Groundtruth Cases | 228 cases | ✅ Complete |
| Conversation Cases | 12 cases | ✅ Complete |
| Scope Cases | 12 cases | ✅ Complete |
| **Total** | **735** | ✅ |

---

## Component Evals (Behavioral Tests)

| Service | Test File | Status | Notes |
|---------|-----------|--------|-------|
| IntentClassifier | `test_intent_classifier_live.py` | ✅ Tested | 74 tests |
| SchemaRetriever | `test_schema_retriever_live.py` | ✅ Tested | 20 tests |
| SQLGenerator | `test_sql_generation_live.py` | ✅ Tested | 45 tests |
| SQLValidator | `test_sql_validation_live.py` | ✅ Tested | 17 tests |
| ResultSummarizer | `test_result_summarizer_live.py` | ✅ Tested | 14 tests |
| AnswerGenerator | `test_answer_generator_live.py` | ✅ Tested | 17 tests |
| QuestionGenerator | `test_question_generator_live.py` | ✅ Tested | 13 tests |
| TTYDOrchestrator | `test_orchestrator_live.py` | ✅ Tested | 39 tests |

### Integration & Cross-Cutting Tests

| Test Category | Test File | Status |
|--------------|-----------|--------|
| Context Awareness | `test_context_aware_live.py` | ✅ Tested |
| Context Handling | `test_context_live.py` | ✅ Tested |
| Conversation Flow | `test_conversation_live.py` | ✅ Tested |
| Integration E2E | `test_integration_live.py` | ✅ Tested |
| Adversarial Inputs | `test_adversarial_live.py` | ✅ Tested |
| Semantic Equivalence | `test_semantic_equivalence_live.py` | ✅ Tested |
| Regression Cases | `test_regression_live.py` | ✅ Tested |
| Capabilities | `test_capabilities_live.py` | ✅ Tested |

---

## Answer Quality Evals

### Evaluation Types

| Evaluation Type | File | Cases | Status |
|-----------------|------|-------|--------|
| Single-turn Q&A | `eval_runner.py` | 228 | ✅ Ready |
| Multi-turn Conversations | `conversation_eval.py` | 12 | ✅ Ready |
| Scope Boundaries | `scope_eval.py` | 12 | ✅ Ready |

### Groundtruth by Intent Type

| Intent | Cases | Description |
|--------|-------|-------------|
| TEXT_TO_SQL | 145 | SQL generation queries |
| CLARIFY | 45 | Ambiguous queries needing clarification |
| TILE_DATA | 6 | Current tile value questions |
| DASHBOARD_DATA | 6 | Dashboard summary questions |
| ERROR_CORRECTION | 5 | Error handling cases |
| MISLEADING_QUERY | 5 | Invalid/harmful requests |
| SCHEMA_QUESTION | 4 | Data structure questions |
| DASHBOARD_INFO | 3 | Dashboard metadata questions |
| CONTEXT_EXPLANATION | 3 | Context awareness questions |
| GENERAL | 3 | Help/capabilities questions |
| GREETING | 3 | Simple greetings |

### Answer Quality Checkers

| Checker | Tests | Status | Description |
|---------|-------|--------|-------------|
| FactualGroundingChecker | 6 tests | ✅ Tested | Numbers match data |
| EntityCoverageChecker | 3 tests | ✅ Tested | Key entities mentioned |
| StructureChecker | 6 tests | ✅ Tested | Format and length |
| TemplateChecker | 6 tests | ✅ Tested | Answer pattern matching |
| ToneChecker | 5 tests | ✅ Tested | Professional language |
| JargonChecker | 5 tests | ✅ Tested | No SQL/technical jargon |
| CompletenessChecker | 4 tests | ✅ Tested | Addresses all parts |
| HallucinationChecker | 5 tests | ✅ Tested | No unsupported claims |
| AnswerQualityChecker | 3 tests | ✅ Tested | Combined checker |
| Edge Cases | 4 tests | ✅ Tested | Error handling |
| Config Tests | 6 tests | ✅ Tested | YAML config loading |
| Performance | 10 tests | ✅ Tested | Timing benchmarks |

**Total: 63 tests in `test_checkers.py`**

### Configuration

Weights and settings are stored in `checker_config.yaml` for easy tuning:

```yaml
# Checker weights (must sum to 1.0)
weights:
  factual: 0.30      # Numbers match data
  entity: 0.15       # Key entities mentioned
  structure: 0.15    # Format, length, readability
  template: 0.10     # Answer pattern matching
  tone: 0.10         # Professional language
  jargon: 0.10       # No SQL/technical jargon
  completeness: 0.05 # Addresses all question parts
  hallucination: 0.05 # No unsupported claims

# NLI bonus (optional, requires transformers)
nli_bonus_weight: 0.05

# Checker-specific settings
checker_settings:
  factual:
    tolerance: 0.01  # 1% tolerance for numeric comparisons
  structure:
    min_words: 5
    max_words: 300
    echo_threshold: 0.8
```

### Performance Results (100 iterations)

| Checker | Mean (ms) | ± Std | Threshold |
|---------|-----------|-------|-----------|
| FactualGroundingChecker | 0.015 | 0.003 | <10ms |
| EntityCoverageChecker | 0.011 | 0.002 | <10ms |
| StructureChecker | 0.009 | 0.001 | <10ms |
| TemplateChecker | 0.094 | 0.010 | <10ms |
| ToneChecker | 0.026 | 0.002 | <10ms |
| JargonChecker | 0.046 | 0.002 | <10ms |
| CompletenessChecker | 0.016 | 0.004 | <10ms |
| HallucinationChecker | 0.053 | 0.006 | <10ms |
| **COMBINED** | **0.303** | **0.042** | <50ms |

All checkers are sub-millisecond, suitable for real-time evaluation.

---

## Gaps: NOT Currently Tested

### Critical Services (Need Tests)

| Service | File | Priority | Impact |
|---------|------|----------|--------|
| AuditLogger | `audit_logger.py` | Medium | Compliance/logging |
| SQLPostProcessor | `sql_post_processor.py` | High | SQL transformation |
| LocalTrinoValidator | `local_trino_validator.py` | Medium | Validation accuracy |
| MDLGenerator | `mdl_generator.py` | Low | Schema modeling |
| VectorIndexer | `vector_indexer.py` | Low | Search quality |

### Capabilities (Partial Coverage)

| Capability | Current Coverage | Gap |
|------------|-----------------|-----|
| SQLCapability | ✅ Good | - |
| TileDataCapability | ⚠️ Partial | No dedicated tests |
| DashboardDataCapability | ⚠️ Partial | No dedicated tests |
| RAGCapability | ❌ None | Need tests |
| SimpleCapability | ⚠️ Partial | Limited tests |

### Context & Domain

| Component | File | Status |
|-----------|------|--------|
| ContextProvider | `context/provider.py` | ❌ Not tested |
| TTYDScope filtering | `context/models.py` | ⚠️ Scope not enforced |
| DomainRegistry | `domain/registry.py` | ❌ Not tested |

### Routes/API Layer

| Route | File | Status |
|-------|------|--------|
| Main TTYD API | `routes/api.py` | ❌ No E2E route tests |
| Admin Routes | `routes/admin.py` | ❌ Not tested |

### Database Layer

| Component | File | Status |
|-----------|------|--------|
| Repository | `database/repository.py` | ❌ Not tested |
| Message persistence | `database/models.py` | ❌ Not tested |

### Prompts

| Prompt | File | Status |
|--------|------|--------|
| SQL Rules | `prompts/sql_rules.py` | ⚠️ Implicitly tested |
| Intent Classification | `prompts/intent_classification.py` | ⚠️ Implicitly tested |
| SQL Generation | `prompts/sql_generation.py` | ⚠️ Implicitly tested |
| Answer Generation | `prompts/answer_generation.py` | ⚠️ Implicitly tested |
| SQL Correction | `prompts/sql_correction.py` | ⚠️ Implicitly tested |

---

## Summary

### Test Coverage by Category

| Category | Covered | Total | Percentage |
|----------|---------|-------|------------|
| Core Services | 8 | 8 | 100% |
| Capabilities | 2 | 5 | 40% |
| Context/Domain | 0 | 3 | 0% |
| Database Layer | 0 | 2 | 0% |
| Routes | 0 | 2 | 0% |
| Utility Services | 1 | 5 | 20% |
| Answer Quality Checkers | 8 | 8 | 100% |
| Intent Coverage (Groundtruth) | 11 | 11 | 100% |

### Overall Architecture Coverage

```
┌─────────────────────────────────────────────────────────────────┐
│ TTYD Architecture Test Coverage                                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  User Question                                                  │
│       │                                                         │
│       ▼                                                         │
│  ┌─────────────────┐                                           │
│  │ Intent          │ ✅ 74 tests + 11 intent types in GT       │
│  │ Classification  │                                           │
│  └────────┬────────┘                                           │
│           │                                                     │
│           ▼                                                     │
│  ┌─────────────────┐                                           │
│  │ Route to        │ ⚠️ Partial (2/5 capabilities tested)     │
│  │ Capability      │                                           │
│  └────────┬────────┘                                           │
│           │                                                     │
│      ┌────┴────────────────────┬──────────────────────┐        │
│      ▼                         ▼                      ▼        │
│  ┌──────────┐          ┌──────────────┐       ┌──────────────┐ │
│  │ SQL      │ ✅       │ Tile/        │ ⚠️   │ RAG          │ │
│  │ Capability│ Tested   │ Dashboard    │ GT   │ Capability   │ │
│  └────┬─────┘          │ Capability   │ only │ (GT only)    │ │
│       │                └──────┬───────┘      └──────┬───────┘  │
│       ▼                       │                     │          │
│  ┌──────────┐                │                     │          │
│  │ Schema   │ ✅ 20 tests   │                     │          │
│  │ Retrieval│               │                     │          │
│  └────┬─────┘               │                     │          │
│       │                     │                     │          │
│       ▼                     │                     │          │
│  ┌──────────┐               │                     │          │
│  │ SQL Gen  │ ✅ 45 tests  │                     │          │
│  └────┬─────┘               │                     │          │
│       │                     │                     │          │
│       ▼                     │                     │          │
│  ┌──────────┐               │                     │          │
│  │ SQL      │ ✅ 17 tests  │                     │          │
│  │ Validation│              │                     │          │
│  └────┬─────┘               │                     │          │
│       │                     │                     │          │
│       ▼                     ▼                     ▼          │
│  ┌──────────────────────────────────────────────────────────┐ │
│  │ Answer Quality Checkers                                   │ │
│  │ ✅ 8 checkers, 63 tests, sub-ms performance              │ │
│  │ FactualGrounding | Entity | Structure | Template          │ │
│  │ Tone | Jargon | Completeness | Hallucination             │ │
│  └──────────────────────────────────────────────────────────┘ │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### Priority Recommendations

1. **High Priority** (blocking quality iteration):
   - ✅ ~~Add unit tests for answer quality checkers~~ (63 tests added)
   - ✅ ~~Add groundtruth for all intent types~~ (11 types covered)
   - Test TileDataCapability and DashboardDataCapability
   - Test RAGCapability
   - Test SQLPostProcessor

2. **Medium Priority** (improve reliability):
   - Test ContextProvider and scope filtering
   - Test AuditLogger
   - Test LocalTrinoValidator
   - Enforce TTYDScope as security boundary (not just hint)

3. **Low Priority** (completeness):
   - Test admin routes
   - Test database repository
   - Test MDLGenerator
   - Test VectorIndexer

---

## Quick Summary

### What IS Tested (Comprehensive)

1. **Core Pipeline Services**: All 8 services have behavioral tests (239+ tests)
2. **Answer Quality Checkers**: All 8 checkers have unit tests (63 tests)
3. **All Intent Types**: 11 intent types covered in groundtruth (228 cases)
4. **Conversation Flow**: 12 multi-turn conversation cases
5. **Scope Boundaries**: 12 scope boundary cases
6. **Regression Tests**: SQL, Context, and Intent regression cases

### What is NOT Tested

1. **Capabilities**: TileData, DashboardData, RAG, Simple capabilities (only in groundtruth)
2. **TTYDScope**: Currently only a relevance hint, NOT a security boundary
3. **Infrastructure**: Routes, Database repository, Admin endpoints
4. **Utilities**: SQLPostProcessor, AuditLogger, VectorIndexer, MDLGenerator

### Key Finding: TTYDScope Gap

**⚠️ IMPORTANT**: `TTYDScope` (TILE, DASHBOARD, ORGANIZATION, GLOBAL) is currently implemented as a **relevance hint** only, not a security boundary. Actual data filtering only happens at the `organization` level in `schema_retriever.py`. This means:
- A user with TILE scope could potentially see data from other tiles
- A user with DASHBOARD scope could potentially see data from other dashboards

This should be addressed if scope needs to be a security boundary.

---

## Files Reference

### Component Evals (`evals/component_evals/`)

| File | Purpose |
|------|---------|
| `conftest.py` | Pytest configuration, fixtures, datetime patching |
| `compat.py` | Mock infrastructure (InMemorySession, MockNATS, MockQdrant) |
| `fixtures.py` | Test data (users, MDL, contexts, schema) |
| `regression_cases.py` | Regression test case definitions |
| `test_*.py` | 17 test files, 420 total tests |

### Answer Quality (`evals/answer_quality/`)

| File | Purpose |
|------|---------|
| `answer_quality.py` | 8 deterministic quality checkers |
| `checker_config.yaml` | Configurable weights and settings |
| `test_checkers.py` | 63 unit + performance tests |
| `groundtruth.json` | 228 Q&A test cases |
| `conversation_groundtruth.json` | 12 multi-turn cases |
| `scope_groundtruth.json` | 12 scope boundary cases |
| `eval_runner.py` | Single-turn Q&A evaluation |
| `conversation_eval.py` | Multi-turn conversation evaluation |
| `scope_eval.py` | Scope boundary evaluation |
| `ttyd_runner.py` | TTYD integration runners |
| `data_loader.py` | Foundation data loading to Trino |
| `schema_provider.py` | Schema metadata for Qdrant |
| `populate_qdrant.py` | Qdrant population script |
