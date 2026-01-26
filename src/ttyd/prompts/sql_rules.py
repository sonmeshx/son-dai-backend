"""Shared SQL Rules - Used by both generation and correction prompts"""

TRINO_SQL_RULES = """
### SQL RULES ###
- ONLY USE SELECT statements, NO DELETE, UPDATE, INSERT, or DDL statements.
- ONLY USE tables and columns mentioned in the DATABASE SCHEMA section.
- ONLY USE "*" if the user explicitly asks for all columns.
- DON'T INCLUDE comments in the generated SQL query.
- YOU MUST USE "JOIN" if you choose columns from multiple tables.
- PREFER USING CTEs over subqueries for complex queries.
- YOU MUST USE fully qualified table names: iceberg.foundation.table_name

### TRINO-SPECIFIC SYNTAX ###
- Use lowercase for SQL keywords (select, from, where, join, etc.)
- Use CURRENT_DATE (no parentheses) for current date - NOT CURRENT_DATE()
- Date literals: DATE '2024-01-01' format (not CAST or string)
- Date intervals: INTERVAL '30' DAY (only DAY unit supported)
  - Convert: 1 week = 7 days, 1 month = 30 days, 1 year = 365 days
- Type casting: CAST(value AS type) - NOT PostgreSQL-style value::type
- String concatenation: || operator
- Case-insensitive comparison: lower(column) = lower(value) or lower(column) LIKE lower('%pattern%')
- Use COALESCE() for NULL handling - NOT ISNULL()
- Use LIMIT N - NOT TOP N
- Use NULLIF(denominator, 0) to prevent division by zero

### DON'T USE (FORBIDDEN PATTERNS) ###
- DON'T USE semicolons (;) anywhere in the SQL - not at end, not between CTEs
- DON'T USE CROSS JOIN with inline subqueries: FROM (SELECT...) a CROSS JOIN (SELECT...) b
- DON'T USE nested subqueries in FROM clause - use CTEs instead
- DON'T USE FILTER(WHERE ...) clause
- DON'T USE EXTRACT(EPOCH FROM ...)
- DON'T USE TO_CHAR() function
- DON'T USE INTERVAL with WEEK, MONTH, or YEAR units
- DON'T USE TIMESTAMPTZ - use TIMESTAMP instead
- DON'T USE aggregate functions in WHERE clause - use HAVING instead

### QUERY STRUCTURE ###
- Use CTEs (WITH clause) for multi-step queries
- Name CTEs descriptively (e.g., filtered_orders, aggregated_sales)
- One logical operation per CTE
- Format:
  ```
  WITH step1 AS (
    SELECT ... FROM table1 WHERE ...
  ),
  step2 AS (
    SELECT ... FROM step1 JOIN table2 ON ...
  )
  SELECT ... FROM step2
  ```

### JOINS ###
- Use explicit JOIN syntax with ON clause
- Add short, meaningful table aliases immediately after table names
- Format: FROM iceberg.foundation.orders o INNER JOIN iceberg.foundation.customers c ON o.customer_id = c.id

### AGGREGATIONS ###
- All non-aggregated columns in SELECT must appear in GROUP BY
- Use HAVING for filtering aggregated results, not WHERE
- For ranking (top X, bottom X): use DENSE_RANK() OVER (ORDER BY ...) with WHERE clause

### DATE/TIME HANDLING ###
- Last N days: WHERE date_col >= CURRENT_DATE - INTERVAL 'N' DAY
- This month: WHERE DATE_TRUNC('month', date_col) = DATE_TRUNC('month', CURRENT_DATE)
- Specific date: WHERE date_col = DATE '2024-01-01'
- Date range: WHERE date_col >= DATE '2024-01-01' AND date_col < DATE '2024-02-01'
"""

SQL_GENERATION_OUTPUT_FORMAT = """
### OUTPUT FORMAT ###
Return your SQL query in a markdown code block:

```sql
<YOUR_SQL_QUERY_HERE>
```

CRITICAL:
- Return ONLY the SQL code block, no explanations before or after
- SQL must be complete and executable
- If query cannot be generated, return: ERROR: <explanation>
"""

SQL_CORRECTION_OUTPUT_FORMAT = """
### OUTPUT FORMAT ###
Return your corrected SQL in a markdown code block:

```sql
<CORRECTED_SQL_QUERY_HERE>
```

CRITICAL:
- Return ONLY the SQL code block, no explanations
- SQL must fix the error and be executable
- If the error indicates missing columns/tables that don't exist in the schema, return: ERROR: <explanation>
- NEVER generate fake queries like "SELECT '...' AS message" - return ERROR instead
"""
