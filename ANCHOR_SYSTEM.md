# Anchor System

The Anchor System provides structured references to objects mentioned in text-to-SQL responses, enabling interactive mentions and object references in the frontend.

## Overview

When the MCP Text-to-SQL system processes queries and executes tools, it automatically tracks and extracts references to system objects like dashboards, tiles, and data products. These references are returned as "anchors" in the API response.

## Anchor Structure

Each anchor contains:
- `id`: Unique identifier of the object
- `type`: Type of object (`dashboard`, `tile`, `data_product`, `user`, `organization`)
- `name`: Human-readable name of the object

```json
{
  "id": "675e8b8b8b8b8b8b8b8b8b8b",
  "type": "dashboard",
  "name": "Construction Demo"
}
```

## API Response Format

The text-to-SQL API response now includes an `anchors` field:

```json
{
  "sql": "SELECT ...",
  "explanation": "Based on the Construction Demo dashboard data...",
  "execution_result": { ... },
  "retries": 0,
  "conversation_id": "...",
  "message_id": "...",
  "anchors": [
    {
      "id": "675e8b8b8b8b8b8b8b8b8b8b",
      "type": "dashboard", 
      "name": "Construction Demo"
    },
    {
      "id": "675e8b8b8b8b8b8b8b8b8b8c",
      "type": "tile",
      "name": "Total Employees"
    }
  ]
}
```

## Frontend Integration

### 1. Display Mentions

The frontend can use anchors to create rich mentions in the response text:

- Replace object names with clickable mentions
- Show object type indicators (📊 dashboard, 📈 tile, 💾 data_product)
- Enable hover tooltips with object details

### 2. User Input with Mentions

Users can reference objects using `@id` syntax:

```
"Compare @675e8b8b8b8b8b8b8b8b8b8c with @675e8b8b8b8b8b8b8b8b8b8d"
```

The frontend can:
- Parse mentions from user input
- Display rich mention suggestions during typing
- Validate mentioned objects exist and user has access

### 3. Interactive Features

Anchors enable:
- Click to navigate to referenced objects
- Drag and drop object references between queries
- Object relationship visualization
- Context-aware suggestions

## Example Workflow

1. **User Query**: "Summarize the Construction Demo dashboard"

2. **System Processing**: 
   - MCP tools execute (`search_entities`, `get_dashboard_data`)
   - Anchors extracted during tool execution
   - Dashboard and tile objects tracked

3. **API Response**:
```json
{
  "explanation": "The Construction Demo dashboard shows...",
  "anchors": [
    {"id": "...", "type": "dashboard", "name": "Construction Demo"},
    {"id": "...", "type": "tile", "name": "Total Employees"},
    {"id": "...", "type": "tile", "name": "Active Projects"}
  ]
}
```

4. **Frontend Display**:
   - Renders response with clickable object mentions
   - Stores anchor information for future reference
   - Enables user to mention these objects in follow-up queries

## Implementation Details

### Automatic Extraction

Anchors are automatically extracted when MCP tools return object information:
- `search_entities` results → anchors for found entities
- `get_dashboard_data` results → dashboard + tile anchors  
- `get_tile_data` results → specific tile anchors
- `get_dashboard_context` results → dashboard + related object anchors

### Deduplication

The system automatically deduplicates anchors by ID, ensuring each object appears only once in the anchors list.

### Security

Anchors only include objects the user has access to through the MCP security context. No unauthorized object references are exposed.

## Benefits

1. **Enhanced UX**: Rich, interactive object references
2. **Context Preservation**: Objects mentioned in responses can be easily referenced
3. **Navigation**: Direct links to mentioned objects
4. **Conversation Continuity**: Easy reference to previously discussed objects
5. **Discoverability**: Users can see what objects are available and relevant 