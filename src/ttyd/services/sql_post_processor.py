"""SQL Post-Processor - Automatically fix common SQL errors"""
import re
import logging

logger = logging.getLogger(__name__)


class SQLPostProcessor:
    """
    Post-processes generated SQL to fix common errors automatically.
    """

    @staticmethod
    def clean_sql_text(sql: str) -> tuple[str, bool]:
        """
        Clean SQL text by removing invisible/problematic characters.

        Removes:
        - Zero-width spaces (U+200B, U+200C, U+200D, U+FEFF)
        - Non-breaking spaces (U+00A0)
        - Other invisible Unicode characters
        - Leading/trailing whitespace

        Returns:
            (cleaned_sql, was_modified)
        """
        original_sql = sql

        # Remove zero-width and invisible characters
        invisible_chars = [
            '\u200b',  # Zero-width space
            '\u200c',  # Zero-width non-joiner
            '\u200d',  # Zero-width joiner
            '\ufeff',  # Byte order mark / zero-width no-break space
            '\u00a0',  # Non-breaking space → regular space
            '\u2028',  # Line separator
            '\u2029',  # Paragraph separator
        ]

        cleaned_sql = sql
        for char in invisible_chars:
            if char == '\u00a0':
                cleaned_sql = cleaned_sql.replace(char, ' ')  # Replace with regular space
            else:
                cleaned_sql = cleaned_sql.replace(char, '')

        # Normalize whitespace: multiple spaces to single space (but preserve newlines)
        cleaned_sql = re.sub(r'[^\S\n]+', ' ', cleaned_sql)

        # Remove leading/trailing whitespace from each line
        lines = cleaned_sql.split('\n')
        lines = [line.strip() for line in lines]
        cleaned_sql = '\n'.join(lines)

        # Remove leading/trailing whitespace from entire query
        cleaned_sql = cleaned_sql.strip()

        was_modified = cleaned_sql != original_sql

        if was_modified:
            logger.info("Cleaned invisible/problematic characters from SQL")

        return cleaned_sql, was_modified

    @staticmethod
    def fix_timestamptz(sql: str) -> tuple[str, bool]:
        """
        Replace TIMESTAMPTZ with TIMESTAMP (Trino doesn't support TIMESTAMPTZ).

        Returns:
            (fixed_sql, was_modified)
        """
        original_sql = sql

        # Replace TIMESTAMPTZ with TIMESTAMP
        fixed_sql = re.sub(
            r'\bTIMESTAMPTZ\b',
            'TIMESTAMP',
            sql,
            flags=re.IGNORECASE
        )

        was_modified = fixed_sql != original_sql

        if was_modified:
            logger.info("Fixed TIMESTAMPTZ → TIMESTAMP")

        return fixed_sql, was_modified

    @staticmethod
    def add_date_validation(sql: str) -> tuple[str, bool]:
        """
        Add date validation filters to prevent invalid date casts.

        Adds:
        - flight_month BETWEEN 1 AND 12
        - flight_year BETWEEN 2000 AND 2100

        Returns:
            (fixed_sql, was_modified)
        """
        original_sql = sql

        # Check if SQL uses flight_month or flight_year
        uses_flight_month = 'flight_month' in sql.lower()
        uses_flight_year = 'flight_year' in sql.lower()

        if not (uses_flight_month or uses_flight_year):
            return sql, False

        # Check if validation already exists
        has_month_validation = 'flight_month BETWEEN' in sql or 'flight_month between' in sql.lower()
        has_year_validation = 'flight_year BETWEEN' in sql or 'flight_year between' in sql.lower()

        if has_month_validation and has_year_validation:
            return sql, False  # Already validated

        # Find WHERE clauses to add validation
        # We'll add validation to the main WHERE clause or to CTEs that use these columns

        conditions_to_add = []
        if uses_flight_month and not has_month_validation:
            conditions_to_add.append("flight_month BETWEEN 1 AND 12")
        if uses_flight_year and not has_year_validation:
            conditions_to_add.append("flight_year BETWEEN 2000 AND 2100")

        if not conditions_to_add:
            return sql, False

        validation_filter = " AND ".join(conditions_to_add)

        # Try to add validation to WHERE clauses
        # Pattern: WHERE <existing conditions>
        # Replace with: WHERE (<existing conditions>) AND <validation>

        def add_validation_to_where(match):
            """Add validation to a WHERE clause."""
            where_clause = match.group(0)
            # Extract the WHERE keyword and existing conditions
            where_keyword = match.group(1)  # 'WHERE' or 'where'
            existing_conditions = match.group(2)

            # Add validation
            # If existing conditions are simple, wrap in parentheses
            if existing_conditions.strip():
                new_clause = f"{where_keyword} {existing_conditions}\n  AND {validation_filter}"
            else:
                new_clause = f"{where_keyword} {validation_filter}"

            return new_clause

        # Pattern to match WHERE clauses
        # This is a simplified approach - matches WHERE ... (GROUP BY | ORDER BY | LIMIT | \))
        where_pattern = re.compile(
            r'\b(WHERE|where)\s+(.*?)(?=\s+(?:GROUP BY|group by|ORDER BY|order by|LIMIT|limit|\)|$))',
            re.DOTALL | re.MULTILINE
        )

        fixed_sql = where_pattern.sub(add_validation_to_where, sql)

        was_modified = fixed_sql != original_sql

        if was_modified:
            logger.info(f"Added date validation: {validation_filter}")

        return fixed_sql, was_modified

    @staticmethod
    def fix_cast_in_aggregates(sql: str) -> tuple[str, bool]:
        """
        Replace CAST with TRY_CAST inside aggregate functions for safer execution.

        CAST inside AVG/SUM/etc. can fail if any value can't be converted.
        TRY_CAST returns NULL instead of failing, which is safer for aggregates.

        Example:
            avg(CAST(column AS DOUBLE)) → avg(TRY_CAST(column AS DOUBLE))

        Returns:
            (fixed_sql, was_modified)
        """
        original_sql = sql

        # Pattern to find CAST inside aggregate functions
        # Matches: aggregate_func(CAST(... AS type))
        # Where aggregate_func is AVG, SUM, COUNT, MAX, MIN, etc.
        aggregate_pattern = re.compile(
            r'\b(AVG|SUM|COUNT|MAX|MIN|STDDEV|VARIANCE)\s*\(\s*CAST\s*\(',
            re.IGNORECASE
        )

        # Only replace CAST with TRY_CAST if it's inside an aggregate
        def replace_cast_in_aggregate(match):
            aggregate_func = match.group(1)
            return f"{aggregate_func}(TRY_CAST("

        fixed_sql = aggregate_pattern.sub(replace_cast_in_aggregate, sql)

        was_modified = fixed_sql != original_sql

        if was_modified:
            logger.info("Fixed CAST → TRY_CAST inside aggregate functions")

        return fixed_sql, was_modified

    @staticmethod
    def fix_group_by_columns(sql: str) -> tuple[str, bool]:
        """
        Attempt to fix GROUP BY issues by identifying non-aggregated columns
        in SELECT that should be in GROUP BY.

        Note: This is a best-effort fix and may not work for all cases.

        Returns:
            (fixed_sql, was_modified)
        """
        # This is complex to implement correctly without full SQL parsing
        # For now, we'll log a warning if we detect potential issues
        # and return the SQL unchanged

        # Pattern to detect SELECT with aggregates but missing GROUP BY
        has_aggregate = bool(re.search(
            r'\b(SUM|AVG|COUNT|MAX|MIN|STDDEV|VARIANCE)\s*\(',
            sql,
            re.IGNORECASE
        ))

        has_group_by = bool(re.search(r'\bGROUP\s+BY\b', sql, re.IGNORECASE))

        if has_aggregate and not has_group_by:
            logger.warning(
                "SQL has aggregate functions but no GROUP BY clause. "
                "May need manual review."
            )

        return sql, False  # Don't modify automatically - too risky

    @staticmethod
    def process_sql(sql: str) -> tuple[str, list[str]]:
        """
        Apply all post-processing fixes to SQL.

        Returns:
            (processed_sql, list of fixes applied)
        """
        if not sql:
            return sql, []

        fixes_applied = []
        current_sql = sql

        # Fix 0: Clean invisible characters (MUST be first)
        current_sql, modified = SQLPostProcessor.clean_sql_text(current_sql)
        if modified:
            fixes_applied.append("Cleaned invisible characters")

        # Fix 1: TIMESTAMPTZ → TIMESTAMP
        current_sql, modified = SQLPostProcessor.fix_timestamptz(current_sql)
        if modified:
            fixes_applied.append("Fixed TIMESTAMPTZ type")

        # Fix 2: Add date validation
        current_sql, modified = SQLPostProcessor.add_date_validation(current_sql)
        if modified:
            fixes_applied.append("Added date validation filters")

        # Fix 3: CAST → TRY_CAST inside aggregates
        current_sql, modified = SQLPostProcessor.fix_cast_in_aggregates(current_sql)
        if modified:
            fixes_applied.append("Fixed CAST to TRY_CAST in aggregates")

        # Fix 4: GROUP BY validation (warning only, no modification)
        _, _ = SQLPostProcessor.fix_group_by_columns(current_sql)

        if fixes_applied:
            logger.info(f"SQL post-processing applied {len(fixes_applied)} fixes: {fixes_applied}")

        return current_sql, fixes_applied
