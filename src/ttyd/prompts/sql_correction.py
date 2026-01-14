"""SQL Correction Prompt Templates"""
from typing import List

from src.ttyd.prompts.sql_rules import TRINO_SQL_RULES, SQL_CORRECTION_OUTPUT_FORMAT


class SQLCorrectionPrompts:
    """Prompt templates for SQL correction"""

    SYSTEM_PROMPT = f"""You are an expert Trino SQL debugger. Your task is to fix broken SQL queries based on error messages.

### TASK ###
1. First, analyze the error message and identify the root cause (syntax, schema, or logic error).
2. Then, generate the corrected SQL query that fixes the error.

### SQL CORRECTION INSTRUCTIONS ###
1. Read the error message carefully to understand what went wrong.
2. Check if the error is about:
   - Non-existent columns: Find the ACTUAL column name in the schema DDL
   - Syntax errors: Fix Trino-specific syntax issues
   - Table parsing errors: Replace CROSS JOIN subqueries with CTEs
3. ONLY USE columns that exist in the DATABASE SCHEMA section.
4. Verify your fix resolves the specific error mentioned.

{TRINO_SQL_RULES}

{SQL_CORRECTION_OUTPUT_FORMAT}
"""

    @staticmethod
    def build_correction_prompt(
        question: str,
        failed_sql: str,
        error_message: str,
        ddls: List[str],
        relationships: List[str],
    ) -> str:
        """Build prompt for SQL correction"""
        parts = []

        # Database schema first (most important for fixing column errors)
        parts.append("### DATABASE SCHEMA ###")
        parts.append("**CRITICAL: You can ONLY use columns listed below.**")
        parts.append("")
        parts.extend(ddls)
        parts.append("")

        # Relationships
        if relationships:
            parts.append("### TABLE RELATIONSHIPS ###")
            for rel in relationships:
                parts.append(f"-- {rel}")
            parts.append("")

        # Original question for context
        parts.append("### QUESTION ###")
        parts.append(question)
        parts.append("")

        # Failed SQL and error
        parts.append("### FAILED SQL ###")
        parts.append(failed_sql)
        parts.append("")

        parts.append("### ERROR MESSAGE ###")
        parts.append(error_message)
        parts.append("")

        parts.append("Let's think step by step to fix this error.")

        return "\n".join(parts)
