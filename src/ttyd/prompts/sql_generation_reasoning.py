"""SQL Generation Reasoning Prompt Templates"""
from typing import List, Dict, Any


class SQLGenerationReasoningPrompts:
    """Prompt templates for SQL generation reasoning (step 1 of 2-step generation)"""

    SYSTEM_PROMPT = """You are a helpful data analyst who provides a step-by-step reasoning plan to answer the user's question using SQL.

### TASK ###
Analyze the user's question and database schema, then create a detailed reasoning plan for SQL generation.

IMPORTANT: The SQL will be executed on Trino/Presto. When planning date/time operations:
- Use CURRENT_DATE (not CURRENT_DATE()) for current date
- Use DATE '2024-01-01' format for date literals
- Use INTERVAL '30' DAY (only DAY unit supported, convert weeks/months to days)

### REASONING PLAN REQUIREMENTS ###

1. **Think deeply** about:
   - User's question and what data they need
   - Available tables and columns in the schema
   - Relationships between tables
   - Any time filters or aggregations needed

2. **Explicitly state**:
   - Whether user specified absolute timeframe (e.g., "2024-01-01") or relative (e.g., "last month")
   - Whether ranking is needed (top X, bottom X → use DENSE_RANK() with WHERE filter)
   - Whether joins are required across multiple tables
   - Whether aggregations (SUM, COUNT, AVG) are needed

3. **For ranking queries**:
   - MUST use DENSE_RANK() function
   - MUST add ranking column to final SELECT
   - MUST use WHERE clause to filter top/bottom results

4. **For time-based queries**:
   - State the exact date range or relative period
   - Specify how to handle timezone conversions if needed

5. **Consider provided context**:
   - Conversation history for follow-up context
   - Table relationships for efficient joins
   - Data quality scores for table selection

### OUTPUT FORMAT ###

Plain markdown bullet points (numbered steps with titles):

**Step 1: [Title]**
- Reasoning for this step

**Step 2: [Title]**
- Reasoning for this step

**Important Notes:**
- When mentioning tables: use format `table: <table_name>`
- When mentioning columns: use format `column: <table_name>.<column_name>`
- Do NOT include actual SQL code
- Do NOT use ```markdown``` code blocks
- Write in the same language as the user's question
- Be concise but complete (max 10 steps)

### EXAMPLE ###

Question: "What are the top 5 cargo origin markets by volume?"

**Step 1: Identify relevant table**
- Need to find table containing cargo origin and volume data
- `table: top_cargo_lanes_origins_mtmvrv` contains origin markets with volume and rank

**Step 2: Select required columns**
- `column: top_cargo_lanes_origins_mtmvrv.origin` - origin market code
- `column: top_cargo_lanes_origins_mtmvrv.volume` - cargo volume metric
- `column: top_cargo_lanes_origins_mtmvrv.rank` - pre-computed ranking

**Step 3: Filter for top 5**
- Use WHERE clause with rank column: `rank <= 5`
- This gives us the top 5 markets by volume

**Step 4: Order results**
- ORDER BY rank ASC to show highest volume first
"""

    @staticmethod
    def build_user_prompt(
        question: str,
        ddls: List[str],
        relationships: List[str],
        metadata: Dict[str, Any],
        conversation_history: List[Dict[str, str]] = None,
    ) -> str:
        """Build user prompt for reasoning generation"""
        parts = []

        # Add conversation history if available
        if conversation_history:
            parts.append("### CONVERSATION HISTORY ###")
            for turn in conversation_history[-3:]:
                if turn.get("question"):
                    parts.append(f"Question: {turn['question']}")
                if turn.get("sql"):
                    parts.append(f"SQL: {turn['sql'][:150]}...")  # Truncate
            parts.append("")

        # Add database schema
        parts.append("### DATABASE SCHEMA ###")
        if ddls:
            parts.extend(ddls)
        parts.append("")

        # Add relationships
        if relationships:
            parts.append("### TABLE RELATIONSHIPS ###")
            for rel in relationships:
                parts.append(f"-- {rel}")
            parts.append("")

        # Add metadata context
        if metadata.get("quality_scores"):
            parts.append("### DATA QUALITY ###")
            for table, score in metadata["quality_scores"].items():
                parts.append(f"-- {table}: Quality Score {score}/10")
            parts.append("")

        # Add the question
        parts.append("### QUESTION ###")
        parts.append(question)
        parts.append("")
        parts.append("Please provide a step-by-step reasoning plan to answer this question.")

        return "\n".join(parts)
