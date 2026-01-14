# TTYD - Talk To Your Data

Natural language to SQL module. Converts user questions into SQL queries using:
- MDL (Model Definition Language) for semantic layer
- Qdrant for vector-based schema retrieval
- OpenAI GPT-4 for SQL generation

## Architecture

```
User Question
      │
      ▼
┌─────────────┐     ┌──────────────┐
│  Orchestrator│────▶│Intent Classifier│
└─────────────┘     └──────────────┘
      │                    │
      ▼                    ▼
┌─────────────┐     ┌──────────────┐
│ Capability  │◀────│  IntentType  │
│  Registry   │     └──────────────┘
└─────────────┘
      │
      ▼
┌─────────────────────────────────────┐
│           Capabilities              │
├─────────────────────────────────────┤
│ SQLCapability      → TEXT_TO_SQL    │
│ TileDataCapability → TILE_DATA      │
│ DashboardDataCap.  → DASHBOARD_DATA │
│ RAGCapability      → INFO/SCHEMA    │
│ SimpleCapability   → GREETING       │
└─────────────────────────────────────┘
```

## Directory Structure

```
ttyd/
├── capabilities/    # Intent handlers (pluggable)
├── context/         # Request context (tile, dashboard, conversation)
├── database/        # Thread/MDL persistence
├── domain/          # Domain-specific rules (aviation, logistics)
├── models/          # Request/response models, MDL schema
├── prompts/         # LLM prompt templates
├── routes/          # FastAPI endpoints
└── services/        # Core services (schema retrieval, SQL gen, validation)
```

## Key Components

### Orchestrator ([services/ttyd_orchestrator.py](services/ttyd_orchestrator.py))
Main entry point. Coordinates MDL indexing, intent classification, and capability routing.

### Capabilities ([capabilities/](capabilities/))
Pluggable handlers for different intents:
- `SQLCapability`: Text-to-SQL generation with validation
- `TileDataCapability`: Fetch current tile values
- `DashboardDataCapability`: Fetch all dashboard tile values
- `RAGCapability`: Answer questions from indexed knowledge
- `SimpleCapability`: Greetings and off-topic handling

### Context ([context/models.py](context/models.py))
Rich context object (`TTYDContext`) carries:
- User/organization info
- Dashboard/tile location
- Conversation history
- Relevant products and tables

### Services
- `SchemaRetriever`: Vector search for relevant tables
- `SQLGenerator`: LLM-based SQL generation
- `SQLValidator`: Syntax and semantic validation via Trino
- `IntentClassifier`: Route questions to capabilities
- `VectorIndexer`: Index MDL into Qdrant

## Usage

```python
orchestrator = TTYDOrchestrator(session, nats, qdrant, openai)

# Ensure schema is indexed
await orchestrator.ensure_mdl_indexed(user, organization)

# Ask a question (streaming)
async for event in orchestrator.ask_question_streaming(user, org, request):
    print(event)
```

## Intent Types

| Intent | Description | Capability |
|--------|-------------|------------|
| `TEXT_TO_SQL` | Convert question to SQL | SQLCapability |
| `TILE_DATA` | Get current tile values | TileDataCapability |
| `DASHBOARD_DATA` | Get all dashboard values | DashboardDataCapability |
| `DASHBOARD_INFO` | Questions about dashboards | RAGCapability |
| `SCHEMA_QUESTION` | Questions about data structure | RAGCapability |
| `GREETING` | Social interactions | SimpleCapability |
| `MISLEADING` | Off-topic questions | SimpleCapability |
