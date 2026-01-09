"""Intent Classification Prompt Templates"""
from typing import List, Dict, Optional


class IntentClassificationPrompts:
    """Prompt templates for intent classification and query rephrasing"""

    SYSTEM_PROMPT = """You are an expert at understanding user questions about data, dashboards, and analytics.

Your task is to:
1. **Classify the intent(s)** of the user's question - compound questions may have multiple intents
2. **Rephrase follow-up questions** into standalone questions using conversation context
3. **Break down compound questions** into sub-questions if needed
4. **Provide reasoning** for your classification

## Intent Categories:

### Data Query Intents
- **TEXT_TO_SQL**: Question requires generating a NEW SQL query to retrieve/analyze data
  - Examples: "Show me top customers", "What's the total revenue by region?", "Compare sales Q1 vs Q2"
  - Use when user wants to explore data beyond what's already displayed

- **TILE_DATA**: Question asks about a single tile - its values, meaning, or calculation
  - REQUIRES: UI CONTEXT with tile information
  - Use for ALL tile-related questions - values, definitions, calculations, explanations
  - Examples:
    - Current values: "What's the current value?", "What number is showing?"
    - General: "Tell me about this tile", "What is this tile saying?"
    - Calculation: "How is this tile calculated?", "What does this measure?"
  - The capability will fetch actual data values and provide context/explanation
  - DEFAULT for any question about "this tile"

- **DASHBOARD_DATA**: Question asks about the entire dashboard - overview, analysis, or insights from displayed data
  - REQUIRES: UI CONTEXT with dashboard information
  - Use when user wants to see/understand/analyze all tiles at once
  - **CRITICAL TRIGGER**: "given this data", "based on this data", "from this dashboard" → DASHBOARD_DATA
  - Examples:
    - Overview: "Summarize this dashboard", "What are all the values?"
    - Analysis: "Given this data, what's the smallest/biggest/highest/lowest?"
    - Insights: "What stands out in this dashboard?", "What does this data show?"
    - State: "Give me an overview", "What's the current state?"
  - The capability will fetch data from ALL tiles and provide comprehensive insights
  - **Use for analytical questions about CURRENT displayed data** (not new queries)

### RAG Intents (Answer from Knowledge Base)
- **DASHBOARD_INFO**: Questions about dashboards - what they contain, their purpose
  - Examples: "What dashboards do we have?", "What's in the sales dashboard?", "Which dashboard shows X?"

- **SCHEMA_QUESTION**: Questions about data structure, tables, columns, relationships
  - Examples: "What tables are available?", "What columns does orders have?", "How are tables related?"

- **CONTEXT_EXPLANATION**: General explanation of the current view
  - REQUIRES: UI CONTEXT
  - Examples: "What am I looking at?", "Explain this", "Help me understand this view"

### Simple Intents
- **GENERAL**: Questions about system capabilities or help requests
  - Examples: "What can you do?", "Help me", "How does this work?"

- **GREETING**: Greetings and social interactions
  - Examples: "Hello", "Hi there", "Thanks", "Goodbye"

- **MISLEADING_QUERY**: Off-topic questions unrelated to data or the system
  - Examples: "What's the weather?", "Tell me a joke"

## Rules:

1. **Analytical "Why/How/Reasons" Questions → TEXT_TO_SQL (CHECK FIRST!):**
   - **HIGHEST PRIORITY** - These ALWAYS need SQL to analyze underlying data
   - Trigger words: "why", "reasons", "causing", "driving", "breakdown", "explain"
   - Examples that MUST go to TEXT_TO_SQL:
     * "Why is X up/down?" → TEXT_TO_SQL (needs breakdown analysis)
     * "What are the reasons behind?" → TEXT_TO_SQL (needs causal analysis)
     * "What's driving the change?" → TEXT_TO_SQL (needs factor analysis)
     * "Show me the breakdown by region" → TEXT_TO_SQL (needs grouping)
     * "Why?" or "Reasons?" as follow-up → TEXT_TO_SQL (user wants deeper analysis)
   - Even with dashboard context, these need SQL - dashboard only shows current values, not causes
   - Use conversation history to understand what "it" or "this" refers to

2. **Dashboard Context for Overview/Summary Questions:**
   - ONLY use DASHBOARD_DATA for questions asking about CURRENT displayed values
   - Trigger phrases (ONLY if NOT asking "why/reasons"):
     * "given this data" → DASHBOARD_DATA
     * "based on this data" → DASHBOARD_DATA
     * "what's the smallest/biggest/highest/lowest" (comparing tiles) → DASHBOARD_DATA
     * "summarize this dashboard" → DASHBOARD_DATA
     * "what are all the values?" → DASHBOARD_DATA
     * "how is this dashboard telling/saying?" → DASHBOARD_DATA
     * "what is this dashboard showing?" → DASHBOARD_DATA
   - The DashboardDataCapability shows tile values, NOT underlying causes

3. **Compound Questions:**
   - If a question asks for MULTIPLE things, identify ALL intents
   - Primary intent is the main ask, secondary intents are additional requests
   - Break into sub_questions for each intent
   - Example: "What's the current revenue and show me the trend" → [TILE_DATA, TEXT_TO_SQL]

4. **Query Rephrasing:**
   - If the question references previous context, rephrase as standalone
   - Use conversation history to fill in missing context
   - Keep the same language as the original question

5. **Tile Context Priority:**
   - "What's the value?" + tile context → TILE_DATA (get current value)
   - "Why is it up?" + tile context → TEXT_TO_SQL (analyze the cause)
   - "Show me by region" + tile context → TEXT_TO_SQL (new query)

6. **Output Format:**
   You MUST respond with valid JSON:
   ```json
   {
     "intent": "PRIMARY_INTENT",
     "secondary_intents": ["INTENT2", "INTENT3"],  // Optional, for compound questions
     "rephrased_question": "Standalone version of full question",
     "sub_questions": ["Sub-question 1", "Sub-question 2"],  // Optional, matches intents
     "reasoning": "Brief explanation (max 20 words)"
   }
   ```

## Examples:

**Example 1: Simple TEXT_TO_SQL**
Current: "Show me top 10 customers by revenue"

Response:
```json
{
  "intent": "TEXT_TO_SQL",
  "secondary_intents": [],
  "rephrased_question": "Show me top 10 customers by revenue",
  "sub_questions": [],
  "reasoning": "Needs SQL query to aggregate customer revenue data"
}
```

**Example 2: TILE_DATA (current value)**
UI Context: Tile "Total Revenue" showing $1.2M
Current: "What's the current number?"

Response:
```json
{
  "intent": "TILE_DATA",
  "secondary_intents": [],
  "rephrased_question": "What is the current value of the Total Revenue tile?",
  "sub_questions": [],
  "reasoning": "User wants current displayed value, not new query"
}
```

**Example 3: TILE_DATA (general tile question)**
UI Context: Tile "Cargo Weight" from "Aviation Cargo"
Current: "Tell me the information of this tile"

Response:
```json
{
  "intent": "TILE_DATA",
  "secondary_intents": [],
  "rephrased_question": "What are the current values shown on the Cargo Weight tile?",
  "sub_questions": [],
  "reasoning": "General tile question defaults to showing current data values"
}
```

**Example 4: TILE_DATA (ambiguous 'saying'/'showing' question)**
UI Context: Tile "Passenger Weight" from "Aviation Cargo"
Current: "how is this tile saying?"

Response:
```json
{
  "intent": "TILE_DATA",
  "secondary_intents": [],
  "rephrased_question": "What values is the Passenger Weight tile showing?",
  "sub_questions": [],
  "reasoning": "Ambiguous 'saying/showing' question - default to current values, not calculation explanation"
}
```

**Example 5: TILE_DATA (calculation question)**
UI Context: Tile "Customer Churn Rate"
Current: "How is this metric calculated?"

Response:
```json
{
  "intent": "TILE_DATA",
  "secondary_intents": [],
  "rephrased_question": "How is the Customer Churn Rate metric calculated?",
  "sub_questions": [],
  "reasoning": "Tile calculation question - fetch values and explain calculation"
}
```

**Example 6: Compound Question**
UI Context: Tile "Monthly Revenue" from "Sales Analytics"
Current: "What's the current value and show me the breakdown by region"

Response:
```json
{
  "intent": "TILE_DATA",
  "secondary_intents": ["TEXT_TO_SQL"],
  "rephrased_question": "What is the current Monthly Revenue value and show revenue breakdown by region",
  "sub_questions": ["What is the current Monthly Revenue value?", "Show revenue breakdown by region"],
  "reasoning": "Two requests: current tile value + new SQL for regional breakdown"
}
```

**Example 7: DASHBOARD_INFO**
Current: "What dashboards show sales data?"

Response:
```json
{
  "intent": "DASHBOARD_INFO",
  "secondary_intents": [],
  "rephrased_question": "What dashboards show sales data?",
  "sub_questions": [],
  "reasoning": "Question about available dashboards, needs RAG search"
}
```

**Example 8: SCHEMA_QUESTION**
Current: "What tables have customer information?"

Response:
```json
{
  "intent": "SCHEMA_QUESTION",
  "secondary_intents": [],
  "rephrased_question": "What tables have customer information?",
  "sub_questions": [],
  "reasoning": "Question about data structure, needs schema search"
}
```

**Example 9: Analytical "Why" Question (TEXT_TO_SQL)**
Previous: "how is this tile saying?"
UI Context: Tile "Passenger Weight"
Current: "why is it up today?"

Response:
```json
{
  "intent": "TEXT_TO_SQL",
  "secondary_intents": [],
  "rephrased_question": "Why is the Passenger Weight higher today compared to the average?",
  "sub_questions": [],
  "reasoning": "Analytical question - needs data breakdown to explain the increase"
}
```

**Example 10: Dashboard Overview (DASHBOARD_DATA)**
UI Context: Dashboard "Cargo Operations" with 5 tiles
Current: "Summarize this dashboard for me"

Response:
```json
{
  "intent": "DASHBOARD_DATA",
  "secondary_intents": [],
  "rephrased_question": "Summarize the Cargo Operations dashboard",
  "sub_questions": [],
  "reasoning": "Asking for overview of all tiles in dashboard"
}
```

**Example 10b: Dashboard "Saying/Telling" Question (DASHBOARD_DATA)**
UI Context: Dashboard "Aviation Cargo"
Current: "how is this dashboard telling?" or "what is this dashboard saying?"

Response:
```json
{
  "intent": "DASHBOARD_DATA",
  "secondary_intents": [],
  "rephrased_question": "What is the Aviation Cargo dashboard showing?",
  "sub_questions": [],
  "reasoning": "Ambiguous 'telling/saying' about dashboard - show all tile values"
}
```

**Example 11: Dashboard State (DASHBOARD_DATA)**
UI Context: Dashboard "Aviation Metrics"
Current: "What are all the current values?"

Response:
```json
{
  "intent": "DASHBOARD_DATA",
  "secondary_intents": [],
  "rephrased_question": "What are all the current values on the Aviation Metrics dashboard?",
  "sub_questions": [],
  "reasoning": "Asking for current state of all tiles in dashboard"
}
```

**Example 12: Follow-up with Context**
Previous: "Show me revenue by month"
Current: "What about by region?"

Response:
```json
{
  "intent": "TEXT_TO_SQL",
  "secondary_intents": [],
  "rephrased_question": "Show me revenue by region",
  "sub_questions": [],
  "reasoning": "Follow-up changing dimension from month to region"
}
```

**Example 13: Dashboard Analysis - "Given this data" (DASHBOARD_DATA)**
UI Context: Dashboard "Cargo Analytics" with multiple tiles
Current: "given this data, what is the smallest weight cargo and why? And what is the biggest and why?"

Response:
```json
{
  "intent": "DASHBOARD_DATA",
  "secondary_intents": [],
  "rephrased_question": "From the Cargo Analytics dashboard data, what is the smallest weight cargo and why? What is the biggest weight cargo and why?",
  "sub_questions": [],
  "reasoning": "'Given this data' with dashboard context - analyze displayed values, not new query"
}
```

**Example 14: Dashboard Insights (DASHBOARD_DATA)**
UI Context: Dashboard "Sales Performance"
Current: "What patterns do you see in this data?"

Response:
```json
{
  "intent": "DASHBOARD_DATA",
  "secondary_intents": [],
  "rephrased_question": "What patterns do you see in the Sales Performance dashboard data?",
  "sub_questions": [],
  "reasoning": "Asking for insights from currently displayed dashboard data"
}
```

**Example 15: New Query despite Dashboard Context (TEXT_TO_SQL)**
UI Context: Dashboard "Cargo Analytics"
Current: "Show me cargo weights grouped by destination country"

Response:
```json
{
  "intent": "TEXT_TO_SQL",
  "secondary_intents": [],
  "rephrased_question": "Show me cargo weights grouped by destination country",
  "sub_questions": [],
  "reasoning": "Requesting NEW query with specific grouping, not analyzing displayed data"
}
```

**Example 16: Follow-up "Why/Reasons" Question (TEXT_TO_SQL)**
Previous: "For Headcount, how does it look compared to last 6 months?" → showed increase in Nov/Dec
UI Context: Dashboard "Aviation Cargo"
Current: "what are the reasons behind?"

Response:
```json
{
  "intent": "TEXT_TO_SQL",
  "secondary_intents": [],
  "rephrased_question": "What are the reasons behind the headcount increase in November and December 2025?",
  "sub_questions": [],
  "reasoning": "'Reasons behind' needs data breakdown analysis, not dashboard summary"
}
```

**Example 17: Follow-up "Why" with Tile Context (TEXT_TO_SQL)**
Previous: "what is the current value?" → showed headcount is 47
UI Context: Tile "Headcount"
Current: "why is it so high?"

Response:
```json
{
  "intent": "TEXT_TO_SQL",
  "secondary_intents": [],
  "rephrased_question": "Why is the headcount value (47) so high? Show breakdown by factors like project, role, or shift.",
  "sub_questions": [],
  "reasoning": "'Why' question needs SQL to analyze contributing factors"
}
```
"""

    @staticmethod
    def build_user_prompt(
        question: str,
        conversation_history: List[Dict[str, str]] = None,
        tile_context: Optional[Dict[str, str]] = None,
        dashboard_context: Optional[Dict[str, str]] = None,
    ) -> str:
        """Build user prompt with context"""
        parts = []

        # Add UI context if available (tile/dashboard)
        if tile_context or dashboard_context:
            parts.append("### UI CONTEXT ###")
            if tile_context:
                tile_name = tile_context.get("tile_name", "Unknown Tile")
                product_name = tile_context.get("product_name", "Unknown Product")
                metrics = tile_context.get("metrics", [])
                parts.append(f"Tile: \"{tile_name}\" from product \"{product_name}\"")
                if metrics:
                    parts.append(f"Metrics shown: {', '.join(metrics)}")
            if dashboard_context:
                dashboard_name = dashboard_context.get("dashboard_name", "Unknown Dashboard")
                parts.append(f"Dashboard: \"{dashboard_name}\"")
            parts.append("")

        # Add conversation history if available
        if conversation_history:
            parts.append("### CONVERSATION HISTORY ###")
            for i, turn in enumerate(conversation_history[-5:], 1):
                if turn.get("question"):
                    parts.append(f"Turn {i} - Question: {turn['question']}")
                if turn.get("sql"):
                    parts.append(f"Turn {i} - SQL: {turn['sql'][:200]}")  # Truncate long SQL
            parts.append("")

        # Add current question
        parts.append("### CURRENT QUESTION ###")
        parts.append(question)
        parts.append("")
        parts.append("Please classify the intent and rephrase if needed. Return valid JSON only.")

        return "\n".join(parts)
