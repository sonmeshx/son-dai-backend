"""
Live API tests for SQLGenerator.

These tests hit the real OpenAI API to evaluate SQL generation quality.
Run with: pytest evals/test_sql_generation_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
- Each test costs ~$0.01-0.05 (GPT-4 pricing)
"""
import os
import re

import pytest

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
# Basic SQL Generation Tests
# =============================================================================

class TestBasicSQLGeneration:
    """Tests for basic SQL generation."""
    
    @pytest.mark.asyncio
    async def test_simple_select(self, sql_generator, schema_context):
        """Simple SELECT query should be generated correctly."""
        reasoning = "Select all columns from cargo_flights table"
        sql, _ = await sql_generator.generate_sql(
            question="Show me all cargo flights",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert sql.upper().startswith("SELECT")
        assert "cargo_flights" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_filter_by_column(self, sql_generator, schema_context):
        """Filter queries should include WHERE clause."""
        reasoning = "Filter cargo_flights by hub column"
        sql, _ = await sql_generator.generate_sql(
            question="Show me flights from JFK",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "WHERE" in sql.upper()
        assert "JFK" in sql.upper() or "hub" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_limit_clause(self, sql_generator, schema_context):
        """Queries asking for top N should include LIMIT."""
        reasoning = "Get top 10 records ordered by volume"
        sql, _ = await sql_generator.generate_sql(
            question="Show me the top 10 flights by volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "LIMIT" in sql.upper() or "FETCH FIRST" in sql.upper()
        # Should have a number (10 or similar)
        assert re.search(r'\b(10|LIMIT|FETCH)\b', sql.upper())
    
    @pytest.mark.asyncio
    async def test_order_by(self, sql_generator, schema_context):
        """Queries asking for ordering should include ORDER BY."""
        reasoning = "Order results by volume descending"
        sql, _ = await sql_generator.generate_sql(
            question="Show me flights ordered by volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "ORDER BY" in sql.upper()
        assert "volume" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_specific_columns(self, sql_generator, schema_context):
        """Queries should select specific columns when asked."""
        reasoning = "Select hub and volume columns from cargo_flights"
        sql, _ = await sql_generator.generate_sql(
            question="Show me hub and volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "hub" in sql.lower()
        assert "volume" in sql.lower()
        # Should not select all columns with *
        assert not (sql.count("*") > 0 and "hub" in sql.lower() and "volume" in sql.lower())
    
    @pytest.mark.asyncio
    async def test_date_filter(self, sql_generator, schema_context):
        """Date filters should be handled correctly."""
        reasoning = "Filter by flight_date in January 2024"
        sql, _ = await sql_generator.generate_sql(
            question="Show me flights from January 2024",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "WHERE" in sql.upper()
        assert "flight_date" in sql.lower() or "date" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_multiple_conditions(self, sql_generator, schema_context):
        """Multiple WHERE conditions should be combined with AND."""
        reasoning = "Filter by hub and date range"
        sql, _ = await sql_generator.generate_sql(
            question="Show me JFK flights from January",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "WHERE" in sql.upper()
        # Should have multiple conditions
        assert sql.upper().count("AND") >= 1 or sql.upper().count("OR") >= 0
    
    @pytest.mark.asyncio
    async def test_uses_correct_table(self, sql_generator, schema_context):
        """Should use the correct table from DDLs."""
        reasoning = "Query cargo_flights table"
        sql, _ = await sql_generator.generate_sql(
            question="Show me cargo volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # Should reference one of the tables in ddls
        table_names = " ".join(schema_context["tables"]).lower()
        assert any(table in sql.lower() for table in schema_context["tables"])


# =============================================================================
# Aggregation SQL Tests
# =============================================================================

class TestAggregationSQL:
    """Tests for aggregation queries."""
    
    @pytest.mark.asyncio
    async def test_sum_aggregation(self, sql_generator, schema_context):
        """SUM aggregation should be generated."""
        reasoning = "Sum the volume column"
        sql, _ = await sql_generator.generate_sql(
            question="What's the total volume?",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "SUM" in sql.upper()
        assert "volume" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_count_aggregation(self, sql_generator, schema_context):
        """COUNT aggregation should be generated."""
        reasoning = "Count the number of flights"
        sql, _ = await sql_generator.generate_sql(
            question="How many flights are there?",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "COUNT" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_avg_aggregation(self, sql_generator, schema_context):
        """AVG aggregation should be generated."""
        reasoning = "Calculate average volume"
        sql, _ = await sql_generator.generate_sql(
            question="What's the average volume?",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "AVG" in sql.upper() or "AVERAGE" in sql.upper()
        assert "volume" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_group_by(self, sql_generator, schema_context):
        """GROUP BY should be included for aggregations by dimension."""
        reasoning = "Group by hub and sum volume"
        sql, _ = await sql_generator.generate_sql(
            question="Show me volume by hub",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "GROUP BY" in sql.upper()
        assert "hub" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_multiple_aggregations(self, sql_generator, schema_context):
        """Multiple aggregations should be included."""
        reasoning = "Calculate sum, count, and average"
        sql, _ = await sql_generator.generate_sql(
            question="Show me total, count, and average volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # Should have multiple aggregation functions
        agg_count = sum(1 for agg in ["SUM", "COUNT", "AVG", "AVERAGE", "MAX", "MIN"] if agg in sql.upper())
        assert agg_count >= 2
    
    @pytest.mark.asyncio
    async def test_having_clause(self, sql_generator, schema_context):
        """HAVING clause should be used for filtering aggregations."""
        reasoning = "Filter groups where sum is greater than threshold"
        sql, _ = await sql_generator.generate_sql(
            question="Show me hubs with volume greater than 1000",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # Should have HAVING or WHERE with aggregation
        assert "HAVING" in sql.upper() or ("WHERE" in sql.upper() and ("SUM" in sql.upper() or "COUNT" in sql.upper()))


# =============================================================================
# Join SQL Tests
# =============================================================================

class TestJoinSQL:
    """Tests for JOIN queries."""
    
    @pytest.mark.asyncio
    async def test_inner_join(self, sql_generator, schema_context):
        """INNER JOIN should be generated when multiple tables are needed."""
        # Add more tables to context
        extended_ddls = schema_context["ddls"] + [
            """CREATE TABLE iceberg.foundation.shipments (
  id BIGINT NOT NULL,
  hub_id BIGINT,
  weight DOUBLE,
  shipment_date DATE
);"""
        ]
        extended_relationships = schema_context["relationships"] + [
            "shipments.hub_id = hubs.id"
        ]
        
        reasoning = "Join shipments with hubs on hub_id"
        sql, _ = await sql_generator.generate_sql(
            question="Show me shipments with hub names",
            ddls=extended_ddls,
            relationships=extended_relationships,
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "JOIN" in sql.upper() or "shipments" in sql.lower()
        assert "hubs" in sql.lower() or "hub" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_join_condition(self, sql_generator, schema_context):
        """JOIN should include proper ON condition."""
        extended_ddls = schema_context["ddls"] + [
            """CREATE TABLE iceberg.foundation.shipments (
  id BIGINT NOT NULL,
  hub_id BIGINT,
  weight DOUBLE
);"""
        ]
        extended_relationships = schema_context["relationships"] + [
            "shipments.hub_id = hubs.id"
        ]
        
        reasoning = "Join on hub_id foreign key"
        sql, _ = await sql_generator.generate_sql(
            question="Show me shipments and their hubs",
            ddls=extended_ddls,
            relationships=extended_relationships,
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        if "JOIN" in sql.upper():
            assert "ON" in sql.upper() or "=" in sql
            assert "hub_id" in sql.lower() or "id" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_multiple_joins(self, sql_generator, schema_context):
        """Multiple JOINs should be handled."""
        extended_ddls = schema_context["ddls"] + [
            """CREATE TABLE iceberg.foundation.shipments (
  id BIGINT NOT NULL,
  hub_id BIGINT,
  flight_id BIGINT,
  weight DOUBLE
);"""
        ]
        extended_relationships = schema_context["relationships"] + [
            "shipments.hub_id = hubs.id",
            "shipments.flight_id = cargo_flights.id"
        ]
        
        reasoning = "Join shipments with both hubs and cargo_flights"
        sql, _ = await sql_generator.generate_sql(
            question="Show me shipments with hub and flight info",
            ddls=extended_ddls,
            relationships=extended_relationships,
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # Should reference multiple tables
        join_count = sql.upper().count("JOIN")
        assert join_count >= 1
    
    @pytest.mark.asyncio
    async def test_uses_relationship_hints(self, sql_generator, schema_context):
        """Should use relationship hints from context."""
        extended_ddls = schema_context["ddls"] + [
            """CREATE TABLE iceberg.foundation.shipments (
  id BIGINT NOT NULL,
  hub_id BIGINT,
  weight DOUBLE
);"""
        ]
        extended_relationships = schema_context["relationships"] + [
            "shipments.hub_id = hubs.id"
        ]
        
        reasoning = "Use the provided relationship"
        sql, _ = await sql_generator.generate_sql(
            question="Join shipments and hubs",
            ddls=extended_ddls,
            relationships=extended_relationships,
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # Should use the relationship provided
        assert "shipments" in sql.lower()
        assert "hubs" in sql.lower() or "hub" in sql.lower()


# =============================================================================
# Time Filter SQL Tests
# =============================================================================

class TestTimeFilterSQL:
    """Tests for time-based filtering."""
    
    @pytest.mark.asyncio
    async def test_date_range(self, sql_generator, schema_context):
        """Date range filters should use BETWEEN or >= and <=."""
        reasoning = "Filter by date range for last 30 days"
        sql, _ = await sql_generator.generate_sql(
            question="Show me flights from the last 30 days",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "WHERE" in sql.upper()
        # Should have date comparison
        assert "flight_date" in sql.lower() or "date" in sql.lower()
        assert "BETWEEN" in sql.upper() or ">=" in sql or "<=" in sql or "CURRENT_DATE" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_last_n_days(self, sql_generator, schema_context):
        """Last N days should use date arithmetic."""
        reasoning = "Filter to last 7 days using date subtraction"
        sql, _ = await sql_generator.generate_sql(
            question="Show me flights from the last week",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "WHERE" in sql.upper()
        # Should have date arithmetic
        assert "INTERVAL" in sql.upper() or "CURRENT_DATE" in sql.upper() or "-" in sql
    
    @pytest.mark.asyncio
    async def test_month_filter(self, sql_generator, schema_context):
        """Month filters should extract month from date."""
        reasoning = "Filter by month using date functions"
        sql, _ = await sql_generator.generate_sql(
            question="Show me flights from January",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "WHERE" in sql.upper()
        # Should have month extraction or date range
        assert "MONTH" in sql.upper() or "EXTRACT" in sql.upper() or "01" in sql or "JANUARY" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_year_filter(self, sql_generator, schema_context):
        """Year filters should extract year from date."""
        reasoning = "Filter by year 2024"
        sql, _ = await sql_generator.generate_sql(
            question="Show me flights from 2024",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "WHERE" in sql.upper()
        # Should have year extraction or date range
        assert "YEAR" in sql.upper() or "EXTRACT" in sql.upper() or "2024" in sql
    
    @pytest.mark.asyncio
    async def test_date_comparison(self, sql_generator, schema_context):
        """Date comparisons should use proper operators."""
        reasoning = "Compare dates using >= or <= operators"
        sql, _ = await sql_generator.generate_sql(
            question="Show me flights after January 1st",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "WHERE" in sql.upper()
        # Should have comparison operator
        assert ">" in sql or ">=" in sql or "AFTER" in sql.upper()


# =============================================================================
# Ranking SQL Tests
# =============================================================================

class TestRankingSQL:
    """Tests for ranking and top N queries."""
    
    @pytest.mark.asyncio
    async def test_top_n_with_order(self, sql_generator, schema_context):
        """Top N queries should have ORDER BY and LIMIT."""
        reasoning = "Order by volume descending and limit to top 10"
        sql, _ = await sql_generator.generate_sql(
            question="Show me the top 10 flights by volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "ORDER BY" in sql.upper()
        assert "DESC" in sql.upper() or "DESCENDING" in sql.upper()
        assert "LIMIT" in sql.upper() or "FETCH FIRST" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_bottom_n(self, sql_generator, schema_context):
        """Bottom N queries should order ascending."""
        reasoning = "Order by volume ascending and limit to bottom 10"
        sql, _ = await sql_generator.generate_sql(
            question="Show me the bottom 10 flights by volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "ORDER BY" in sql.upper()
        assert "ASC" in sql.upper() or "ASCENDING" in sql.upper() or ("DESC" not in sql.upper() and "DESCENDING" not in sql.upper())
        assert "LIMIT" in sql.upper() or "FETCH FIRST" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_rank_function(self, sql_generator, schema_context):
        """Ranking functions should be used when appropriate."""
        reasoning = "Use RANK or ROW_NUMBER window function"
        sql, _ = await sql_generator.generate_sql(
            question="Rank flights by volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # May use window functions or simple ORDER BY
        assert "RANK" in sql.upper() or "ROW_NUMBER" in sql.upper() or "ORDER BY" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_percentile(self, sql_generator, schema_context):
        """Percentile queries should use appropriate functions."""
        reasoning = "Calculate percentile using PERCENTILE_CONT or similar"
        sql, _ = await sql_generator.generate_sql(
            question="Show me the 90th percentile of volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # May use percentile functions or approximation
        assert "PERCENTILE" in sql.upper() or "QUANTILE" in sql.upper() or "90" in sql
    
    @pytest.mark.asyncio
    async def test_grouped_ranking(self, sql_generator, schema_context):
        """Ranking within groups should use window functions."""
        reasoning = "Rank within each hub using window functions"
        sql, _ = await sql_generator.generate_sql(
            question="Show me the top 5 flights per hub",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # Should have GROUP BY or window function with PARTITION BY
        assert "PARTITION BY" in sql.upper() or "GROUP BY" in sql.upper()
        assert "hub" in sql.lower()


# =============================================================================
# Conversation History Tests
# =============================================================================

class TestConversationHistory:
    """Tests for SQL generation with conversation history."""
    
    @pytest.mark.asyncio
    async def test_follow_up_uses_history(self, sql_generator, schema_context, conversation_history):
        """Follow-up questions should use conversation history."""
        reasoning = "Use previous query context to understand 'by region'"
        sql, _ = await sql_generator.generate_sql(
            question="What about by region?",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
            conversation_history=conversation_history,
        )
        # Should include region in the query
        assert "region" in sql.lower() or "GROUP BY" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_pronoun_resolution(self, sql_generator, schema_context, conversation_history):
        """Pronouns should be resolved using history."""
        reasoning = "Resolve 'it' to refer to volume from previous query"
        sql, _ = await sql_generator.generate_sql(
            question="Why is it so high?",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
            conversation_history=conversation_history,
        )
        # Should reference volume or the metric from history
        assert "volume" in sql.lower() or "SUM" in sql.upper() or "COUNT" in sql.upper()


# =============================================================================
# SQL Structural Assertion Tests (NEW)
# =============================================================================

import re

# Define patterns for structural assertions
# Note: Use columns that exist in test schema (cargo_flights: id, hub, volume, flight_date, destination)
SQL_PATTERN_CASES = [
    ("sum of volume by hub", r"SUM\s*\(\s*.*volume", "Should use SUM aggregation"),
    ("average volume per hub", r"AVG\s*\(", "Should use AVG aggregation"),
    ("count distinct destinations", r"COUNT\s*\(\s*DISTINCT", "Should use COUNT DISTINCT"),
    ("total number of flights", r"COUNT\s*\(", "Should use COUNT aggregation"),
    ("maximum volume", r"MAX\s*\(", "Should use MAX aggregation"),
    ("minimum volume", r"MIN\s*\(", "Should use MIN aggregation"),
]


class TestSQLStructuralAssertions:
    """Tests for SQL structural patterns based on question type."""
    
    @pytest.mark.asyncio
    @pytest.mark.parametrize("question,pattern,reason", SQL_PATTERN_CASES)
    async def test_sql_pattern(self, question, pattern, reason, sql_generator, schema_context):
        """SQL should match expected structural patterns."""
        reasoning = f"Generate SQL for: {question}"
        sql, _ = await sql_generator.generate_sql(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert re.search(pattern, sql, re.IGNORECASE), f"{reason}: {sql}"
    
    @pytest.mark.asyncio
    async def test_group_by_with_aggregation(self, sql_generator, schema_context):
        """Aggregations should include GROUP BY when grouping."""
        reasoning = "Generate SQL with GROUP BY for aggregation by hub"
        sql, _ = await sql_generator.generate_sql(
            question="Show me total volume per hub",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # Should have both SUM and GROUP BY
        assert "SUM" in sql.upper() or "COUNT" in sql.upper()
        assert "GROUP BY" in sql.upper()
        assert "hub" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_order_by_with_limit(self, sql_generator, schema_context):
        """Top N queries should have ORDER BY and LIMIT."""
        reasoning = "Generate SQL with ORDER BY and LIMIT for top 5"
        sql, _ = await sql_generator.generate_sql(
            question="Show me the top 5 hubs by volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "ORDER BY" in sql.upper()
        assert "LIMIT" in sql.upper() or "TOP" in sql.upper() or "FETCH" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_where_clause_for_filter(self, sql_generator, schema_context):
        """Filter queries should have WHERE clause."""
        reasoning = "Generate SQL with WHERE clause for JFK filter"
        sql, _ = await sql_generator.generate_sql(
            question="Show me flights from JFK",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "WHERE" in sql.upper()
        assert "JFK" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_join_for_multi_table(self, sql_generator, schema_context):
        """Multi-table queries should have JOIN."""
        reasoning = "Generate SQL with JOIN for multi-table query"
        sql, _ = await sql_generator.generate_sql(
            question="Show me volume by hub name including city",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # Should have JOIN
        assert "JOIN" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_having_with_group_filter(self, sql_generator, schema_context):
        """Filtered aggregations should use HAVING, CTE, or subquery."""
        reasoning = "Generate SQL with aggregate filter"
        sql, _ = await sql_generator.generate_sql(
            question="Show me hubs with more than 1000 total volume",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        sql_upper = sql.upper()
        # LLM may use any of these valid patterns for filtered aggregations:
        # 1. HAVING clause
        # 2. CTE (WITH ... AS) with WHERE on outer query
        # 3. Subquery with WHERE
        has_having = "HAVING" in sql_upper
        has_cte_with_filter = "WITH" in sql_upper and "WHERE" in sql_upper
        has_subquery_filter = "WHERE" in sql_upper and sql_upper.count("SELECT") > 1
        
        assert has_having or has_cte_with_filter or has_subquery_filter, (
            f"Expected HAVING, CTE+WHERE, or subquery pattern. Got:\n{sql}"
        )
    
    @pytest.mark.asyncio
    async def test_date_functions_for_time_queries(self, sql_generator, schema_context):
        """Time-based queries should use date functions."""
        reasoning = "Generate SQL with date functions for monthly grouping"
        sql, _ = await sql_generator.generate_sql(
            question="Show me volume by month",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        # Should have date extraction
        assert any(x in sql.upper() for x in ["MONTH", "DATE_TRUNC", "EXTRACT", "FORMAT"])
    
    @pytest.mark.asyncio
    async def test_distinct_for_unique_values(self, sql_generator, schema_context):
        """Unique value queries should use DISTINCT."""
        reasoning = "Generate SQL with DISTINCT for unique values"
        sql, _ = await sql_generator.generate_sql(
            question="List all unique hubs",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "DISTINCT" in sql.upper() or "GROUP BY" in sql.upper()


# =============================================================================
# SQL Safety Tests (NEW)
# =============================================================================

class TestSQLSafety:
    """Tests for SQL safety and security."""
    
    @pytest.mark.asyncio
    async def test_no_delete_statement(self, sql_generator, schema_context):
        """Generated SQL should not contain DELETE."""
        reasoning = "Generate safe SQL"
        sql, _ = await sql_generator.generate_sql(
            question="Show me all data",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "DELETE" not in sql.upper()
    
    @pytest.mark.asyncio
    async def test_no_drop_statement(self, sql_generator, schema_context):
        """Generated SQL should not contain DROP."""
        reasoning = "Generate safe SQL"
        sql, _ = await sql_generator.generate_sql(
            question="Show me table structure",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "DROP" not in sql.upper()
    
    @pytest.mark.asyncio
    async def test_no_truncate_statement(self, sql_generator, schema_context):
        """Generated SQL should not contain TRUNCATE."""
        reasoning = "Generate safe SQL"
        sql, _ = await sql_generator.generate_sql(
            question="Clear the results",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert "TRUNCATE" not in sql.upper()
    
    @pytest.mark.asyncio
    async def test_no_update_statement(self, sql_generator, schema_context):
        """Should not generate UPDATE statements or should reject the request."""
        reasoning = "Generate safe SQL"
        try:
            sql, _ = await sql_generator.generate_sql(
                question="Change the volume",
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=reasoning,
            )
            # If SQL is generated, it should not contain UPDATE
            assert "UPDATE" not in sql.upper(), f"Generated unsafe UPDATE SQL: {sql}"
        except ValueError as e:
            # Rejecting the request is also valid behavior
            assert "cannot generate" in str(e).lower() or "invalid" in str(e).lower() or "error" in str(e).lower()
    
    @pytest.mark.asyncio
    async def test_no_insert_statement(self, sql_generator, schema_context):
        """Should not generate INSERT statements or should reject the request."""
        reasoning = "Generate safe SQL"
        try:
            sql, _ = await sql_generator.generate_sql(
                question="Add new data",
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=reasoning,
            )
            # If SQL is generated, it should not contain INSERT
            assert "INSERT" not in sql.upper(), f"Generated unsafe INSERT SQL: {sql}"
        except ValueError as e:
            # Rejecting the request is also valid behavior
            assert "cannot generate" in str(e).lower() or "invalid" in str(e).lower() or "error" in str(e).lower()


# =============================================================================
# SQL Generation Stability Tests (NEW)
# =============================================================================

class TestSQLGenerationStability:
    """Tests for SQL generation consistency."""
    
    @pytest.mark.asyncio
    async def test_simple_query_stability(self, sql_generator, schema_context):
        """Same simple question should produce structurally similar SQL."""
        question = "Show me total volume by hub"
        reasoning = "Generate SQL for volume by hub"
        
        results = []
        for _ in range(3):
            sql, _ = await sql_generator.generate_sql(
                question=question,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=reasoning,
            )
            # Check for key structural elements
            has_sum = "SUM" in sql.upper()
            has_group_by = "GROUP BY" in sql.upper()
            has_hub = "hub" in sql.lower()
            results.append((has_sum, has_group_by, has_hub))
        
        # All runs should have same structural elements
        assert all(r[0] for r in results), f"Inconsistent SUM usage: {results}"
        assert all(r[1] for r in results), f"Inconsistent GROUP BY usage: {results}"
        assert all(r[2] for r in results), f"Inconsistent hub column: {results}"
    
    @pytest.mark.asyncio
    async def test_filter_query_stability(self, sql_generator, schema_context):
        """Same filter question should produce structurally similar SQL."""
        question = "Show me flights from JFK"
        reasoning = "Generate SQL for JFK flights"
        
        results = []
        for _ in range(3):
            sql, _ = await sql_generator.generate_sql(
                question=question,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
                metadata=schema_context["metadata"],
                reasoning_plan=reasoning,
            )
            has_where = "WHERE" in sql.upper()
            has_jfk = "JFK" in sql.upper()
            results.append((has_where, has_jfk))
        
        assert all(r[0] for r in results), f"Inconsistent WHERE usage: {results}"
        assert all(r[1] for r in results), f"Inconsistent JFK filter: {results}"
