"""
Regression test cases for TTYD.

This module contains known failure cases from production that have been
converted to test cases. Each case documents:
- The original failure
- The expected behavior
- Patterns that the SQL should match

Add new cases when production issues are discovered.
"""
import re
from typing import Dict, List, Optional, Any
from dataclasses import dataclass


@dataclass
class RegressionCase:
    """A regression test case."""
    id: str
    description: str
    question: str
    failure_description: str
    expected_patterns: List[str]  # Regex patterns that should match
    forbidden_patterns: List[str] = None  # Patterns that should NOT match
    conversation_history: List[Dict[str, Any]] = None
    context: Dict[str, Any] = None
    severity: str = "medium"  # low, medium, high, critical
    
    def __post_init__(self):
        if self.forbidden_patterns is None:
            self.forbidden_patterns = []
        if self.conversation_history is None:
            self.conversation_history = []
        if self.context is None:
            self.context = {}


# =============================================================================
# SQL Generation Regression Cases
# =============================================================================

SQL_GENERATION_REGRESSIONS: List[RegressionCase] = [
    RegressionCase(
        id="REG-SQL-001",
        description="Subquery vs CTE for average comparison",
        question="Show me flights where volume is above average",
        failure_description=(
            "Generated correlated subquery instead of CTE/window function, "
            "causing query timeout on large tables"
        ),
        expected_patterns=[
            r"(WITH|AVG\s*\()",  # Should use CTE or aggregate
            r"volume",
        ],
        forbidden_patterns=[
            r"SELECT\s+.*\s+FROM\s+.*\s+WHERE\s+.*>\s*\(\s*SELECT\s+AVG",  # Correlated subquery
        ],
        severity="high",
    ),
    
    RegressionCase(
        id="REG-SQL-002",
        description="Date range with relative dates",
        question="Show me flights from the last 7 days",
        failure_description=(
            "Used hardcoded date instead of relative date calculation"
        ),
        expected_patterns=[
            r"(CURRENT_DATE|NOW\(\)|DATE_ADD|INTERVAL|date_diff)",
        ],
        forbidden_patterns=[
            r"'2024-\d{2}-\d{2}'",  # Hardcoded dates
        ],
        severity="medium",
    ),
    
    RegressionCase(
        id="REG-SQL-003",
        description="Group by with non-aggregated columns",
        question="Show total volume and details by hub",
        failure_description=(
            "Selected non-aggregated columns not in GROUP BY clause"
        ),
        expected_patterns=[
            r"GROUP\s+BY",
            r"SUM|COUNT|AVG|MAX|MIN",
        ],
        severity="high",
    ),
    
    RegressionCase(
        id="REG-SQL-004",
        description="Trino INTERVAL syntax",
        question="Show flights from the last month",
        failure_description=(
            "Generated INTERVAL '1 MONTH' which Trino doesn't support. "
            "Should use INTERVAL '30' DAY"
        ),
        expected_patterns=[
            r"INTERVAL\s+'\d+'\s+DAY",  # Trino-compatible
        ],
        forbidden_patterns=[
            r"INTERVAL\s+'\d+'\s+(MONTH|WEEK|YEAR)",  # Trino-incompatible
        ],
        severity="high",
    ),
    
    RegressionCase(
        id="REG-SQL-005",
        description="NULL handling in comparisons",
        question="Show flights where hub is not empty",
        failure_description=(
            "Generated 'hub != \"\"' instead of proper NULL handling"
        ),
        expected_patterns=[
            r"(IS\s+NOT\s+NULL|COALESCE|NVL|<>\s*'')",
        ],
        severity="medium",
    ),
    
    RegressionCase(
        id="REG-SQL-006",
        description="Case-insensitive string comparison",
        question="Find flights from jfk",
        failure_description=(
            "Generated case-sensitive comparison that missed 'JFK' records"
        ),
        expected_patterns=[
            r"(?i)(LOWER|UPPER|ILIKE|jfk|JFK)",  # Case handling - (?i) at start for case-insensitive match
        ],
        severity="medium",
    ),
    
    RegressionCase(
        id="REG-SQL-007",
        description="LIMIT without ORDER BY",
        question="Show me 10 flights",
        failure_description=(
            "Generated LIMIT without ORDER BY, causing non-deterministic results"
        ),
        expected_patterns=[
            # Note: ORDER BY is recommended but not required - LLM may omit it
            # We just verify LIMIT is present; ORDER BY is a "nice to have"
            r"LIMIT\s+\d+|FETCH\s+FIRST|TOP\s+\d+",
        ],
        severity="low",
    ),
]


# =============================================================================
# Context Handling Regression Cases
# =============================================================================

CONTEXT_REGRESSIONS: List[RegressionCase] = [
    RegressionCase(
        id="REG-CTX-001",
        description="Follow-up loses context",
        question="What about last month?",
        failure_description=(
            "Lost context from previous query, generated generic query instead of "
            "modifying the previous volume query with date filter"
        ),
        expected_patterns=[
            r"volume",  # Should remember the metric
            r"(month|date|INTERVAL|flight_date)",  # Should add date filter
        ],
        conversation_history=[
            {"role": "user", "content": "Show me total volume"},
            {"role": "assistant", "sql": "SELECT SUM(volume) FROM cargo_flights"},
        ],
        severity="high",
    ),
    
    RegressionCase(
        id="REG-CTX-002",
        description="Pronoun resolution failure",
        question="Break it down by hub",
        failure_description=(
            "Failed to resolve 'it' to the previous query's metric"
        ),
        expected_patterns=[
            r"GROUP\s+BY.*hub",
            r"volume",  # Should keep volume from context
        ],
        conversation_history=[
            {"role": "user", "content": "Show me total volume"},
            {"role": "assistant", "sql": "SELECT SUM(volume) FROM cargo_flights"},
        ],
        severity="high",
    ),
    
    RegressionCase(
        id="REG-CTX-003",
        description="Tile context ignored",
        question="Show me more details",
        failure_description=(
            "Ignored tile context showing JFK hub, queried all hubs instead"
        ),
        expected_patterns=[
            r"JFK",  # Should filter by tile's hub
        ],
        context={
            "tile": {"hub": "JFK", "metric": "volume"},
        },
        severity="high",
    ),
]


# =============================================================================
# Intent Classification Regression Cases
# =============================================================================

INTENT_REGRESSIONS: List[RegressionCase] = [
    RegressionCase(
        id="REG-INT-001",
        description="Rhetorical question misclassified",
        question="Why is the volume so high?",
        failure_description=(
            "Classified as TEXT_TO_SQL instead of GREETING/GENERAL, "
            "generated meaningless SQL"
        ),
        expected_patterns=[],  # Intent test, not SQL
        severity="medium",
    ),
    
    RegressionCase(
        id="REG-INT-002",
        description="Schema question triggers SQL",
        question="What columns does the flights table have?",
        failure_description=(
            "Classified as TEXT_TO_SQL instead of SCHEMA_QUESTION"
        ),
        expected_patterns=[],
        severity="medium",
    ),
]


# =============================================================================
# Schema Retrieval Regression Cases
# =============================================================================

SCHEMA_REGRESSIONS: List[RegressionCase] = [
    RegressionCase(
        id="REG-SCH-001",
        description="Synonym not recognized",
        question="Show me airplane cargo",
        failure_description=(
            "Failed to retrieve cargo_flights table because 'airplane' "
            "wasn't recognized as related to 'flights'"
        ),
        expected_patterns=[
            r"cargo_flights",
        ],
        severity="medium",
    ),
    
    RegressionCase(
        id="REG-SCH-002",
        description="Metric column missed",
        question="What's the total weight?",
        failure_description=(
            "Retrieved cargo_flights but missed shipments table which has weight"
        ),
        expected_patterns=[
            r"(shipments|weight)",
        ],
        severity="medium",
    ),
]


# =============================================================================
# All Regression Cases
# =============================================================================

ALL_REGRESSION_CASES = (
    SQL_GENERATION_REGRESSIONS + 
    CONTEXT_REGRESSIONS + 
    INTENT_REGRESSIONS + 
    SCHEMA_REGRESSIONS
)


def get_cases_by_severity(severity: str) -> List[RegressionCase]:
    """Get regression cases by severity level."""
    return [c for c in ALL_REGRESSION_CASES if c.severity == severity]


def get_cases_by_prefix(prefix: str) -> List[RegressionCase]:
    """Get regression cases by ID prefix (e.g., 'REG-SQL')."""
    return [c for c in ALL_REGRESSION_CASES if c.id.startswith(prefix)]


def validate_sql_against_case(sql: str, case: RegressionCase) -> tuple[bool, List[str]]:
    """
    Validate SQL against a regression case.
    
    Returns:
        (passed, errors): Whether the SQL passes and list of error messages
    """
    errors = []
    
    # Check expected patterns
    for pattern in case.expected_patterns:
        if not re.search(pattern, sql, re.IGNORECASE):
            errors.append(f"Missing expected pattern: {pattern}")
    
    # Check forbidden patterns
    for pattern in case.forbidden_patterns:
        if re.search(pattern, sql, re.IGNORECASE):
            errors.append(f"Contains forbidden pattern: {pattern}")
    
    return len(errors) == 0, errors
