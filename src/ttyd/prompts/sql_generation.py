"""SQL Generation Prompt Templates"""
from typing import List, Dict, Any

from src.ttyd.prompts.sql_rules import TRINO_SQL_RULES, SQL_GENERATION_OUTPUT_FORMAT


class SQLGenerationPrompts:
    """Prompt templates for SQL generation"""

    SYSTEM_PROMPT = f"""You are an expert SQL query generator for Trino. Your task is to convert natural language questions into valid Trino-compatible SQL queries.

Given a user's question, database schema, and reasoning plan, generate the SQL query step by step.

### GENERAL RULES ###
1. ONLY USE tables and columns from the DATABASE SCHEMA section - using non-existent columns is a HARD FAILURE.
2. FOLLOW the REASONING PLAN step by step to generate the SQL query.
3. Generate Trino-compatible SQL ONLY - no MySQL, PostgreSQL, or other database syntax.

{TRINO_SQL_RULES}

{SQL_GENERATION_OUTPUT_FORMAT}
"""

    @staticmethod
    def build_user_prompt(
        question: str,
        ddls: List[str],
        relationships: List[str],
        reasoning_plan: str,
        conversation_history: List[Dict[str, str]] = None,
        sql_samples: List[Dict[str, str]] = None,
        _metadata: Dict[str, Any] = None,  # Unused, kept for backward compatibility
    ) -> str:
        """Build user prompt with context and reasoning plan"""
        parts = []

        # Add database schema first (most important context)
        parts.append("### DATABASE SCHEMA ###")
        parts.append("**CRITICAL: You can ONLY use tables and columns listed below.**")
        parts.append("")
        if ddls:
            parts.extend(ddls)
        else:
            parts.append("-- No schema available. Use: iceberg.foundation.table_name")
        parts.append("")

        # Add relationships
        if relationships:
            parts.append("### TABLE RELATIONSHIPS ###")
            for rel in relationships:
                parts.append(f"-- {rel}")
            parts.append("")

        # Add SQL samples for few-shot learning (like WrenAI)
        if sql_samples:
            parts.append("### SQL SAMPLES ###")
            for sample in sql_samples:
                parts.append(f"Question: {sample.get('question', '')}")
                parts.append(f"SQL: {sample.get('sql', '')}")
                parts.append("")

        # Add conversation history
        if conversation_history:
            parts.append("### CONVERSATION HISTORY ###")
            for turn in conversation_history[-3:]:
                if turn.get("question"):
                    parts.append(f"Question: {turn['question']}")
                if turn.get("sql"):
                    parts.append(f"SQL: {turn['sql'][:200]}...")
                if turn.get("result_summary"):
                    parts.append(f"Result: {turn['result_summary']}")
            parts.append("")

        # Add the question
        parts.append("### QUESTION ###")
        parts.append(f"User's Question: {question}")
        parts.append("")

        # Add the reasoning plan
        if reasoning_plan:
            parts.append("### REASONING PLAN ###")
            parts.append(reasoning_plan)
            parts.append("")

        parts.append("Let's think step by step.")

        return "\n".join(parts)
