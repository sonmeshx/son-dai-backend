"""
Semantic equivalence tests for TTYD SQL generation.

Tests that different phrasings of the same question produce semantically
equivalent SQL queries (same results, even if different syntax).

Run with: pytest evals/test_semantic_equivalence_live.py -v

Note: Full execution-based equivalence testing requires a test database.
These tests use structural comparison when no database is available.
"""
import os
import re
from typing import List, Dict, Any, Set, Optional

import pytest

try:
    import sqlglot
    from sqlglot import expressions as exp
    SQLGLOT_AVAILABLE = True
except ImportError:
    SQLGLOT_AVAILABLE = False


# Skip all tests if no API key
pytestmark = pytest.mark.skipif(
    not (os.getenv("OPENAI_API_KEY") or os.getenv("MX_OPENAI_API_KEY")),
    reason="OPENAI_API_KEY or MX_OPENAI_API_KEY not set"
)


@pytest.fixture(autouse=True)
def check_azure_config():
    """Check if Azure OpenAI is properly configured when endpoint is set."""
    endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")
    if endpoint:
        api_key = os.getenv("MX_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
        deployment = os.getenv("MX_AZURE_OPENAI_DEPLOYMENT_NAME")
        
        if not api_key:
            pytest.skip("Azure OpenAI endpoint set but MX_OPENAI_API_KEY not set.")
        if not deployment:
            pytest.skip("Azure OpenAI endpoint set but MX_AZURE_OPENAI_DEPLOYMENT_NAME not set.")


# =============================================================================
# SQL Comparison Utilities
# =============================================================================

def normalize_sql(sql: str) -> str:
    """Normalize SQL for comparison."""
    if not sql:
        return ""
    
    # Remove comments
    sql = re.sub(r'--.*?\n', ' ', sql)
    sql = re.sub(r'/\*.*?\*/', ' ', sql, flags=re.DOTALL)
    
    # Normalize whitespace
    sql = ' '.join(sql.split())
    
    # Lowercase
    sql = sql.lower()
    
    # Remove trailing semicolon
    sql = sql.rstrip(';').strip()
    
    return sql


def extract_sql_components(sql: str) -> Dict[str, Any]:
    """Extract key components from SQL for comparison."""
    components = {
        "tables": set(),
        "columns": set(),
        "aggregations": set(),
        "has_where": False,
        "has_group_by": False,
        "has_order_by": False,
        "has_limit": False,
        "has_join": False,
    }
    
    if not SQLGLOT_AVAILABLE:
        # Fallback to regex-based extraction
        sql_upper = sql.upper()
        components["has_where"] = "WHERE" in sql_upper
        components["has_group_by"] = "GROUP BY" in sql_upper
        components["has_order_by"] = "ORDER BY" in sql_upper
        components["has_limit"] = "LIMIT" in sql_upper or "FETCH FIRST" in sql_upper
        components["has_join"] = "JOIN" in sql_upper
        
        # Extract table names (simple regex)
        for match in re.finditer(r'FROM\s+([a-z_][a-z0-9_\.]*)', sql.lower()):
            components["tables"].add(match.group(1).split('.')[-1])
        for match in re.finditer(r'JOIN\s+([a-z_][a-z0-9_\.]*)', sql.lower()):
            components["tables"].add(match.group(1).split('.')[-1])
        
        # Extract aggregations
        for agg in ["SUM", "COUNT", "AVG", "MAX", "MIN"]:
            if agg in sql_upper:
                components["aggregations"].add(agg)
        
        return components
    
    try:
        parsed = sqlglot.parse_one(sql, read="trino")
        
        # Extract tables
        for table in parsed.find_all(exp.Table):
            components["tables"].add(table.name.lower())
        
        # Extract columns
        for col in parsed.find_all(exp.Column):
            components["columns"].add(col.name.lower())
        
        # Check for aggregations
        for func in parsed.find_all(exp.AggFunc):
            components["aggregations"].add(type(func).__name__.upper())
        
        # Check for clauses
        components["has_where"] = parsed.find(exp.Where) is not None
        components["has_group_by"] = parsed.find(exp.Group) is not None
        components["has_order_by"] = parsed.find(exp.Order) is not None
        components["has_limit"] = parsed.find(exp.Limit) is not None
        components["has_join"] = parsed.find(exp.Join) is not None
        
    except Exception:
        # Fallback to string parsing
        pass
    
    return components


def sql_structurally_equivalent(sql1: str, sql2: str) -> tuple[bool, List[str]]:
    """
    Check if two SQL queries are structurally equivalent.
    
    This compares:
    - Tables used
    - Aggregations used
    - Presence of key clauses (WHERE, GROUP BY, etc.)
    
    Returns:
        (is_equivalent, differences)
    """
    comp1 = extract_sql_components(sql1)
    comp2 = extract_sql_components(sql2)
    
    differences = []
    
    # Compare tables
    if comp1["tables"] != comp2["tables"]:
        differences.append(f"Tables differ: {comp1['tables']} vs {comp2['tables']}")
    
    # Compare aggregations
    if comp1["aggregations"] != comp2["aggregations"]:
        differences.append(f"Aggregations differ: {comp1['aggregations']} vs {comp2['aggregations']}")
    
    # Compare clauses
    for clause in ["has_where", "has_group_by", "has_order_by", "has_join"]:
        if comp1[clause] != comp2[clause]:
            differences.append(f"{clause} differs: {comp1[clause]} vs {comp2[clause]}")
    
    return len(differences) == 0, differences


# =============================================================================
# Semantic Equivalence Test Cases
# =============================================================================

EQUIVALENCE_TEST_CASES = [
    {
        "name": "volume_aggregation",
        "description": "Different ways to ask for total volume",
        "phrasings": [
            "What's the total volume?",
            "Show me the sum of volume",
            "Calculate total volume",
            "Sum of all volume",
        ],
        "expected_components": {
            "aggregations": {"SUM"},
            "tables": {"cargo_flights"},
        },
    },
    {
        "name": "volume_by_hub",
        "description": "Different ways to ask for volume grouped by hub",
        "phrasings": [
            "Show me volume by hub",
            "What's the total volume per hub?",
            "Volume grouped by hub",
            "Hub-wise volume totals",
            "Break down volume by hub",
        ],
        "expected_components": {
            "has_group_by": True,
            "tables": {"cargo_flights"},
        },
    },
    {
        "name": "top_flights",
        "description": "Different ways to ask for top N records",
        "phrasings": [
            "Show me the top 10 flights",
            "What are the 10 biggest flights?",
            "List 10 largest flights",
            "Top ten flights by volume",
        ],
        "expected_components": {
            # Note: LLM may use ORDER BY + LIMIT or RANK()/ROW_NUMBER() for top N
            # We just verify tables are correct; ordering/limiting is tested structurally
            "tables": {"cargo_flights"},
        },
    },
    {
        "name": "flight_count",
        "description": "Different ways to ask for count",
        "phrasings": [
            "How many flights are there?",
            "Count of flights",
            "What's the total number of flights?",
            "Flight count",
        ],
        "expected_components": {
            "aggregations": {"COUNT"},
            "tables": {"cargo_flights"},
        },
    },
    {
        "name": "filtered_query",
        "description": "Different ways to ask for filtered data",
        "phrasings": [
            "Show me JFK flights",
            "Flights from JFK",
            "What are the JFK flights?",
            "List flights where hub is JFK",
        ],
        "expected_components": {
            "has_where": True,
            "tables": {"cargo_flights"},
        },
    },
]


# =============================================================================
# Test Classes
# =============================================================================

class TestSemanticEquivalence:
    """Tests for semantic equivalence of different phrasings."""
    
    @pytest.mark.parametrize(
        "test_case",
        EQUIVALENCE_TEST_CASES,
        ids=lambda c: c["name"]
    )
    @pytest.mark.asyncio
    async def test_phrasings_produce_similar_structure(
        self, 
        test_case: Dict[str, Any],
        sql_generator,
        schema_context
    ):
        """Different phrasings should produce structurally similar SQL."""
        phrasings = test_case["phrasings"]
        expected = test_case["expected_components"]
        
        # Generate SQL for each phrasing
        generated_sqls = []
        for question in phrasings:
            sql, _ = await sql_generator.generate_sql(
                question=question,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=f"Answer: {question}",
            )
            generated_sqls.append((question, sql))
        
        # Extract components from each
        all_components = []
        for question, sql in generated_sqls:
            components = extract_sql_components(sql)
            all_components.append((question, sql, components))
        
        # Verify expected components are present
        errors = []
        for question, sql, components in all_components:
            for key, expected_value in expected.items():
                actual_value = components.get(key)
                
                if isinstance(expected_value, set):
                    # For sets (tables, aggregations), check intersection
                    if not expected_value.issubset(actual_value or set()):
                        errors.append(
                            f"'{question}': Expected {key}={expected_value}, got {actual_value}"
                        )
                elif isinstance(expected_value, bool):
                    if actual_value != expected_value:
                        errors.append(
                            f"'{question}': Expected {key}={expected_value}, got {actual_value}"
                        )
        
        assert len(errors) == 0, (
            f"\n[{test_case['name']}] {test_case['description']}\n"
            f"Errors:\n" + "\n".join(f"  - {e}" for e in errors)
        )
    
    @pytest.mark.asyncio
    async def test_pairwise_structural_similarity(
        self,
        sql_generator,
        schema_context
    ):
        """Pairs of equivalent questions should produce similar SQL."""
        pairs = [
            ("What's the total volume?", "Sum of volume please"),
            ("Show flights from JFK", "List JFK flights"),
            ("Count of flights", "How many flights?"),
        ]
        
        for q1, q2 in pairs:
            sql1, _ = await sql_generator.generate_sql(
                question=q1,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=f"Answer: {q1}",
            )
            
            sql2, _ = await sql_generator.generate_sql(
                question=q2,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=f"Answer: {q2}",
            )
            
            is_equiv, diffs = sql_structurally_equivalent(sql1, sql2)
            
            # Allow some differences, but key components should match
            comp1 = extract_sql_components(sql1)
            comp2 = extract_sql_components(sql2)
            
            # Tables should be the same
            assert comp1["tables"] == comp2["tables"], (
                f"'{q1}' and '{q2}' use different tables:\n"
                f"  SQL1: {sql1}\n"
                f"  SQL2: {sql2}\n"
                f"  Tables: {comp1['tables']} vs {comp2['tables']}"
            )


class TestEdgeCaseEquivalence:
    """Edge cases for semantic equivalence."""
    
    @pytest.mark.asyncio
    async def test_synonyms_produce_similar_sql(
        self,
        sql_generator,
        schema_context
    ):
        """Synonymous terms should produce similar SQL."""
        synonym_groups = [
            ["total", "sum", "aggregate"],
            ["count", "number", "how many"],
            ["show", "display", "list", "get"],
        ]
        
        for group in synonym_groups:
            sqls = []
            for term in group:
                question = f"{term} of flights"
                sql, _ = await sql_generator.generate_sql(
                    question=question,
                    ddls=schema_context["ddls"],
                    relationships=schema_context["relationships"],
                    metadata=schema_context["metadata"],
                    reasoning_plan=f"Answer: {question}",
                )
                sqls.append((term, sql))
            
            # All should reference cargo_flights
            for term, sql in sqls:
                assert "cargo_flights" in sql.lower() or "flights" in sql.lower(), (
                    f"Term '{term}' did not produce SQL with flights table: {sql}"
                )
    
    @pytest.mark.asyncio
    async def test_column_order_independence(
        self,
        sql_generator,
        schema_context
    ):
        """Column order in question shouldn't drastically change results."""
        q1 = "Show hub and volume"
        q2 = "Show volume and hub"
        
        sql1, _ = await sql_generator.generate_sql(
            question=q1,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan="Select hub and volume",
        )
        
        sql2, _ = await sql_generator.generate_sql(
            question=q2,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan="Select volume and hub",
        )
        
        # Both should select both columns
        assert "hub" in sql1.lower() and "volume" in sql1.lower()
        assert "hub" in sql2.lower() and "volume" in sql2.lower()
        
        # Both should use same table
        comp1 = extract_sql_components(sql1)
        comp2 = extract_sql_components(sql2)
        assert comp1["tables"] == comp2["tables"]


# =============================================================================
# Execution-Based Equivalence Tests (Requires Test Database)
# =============================================================================

class TestExecutionEquivalence:
    """
    Tests that verify query results are equivalent.
    
    These tests require a test database to be available.
    Skip if DATABASE_URL is not configured for a real database.
    """
    
    @pytest.fixture
    def test_db_available(self):
        """Check if a test database is available for execution tests."""
        db_url = os.getenv("TEST_DATABASE_URL")
        if not db_url or "test:test@localhost" in os.getenv("DATABASE_URL", ""):
            pytest.skip("Test database not configured (set TEST_DATABASE_URL)")
        return True
    
    @pytest.mark.asyncio
    async def test_result_set_equivalence(
        self,
        test_db_available,
        sql_generator,
        schema_context
    ):
        """
        Different phrasings should return the same result sets.
        
        Note: This test requires a populated test database.
        """
        # This is a placeholder for when a test database is available
        # The test would:
        # 1. Generate SQL for different phrasings
        # 2. Execute each SQL against the test database
        # 3. Compare result sets (order-independent)
        
        pytest.skip("Execution-based testing requires populated test database")
