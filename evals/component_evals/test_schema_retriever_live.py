"""
Live API tests for SchemaRetriever.

These tests hit the real OpenAI API to evaluate vector search accuracy.
Run with: pytest evals/test_schema_retriever_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
- Qdrant must be running (or use mock)
- Each test costs ~$0.0001-0.001 (embedding pricing)
"""
import os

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
# Table Retrieval Tests
# =============================================================================

class TestTableRetrieval:
    """Tests for table retrieval via vector search."""
    
    @pytest.mark.asyncio
    async def test_retrieves_relevant_tables(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should retrieve tables semantically similar to question."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Which hubs have the most cargo volume?",
            organization=test_organization,
            max_tables=10,
        )
        assert len(result["tables"]) > 0
        assert len(result["tables"]) <= 10
        assert "ddls" in result
        assert len(result["ddls"]) == len(result["tables"])
        # Should include hub/cargo related tables
        table_names = " ".join(result["tables"]).lower()
        assert "hub" in table_names or "cargo" in table_names
    
    @pytest.mark.asyncio
    async def test_respects_max_tables_limit(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should respect max_tables limit."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me all data",
            organization=test_organization,
            max_tables=3,
        )
        assert len(result["tables"]) <= 3
    
    @pytest.mark.asyncio
    async def test_returns_ddls_for_tables(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should return DDL statements for retrieved tables."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        assert len(result["ddls"]) > 0
        # Each DDL should be a CREATE TABLE statement
        for ddl in result["ddls"]:
            assert "CREATE TABLE" in ddl.upper()
    
    @pytest.mark.asyncio
    async def test_returns_relationships(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should return table relationships."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me shipments and hubs",
            organization=test_organization,
        )
        assert "relationships" in result
        # Should have relationships if multiple tables retrieved
        if len(result["tables"]) > 1:
            assert len(result["relationships"]) > 0
    
    @pytest.mark.asyncio
    async def test_returns_metadata(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should return metadata about tables."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        assert "metadata" in result
        assert "quality_scores" in result["metadata"]
        assert "display_names" in result["metadata"]


# =============================================================================
# Required Tables Tests
# =============================================================================

class TestRequiredTables:
    """Tests for required table inclusion."""
    
    @pytest.mark.asyncio
    async def test_includes_required_tables(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should include required tables from tile metrics even if not semantically similar."""
        required_tables = ["iceberg.foundation.cargo_flights"]
        result = await schema_retriever.retrieve_relevant_schema(
            question="What's the trend?",
            organization=test_organization,
            required_table_names=required_tables,
        )
        # Should include cargo_flights even if question doesn't mention it
        table_names = " ".join(result["tables"]).lower()
        assert "cargo_flights" in table_names or "cargo" in table_names
    
    @pytest.mark.asyncio
    async def test_required_tables_not_duplicated(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should not duplicate tables if required table is already in results."""
        required_tables = ["iceberg.foundation.cargo_flights"]
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me cargo flights data",
            organization=test_organization,
            required_table_names=required_tables,
        )
        # Should not have duplicates
        assert len(result["tables"]) == len(set(result["tables"]))


# =============================================================================
# Conversation History Tests
# =============================================================================

class TestConversationHistory:
    """Tests for conversation history in schema retrieval."""
    
    @pytest.mark.asyncio
    async def test_uses_conversation_history(self, schema_retriever, test_organization, conversation_history, setup_mdl_and_qdrant):
        """Should use conversation history to improve retrieval."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="What about by region?",
            organization=test_organization,
            conversation_history=conversation_history,
        )
        # Should retrieve relevant tables based on history context
        assert len(result["tables"]) > 0
    
    @pytest.mark.asyncio
    async def test_history_improves_relevance(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Conversation history should improve table relevance."""
        # First question
        result1 = await schema_retriever.retrieve_relevant_schema(
            question="What's the total cargo volume?",
            organization=test_organization,
        )
        
        # Follow-up with history
        history = [{"question": "What's the total cargo volume?", "sql": "SELECT SUM(volume) FROM cargo_flights"}]
        result2 = await schema_retriever.retrieve_relevant_schema(
            question="What about by hub?",
            organization=test_organization,
            conversation_history=history,
        )
        
        # Both should retrieve cargo_flights
        assert "cargo" in " ".join(result1["tables"]).lower()
        assert "cargo" in " ".join(result2["tables"]).lower()


# =============================================================================
# List All Tables Tests
# =============================================================================

class TestListAllTables:
    """Tests for listing all tables (no semantic search)."""
    
    @pytest.mark.asyncio
    async def test_lists_all_tables(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should list all available tables without semantic search."""
        result = schema_retriever.list_all_tables(
            organization=test_organization,
            limit=50,
        )
        assert "tables" in result
        assert len(result["tables"]) > 0
        assert "metadata" in result
        assert "display_names" in result["metadata"]
    
    @pytest.mark.asyncio
    async def test_respects_limit(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should respect limit parameter."""
        result = schema_retriever.list_all_tables(
            organization=test_organization,
            limit=5,
        )
        assert len(result["tables"]) <= 5


# =============================================================================
# DDL Generation Tests
# =============================================================================

class TestDDLGeneration:
    """Tests for DDL generation from retrieved tables."""
    
    @pytest.mark.asyncio
    async def test_ddl_includes_column_types(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """DDLs should include column types."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me cargo flights",
            organization=test_organization,
        )
        for ddl in result["ddls"]:
            # Should have data types like VARCHAR, BIGINT, DOUBLE, DATE
            assert any(t in ddl.upper() for t in ["VARCHAR", "BIGINT", "DOUBLE", "DATE", "INT", "STRING"])
    
    @pytest.mark.asyncio
    async def test_ddl_includes_primary_key(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """DDLs should indicate primary keys."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me cargo flights",
            organization=test_organization,
        )
        # At least some DDLs should have NOT NULL (indicating primary key)
        ddl_text = " ".join(result["ddls"])
        assert "NOT NULL" in ddl_text.upper() or "id" in ddl_text.lower()
    
    @pytest.mark.asyncio
    async def test_ddl_includes_full_table_path(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """DDLs should include full table path (catalog.schema.table)."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me hubs",
            organization=test_organization,
        )
        for ddl in result["ddls"]:
            # Should have fully qualified table name
            assert "iceberg" in ddl.lower() or "foundation" in ddl.lower() or "." in ddl
    
    @pytest.mark.asyncio
    async def test_ddl_includes_comments(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """DDLs should include column descriptions as comments."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me cargo flights",
            organization=test_organization,
        )
        ddl_text = " ".join(result["ddls"])
        # Should have descriptions embedded (either as comments or in column names)
        assert "volume" in ddl_text.lower() or "hub" in ddl_text.lower()


# =============================================================================
# Relationship Extraction Tests
# =============================================================================

class TestRelationshipExtraction:
    """Tests for relationship extraction from schema."""
    
    @pytest.mark.asyncio
    async def test_extracts_foreign_keys(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should extract foreign key relationships."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me shipments with hub information",
            organization=test_organization,
        )
        if len(result["tables"]) > 1:
            # Should have relationship info
            assert "relationships" in result
            rel_text = " ".join(result["relationships"])
            # Should mention FK relationship
            assert "hub" in rel_text.lower() or "id" in rel_text.lower() or len(result["relationships"]) > 0
    
    @pytest.mark.asyncio
    async def test_relationships_format(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Relationships should be in join condition format."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me shipments with hubs",
            organization=test_organization,
        )
        for rel in result.get("relationships", []):
            # Should have = for join conditions
            assert "=" in rel or "." in rel
    
    @pytest.mark.asyncio
    async def test_handles_no_relationships(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should handle tables with no relationships gracefully."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="Show me cargo flights only",
            organization=test_organization,
            max_tables=1,
        )
        # Should still have relationships key even if empty
        assert "relationships" in result
    
    @pytest.mark.asyncio
    async def test_bidirectional_relationships(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should extract relationships regardless of query direction."""
        # Query from shipments perspective
        result1 = await schema_retriever.retrieve_relevant_schema(
            question="Which shipments belong to which hub?",
            organization=test_organization,
        )
        # Query from hubs perspective  
        result2 = await schema_retriever.retrieve_relevant_schema(
            question="Which hub has which shipments?",
            organization=test_organization,
        )
        # Both should find relationships if multiple tables
        if len(result1["tables"]) > 1 and len(result2["tables"]) > 1:
            assert len(result1["relationships"]) > 0 or len(result2["relationships"]) > 0


# =============================================================================
# Edge Cases Tests
# =============================================================================

class TestSchemaRetrieverEdgeCases:
    """Tests for edge cases in schema retrieval."""
    
    @pytest.mark.asyncio
    async def test_handles_empty_question(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Should handle empty questions gracefully."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="",
            organization=test_organization,
        )
        # Should return valid structure even for empty question
        assert "tables" in result
        assert "ddls" in result
        assert "relationships" in result
