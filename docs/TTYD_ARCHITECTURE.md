# TTYD Architecture & Flow Documentation

This document describes the TTYD (Talk To Your Data) system architecture, including what triggers each component and how data flows through the system.

## Overview

TTYD is a natural language to SQL system that allows users to query their data using plain English. It processes questions through a pipeline of services, each handling a specific aspect of the translation and response generation.

```
User Question
     │
     ▼
┌─────────────────┐
│ Intent          │ → Classifies question type
│ Classification  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Route to        │ → Dispatches to appropriate capability
│ Capability      │
└────────┬────────┘
         │
    ┌────┴────────────────────────┬──────────────────────┐
    ▼                             ▼                      ▼
┌──────────┐              ┌──────────────┐       ┌──────────────┐
│ SQL      │              │ Tile/        │       │ RAG          │
│ Capability│              │ Dashboard    │       │ Capability   │
└────┬─────┘              │ Capability   │       └──────┬───────┘
     │                    └──────┬───────┘              │
     ▼                           │                      ▼
┌──────────┐                     │              (Vector Search)
│ SQL      │                     ▼
│ Generation│             (Tile Data Lookup)
└────┬─────┘
     │
     ▼
┌──────────┐
│ SQL      │
│ Validation│
└────┬─────┘
     │
     ▼
┌──────────┐
│ Query    │
│ Execution│
└────┬─────┘
     │
     ▼
┌──────────────┐
│ Answer       │ → Generates natural language response
│ Generator    │
└──────────────┘
```

---

## 1. Intent Classification

**Service:** `IntentClassifier` (`src/ttyd/services/intent_classifier.py`)

### What Triggers It
- Every incoming question in `api.py` triggers intent classification
- Called at the start of the TTYD request flow

### Trigger Point
```python
# In src/ttyd/routes/api.py - handle_ttyd_request()
classifier = IntentClassifier(openai_client)
intent_result = await classifier.classify_intent(
    question=request.question,
    conversation_history=conversation_history,
    tile_context=tile_context,
    dashboard_context=dashboard_context,
)
```

### Intent Types

| Intent | Description | Next Step |
|--------|-------------|-----------|
| `TEXT_TO_SQL` | Question requires SQL query | → SQLCapability |
| `TILE_DATA` | Question about specific tile data | → TileDataCapability |
| `DASHBOARD_DATA` | Question about dashboard metrics | → DashboardDataCapability |
| `RAG` | Question requires document/context search | → RAGCapability |
| `CONTEXT_EXPLANATION` | Question about context/previous results | → SimpleCapability |
| `GENERAL` | General question not requiring data | → SimpleCapability |
| `DASHBOARD_INFO` | Question about dashboard structure | → SimpleCapability |
| `SCHEMA_QUESTION` | Question about data schema/structure | → SimpleCapability |
| `UNSUPPORTED` | Cannot be handled | → Error response |

### What Triggers Each Intent

| Intent | Triggered By |
|--------|--------------|
| `TEXT_TO_SQL` | Questions asking for data: "Show me...", "What is the total...", "List all...", "How many..." |
| `TILE_DATA` | Questions with tile context OR questions specifically about a tile's data |
| `DASHBOARD_DATA` | Questions with dashboard context OR questions about dashboard metrics |
| `RAG` | Questions about documents, policies, or content requiring semantic search |
| `CONTEXT_EXPLANATION` | Follow-up questions: "Why is that?", "What does this mean?", "Explain the previous result" |
| `GENERAL` | Greetings, general chat: "Hello", "What can you do?", "Help" |
| `DASHBOARD_INFO` | Meta-questions about dashboards: "What dashboards are available?", "What does this dashboard show?" |
| `SCHEMA_QUESTION` | Schema questions: "What tables are available?", "What columns does X have?" |
| `UNSUPPORTED` | Harmful content, non-data requests, out-of-scope questions |

---

## 2. Schema Retrieval

**Service:** `SchemaRetriever` (`src/ttyd/services/schema_retriever.py`)

### What Triggers It
- Called when `TEXT_TO_SQL` intent is detected
- Used to find relevant tables/columns for the question

### Trigger Point
```python
# In SQLCapability.execute()
schema_retriever = SchemaRetriever(self.qdrant, self.session)
schema_context = await schema_retriever.retrieve_relevant_schema(
    question=request.question,
    organization=context.organization,
)
```

### Output
Returns schema context including:
- Relevant DDL statements
- Column descriptions
- Table relationships
- Metadata for SQL generation

---

## 3. SQL Generation

**Service:** `SQLGenerator` (`src/ttyd/services/sql_generator.py`)

### What Triggers It
- Called after schema retrieval for `TEXT_TO_SQL` intent
- Generates SQL from natural language using LLM

### Trigger Point
```python
# In SQLCapability.execute()
sql_generator = SQLGenerator(openai_client)
reasoning_result = await sql_generator.generate_reasoning(
    question=request.question,
    ddls=schema_context["ddls"],
    metadata=schema_context["metadata"],
    conversation_history=context.conversation_history,
)
sql_result = await sql_generator.generate_sql(
    question=request.question,
    reasoning=reasoning_result.reasoning,
    ddls=schema_context["ddls"],
    metadata=schema_context["metadata"],
)
```

---

## 4. SQL Validation

**Service:** `SQLValidator` (`src/ttyd/services/sql_validator.py`)

### What Triggers It
- Called after SQL generation to validate/correct the SQL
- Three levels of validation:
  1. **Syntax validation** - Using sqlglot parser
  2. **Schema validation** - Using local Trino validator
  3. **Execution validation** - Running against actual Trino via NATS

### Trigger Point
```python
# In SQLCapability.execute()
sql_validator = SQLValidator(...)
is_valid, error_msg, task_id = await sql_validator.validate_sql(
    sql=processed_sql,
    user=context.user,
    ddls=schema_context["ddls"],
)

if not is_valid and error_msg:
    corrected_sql = await sql_validator.correct_sql(
        sql=processed_sql,
        error=error_msg,
        ddls=schema_context["ddls"],
    )
```

---

## 5. Answer Generator

**Service:** `AnswerGenerator` (`src/ttyd/services/answer_generator.py`)

### What Triggers It
- Called after successful SQL execution for `TEXT_TO_SQL` intent
- Converts query results into natural language

### Trigger Point
```python
# In src/ttyd/routes/api.py - handle_ttyd_request()
# After SQL execution returns rows:
answer_generator = AnswerGenerator(openai_client)

# Streaming answer generation:
async for chunk in answer_generator.generate_answer_streaming(
    question=request.question,
    sql=sql_query,
    result_data=result_data,
):
    yield f"data: {json.dumps({'type': 'answer', 'content': chunk})}\n\n"
```

### Conditions
- Only triggered when:
  - Intent is `TEXT_TO_SQL`
  - SQL execution completes successfully
  - Query returns rows

### Input/Output
- **Input:** Question, SQL, and query result data (columns + rows)
- **Output:** Streaming natural language answer describing the results

---

## 6. Result Summarizer

**Service:** `ResultSummarizer` (`src/ttyd/services/result_summarizer.py`)

### What Triggers It
- Called to create conversation context for follow-up questions
- Extracts key findings from query results or answers

### Trigger Points

#### For TEXT_TO_SQL (from SQL results):
```python
# In src/ttyd/routes/api.py - handle_ttyd_request()
# After SQL execution, if thread_id is present:
if rows and request.thread_id:
    result_summarizer = ResultSummarizer(openai_client)
    result_summary = await result_summarizer.summarize_results(
        question=request.question,
        sql=sql_query,
        data=rows,
    )
```

#### For TILE_DATA/DASHBOARD_DATA (from answer text):
```python
# In src/ttyd/services/ttyd_orchestrator.py - _handle_request()
# After capability returns an answer:
if request.thread_id and result.answer:
    summarizer = ResultSummarizer(self.openai_client)
    result_summary = await summarizer.summarize_from_answer(
        question=request.question,
        answer_content=result.answer,
    )
```

### Conditions
- Only triggered when:
  - `thread_id` is present (conversation context)
  - Query returns results OR capability returns an answer

### Purpose
The summary is stored with the message for follow-up context. When the user asks "Why is that?" or "What about last month?", the system uses the result_summary to understand what "that" refers to.

---

## 7. Question Generator

**Service:** `QuestionGenerator` (`src/ttyd/services/question_generator.py`)

### What Triggers It
- Called by specific API endpoints, not part of the main question flow
- Generates suggested questions for users

### Trigger Points

#### Suggested Questions (new conversation):
```python
# In src/ttyd/routes/api.py
@router.get("/suggested-questions")
async def get_suggested_questions(...):
    question_generator = QuestionGenerator(openai_client, repository)
    questions = await question_generator.generate_suggested_questions(
        schema_context=schema_context,
        max_questions=5,
    )
```

#### Thread Recommendations (during conversation):
```python
# In src/ttyd/routes/api.py
@router.get("/thread/{thread_id}/recommendations")
async def get_thread_recommendations(...):
    question_generator = QuestionGenerator(openai_client, repository)
    questions = await question_generator.generate_thread_recommendations(
        thread_id=thread_id,
        max_questions=3,
    )
```

#### Instant Recommendations (quick suggestions):
```python
# In src/ttyd/routes/api.py  
@router.post("/instant-recommendations")
async def get_instant_recommendations(...):
    question_generator = QuestionGenerator(openai_client, repository)
    questions = await question_generator.generate_instant_recommendations(
        previous_questions=request.previous_questions,
        schema_context=schema_context,
        max_questions=3,
    )
```

### Methods

| Method | Trigger | Purpose |
|--------|---------|---------|
| `generate_suggested_questions` | `/suggested-questions` endpoint | Initial questions for new users |
| `generate_thread_recommendations` | `/thread/{id}/recommendations` endpoint | Follow-up questions based on conversation |
| `generate_instant_recommendations` | `/instant-recommendations` endpoint | Quick suggestions during typing |

---

## 8. Capabilities

### SQLCapability
**Trigger:** `TEXT_TO_SQL` intent
**Flow:** Schema Retrieval → SQL Generation → Validation → Execution

### TileDataCapability
**Trigger:** `TILE_DATA` intent OR tile context present
**Flow:** Tile lookup → Data retrieval → Answer generation

### DashboardDataCapability
**Trigger:** `DASHBOARD_DATA` intent OR dashboard context present
**Flow:** Dashboard lookup → Multi-tile aggregation → Answer generation

### RAGCapability
**Trigger:** `RAG` intent
**Flow:** Vector search → Context retrieval → LLM answer

### SimpleCapability
**Trigger:** `CONTEXT_EXPLANATION`, `GENERAL`, `DASHBOARD_INFO`, `SCHEMA_QUESTION`
**Flow:** Direct LLM response (no data lookup)

---

## Complete Request Flow

```
1. User sends question
       │
2. Intent Classification → Determines intent type
       │
3. Route to Capability based on intent
       │
       ├─→ TEXT_TO_SQL:
       │     │
       │     ├─ Schema Retrieval
       │     ├─ SQL Generation (reasoning → SQL)
       │     ├─ SQL Validation (syntax → schema → execution)
       │     ├─ Query Execution (via NATS → Foundation → Trino)
       │     ├─ Answer Generator (streaming)
       │     └─ Result Summarizer (for follow-up context)
       │
       ├─→ TILE_DATA / DASHBOARD_DATA:
       │     │
       │     ├─ Tile/Dashboard Retriever
       │     ├─ Direct data lookup
       │     ├─ Answer generation
       │     └─ Result Summarizer (from answer text)
       │
       ├─→ RAG:
       │     │
       │     ├─ Vector search (Qdrant)
       │     └─ LLM answer with context
       │
       └─→ SIMPLE (GENERAL, CONTEXT_EXPLANATION, etc.):
             │
             └─ Direct LLM response

4. Response streamed back to user
```

---

## Service Dependencies

```
                    ┌─────────────┐
                    │   OpenAI    │
                    │   Client    │
                    └─────┬───────┘
                          │
    ┌─────────────────────┼─────────────────────┐
    │                     │                     │
    ▼                     ▼                     ▼
┌────────────┐    ┌─────────────┐    ┌────────────────┐
│ Intent     │    │ SQL         │    │ Answer         │
│ Classifier │    │ Generator   │    │ Generator      │
└────────────┘    └─────────────┘    └────────────────┘
                          │                     
                          ▼                     
                  ┌─────────────┐        
                  │ SQL         │───────────────┐
                  │ Validator   │               │
                  └──────┬──────┘               │
                         │                      │
    ┌────────────────────┼──────────────────┐   │
    ▼                    ▼                  ▼   ▼
┌────────┐        ┌────────────┐     ┌──────────────┐
│ sqlglot│        │ Local      │     │ NATS Service │
│(syntax)│        │ Trino      │     │ (execution)  │
└────────┘        │ Validator  │     └──────┬───────┘
                  └────────────┘            │
                         │                  │
                         ▼                  ▼
                  ┌────────────┐     ┌────────────┐
                  │   Trino    │◄────│ Foundation │
                  │  (local)   │     │  Service   │
                  └────────────┘     └────────────┘
```

---

## Environment Variables

| Variable | Used By | Purpose |
|----------|---------|---------|
| `MX_OPENAI_API_KEY` | All LLM services | OpenAI API authentication |
| `MX_OPENAI_MODEL` | All LLM services | Model to use (default: gpt-4-turbo-preview) |
| `MX_AZURE_OPENAI_ENDPOINT` | All LLM services | Azure OpenAI endpoint (if using Azure) |
| `MX_AZURE_OPENAI_DEPLOYMENT_NAME` | All LLM services | Azure deployment name |
| `MX_LOCAL_TRINO_ENABLED` | SQLValidator | Enable local Trino validation |
| `MX_LOCAL_TRINO_HOST` | SQLValidator | Trino host for validation |
| `MX_LOCAL_TRINO_PORT` | SQLValidator | Trino port for validation |
| `DATABASE_URL` | Repository, TaskRegistry | PostgreSQL connection |
| `NATS_URL` | NATSService | NATS message broker |

---

## Test Coverage by Service

| Service | Direct Tests | Test File |
|---------|--------------|-----------|
| IntentClassifier | 74 tests | `test_intent_classifier_live.py` |
| SchemaRetriever | 20 tests | `test_schema_retriever_live.py` |
| SQLGenerator | 45 tests | `test_sql_generation_live.py` |
| SQLValidator | 17 tests | `test_sql_validation_live.py` |
| ResultSummarizer | 14 tests | `test_result_summarizer_live.py` |
| AnswerGenerator | 17 tests | `test_answer_generator_live.py` |
| QuestionGenerator | 13 tests | `test_question_generator_live.py` |
| TTYDOrchestrator | 39 tests | `test_orchestrator_live.py` |
