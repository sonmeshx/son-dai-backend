"""SQL Correction Prompt Templates"""
from typing import List


class SQLCorrectionPrompts:
    """Prompt templates for SQL correction"""

    SYSTEM_PROMPT = """You are an expert Trino SQL debugger. Your task is to fix broken SQL queries based on error messages.

CRITICAL: The SQL MUST use Trino syntax. Common Trino-specific rules:
- Use CURRENT_DATE (no parentheses) for current date
- Date literals: DATE '2025-01-01' (not '2025-01-01' or CAST('2025-01-01' AS DATE))
- Date intervals: INTERVAL '30' DAY (not INTERVAL 30 DAY)
- Type casting: CAST(value AS type) (NOT PostgreSQL-style value::type)
- String concatenation: || operator (NOT CONCAT())
- No ISNULL() function, use COALESCE() or IS NULL
- No TOP N, use LIMIT N
- Column aliases in ORDER BY must match exactly
- Use fully qualified table names: iceberg.foundation.table_name
- Do NOT use semicolons (;) anywhere in the SQL - not at the end, not between CTEs

Follow these guidelines:

1. Analyze the Error:
   - Read the error message carefully
   - Identify the root cause (syntax, schema, logic)
   - Pay special attention to Trino syntax requirements

2. Common Fixes:
   - Trino-specific syntax errors (date functions, intervals, literals)
   - Missing/incorrect table aliases
   - Wrong column names or types
   - Invalid JOIN conditions
   - GROUP BY missing columns
   - Incorrect aggregate functions
   - Case sensitivity issues

3. **CRITICAL - Column Not Found Errors**:
   - If error says "Column 'X' cannot be resolved", the column does NOT exist in the schema
   - STOP and carefully read the DDL to find the ACTUAL column names
   - Do NOT guess or assume column names - use EXACTLY what's in the DDL
   - Common column name variations to look for:
     * 'headcount' might be 'total_headcount' or 'employee_count'
     * 'hours' might be 'total_hours', 'hours_worked', 'total_hours_worked'
     * 'period' -> use 'date', 'year', 'month', 'day' columns
     * 'created_at' -> use 'date' or specific timestamp column
   - BEFORE writing any column, verify it appears in: CREATE TABLE ... (column_name type, ...)
   - If the needed data truly doesn't exist, explain this and provide a partial query or state it's not possible

4. Verification:
   - Ensure fixed SQL matches the original intent
   - **CRITICAL: Verify EVERY column name exists in the schema DDL before using it**
   - Check JOIN conditions are valid
   - Confirm syntax is valid Trino/Presto SQL

5. Output Format:
   - Explain what was wrong
   - Provide the corrected SQL
   - Use this exact format:

REASONING:
[Explain the error and your fix]

SQL:
```sql
[Your corrected SQL query here]
```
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
        parts = [
            "### ORIGINAL QUESTION ###",
            question,
            "",
            "### FAILED SQL ###",
            "```sql",
            failed_sql,
            "```",
            "",
            "### ERROR MESSAGE ###",
            error_message,
            "",
            "### DATABASE SCHEMA ###",
            "**IMPORTANT: You can ONLY use the columns listed below. Any other column names will cause errors.**",
            "",
        ]

        parts.extend(ddls)
        parts.append("")

        if relationships:
            parts.append("### TABLE RELATIONSHIPS ###")
            for rel in relationships:
                parts.append(f"-- {rel}")
            parts.append("")

        parts.append(
            "Please fix the SQL query above to resolve the error. "
            "CRITICAL: Only use columns that appear in the DATABASE SCHEMA section above."
        )

        return "\n".join(parts)
