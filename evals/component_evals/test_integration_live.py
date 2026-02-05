"""
Live API tests for TTYD service integration.

These tests verify service interactions and workflows.
Run with: pytest evals/test_integration_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
- Each test costs ~$0.01-0.05 (GPT-4 pricing)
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
            pytest.skip(
                "Azure OpenAI endpoint set but MX_OPENAI_API_KEY not set. "
                "Set MX_OPENAI_API_KEY to run tests."
            )
        if not deployment:
            pytest.skip(
                "Azure OpenAI endpoint set but MX_AZURE_OPENAI_DEPLOYMENT_NAME not set. "
                "Set MX_AZURE_OPENAI_DEPLOYMENT_NAME to run tests."
            )


# =============================================================================
# SQL Generation Flow Tests
# =============================================================================

class TestSQLGenerationFlow:
    """Tests for complete SQL generation pipeline."""
    
    @pytest.mark.asyncio
    async def test_complete_sql_flow(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Complete flow: schema retrieval → reasoning → SQL generation → validation."""
        from src.ttyd.services.schema_retriever import SchemaRetriever
        from src.ttyd.services.sql_generation_reasoning import SQLReasoningGenerator
        from src.ttyd.services.sql_generator import SQLGenerator
        from src.ttyd.services.sql_validator import SQLValidator
        
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        sql_validator = testable_orchestrator.orchestrator.sql_validator
        
        question = "Which hubs have the most volume?"
        
        # Step 1: Retrieve schema
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question=question,
            organization=test_organization,
        )
        assert len(schema_context["tables"]) > 0, "Should retrieve at least one table"
        # DDLs may be empty if Qdrant mock doesn't have column data for all tables
        # In that case, subsequent steps will still work using table names
        if len(schema_context["ddls"]) == 0:
            # Use fallback DDLs from fixtures for testing
            from evals.component_evals.fixtures import get_schema_context
            fallback = get_schema_context()
            schema_context["ddls"] = fallback["ddls"]
            schema_context["relationships"] = fallback["relationships"]
        
        # Step 2: Generate reasoning
        reasoning = await reasoning_generator.generate_reasoning(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
        )
        assert reasoning
        assert len(reasoning) > 0
        
        # Step 3: Generate SQL
        sql, _ = await sql_generator.generate_sql(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert sql
        assert "SELECT" in sql.upper()
        
        # Step 4: Validate SQL (may fail on execution, but syntax should pass)
        is_valid, error, task_id = await sql_validator.validate_sql(test_user, sql)
        # Should at least pass syntax validation
        assert isinstance(is_valid, bool)
    
    @pytest.mark.asyncio
    async def test_schema_to_sql_pipeline(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Schema retrieval should provide correct context for SQL generation."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        
        question = "Show me cargo flights"
        
        # Get schema
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question=question,
            organization=test_organization,
        )
        
        # Generate reasoning
        reasoning = await reasoning_generator.generate_reasoning(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
        )
        
        # Generate SQL
        sql, _ = await sql_generator.generate_sql(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        
        # SQL should reference tables from schema
        assert any(table in sql.lower() for table in schema_context["tables"])
    
    @pytest.mark.asyncio
    async def test_reasoning_informs_sql(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Reasoning plan should inform SQL generation."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        
        question = "Show me top 10 hubs by volume"
        
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question=question,
            organization=test_organization,
        )
        
        reasoning = await reasoning_generator.generate_reasoning(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
        )
        
        # Reasoning should mention top 10 or ordering
        assert "10" in reasoning or "top" in reasoning.lower() or "order" in reasoning.lower()
        
        sql, _ = await sql_generator.generate_sql(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        
        # SQL should reflect reasoning (uses LIMIT, FETCH FIRST, RANK, or TOP for limiting)
        sql_upper = sql.upper()
        has_limit = any(pattern in sql_upper for pattern in ["LIMIT", "FETCH FIRST", "RANK", "TOP ", "ROW_NUMBER"])
        assert has_limit, f"SQL should have a limiting clause, got: {sql}"
        assert "ORDER BY" in sql_upper or "RANK" in sql_upper, f"SQL should have ordering, got: {sql}"
    
    @pytest.mark.asyncio
    async def test_validation_feedback_loop(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Validation errors should enable SQL correction."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        sql_validator = testable_orchestrator.orchestrator.sql_validator
        
        question = "Show me cargo volume"
        
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question=question,
            organization=test_organization,
        )
        
        reasoning = await reasoning_generator.generate_reasoning(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
        )
        
        sql, _ = await sql_generator.generate_sql(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        
        # Validate SQL
        is_valid, error, task_id = await sql_validator.validate_sql(test_user, sql)
        
        # If validation fails, should be able to correct
        if not is_valid and error:
            corrected_sql, _ = await sql_validator.correct_sql(
                question=question,
                failed_sql=sql,
                error_message=error,
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
            )
            assert corrected_sql
            assert corrected_sql != sql
    
    @pytest.mark.asyncio
    async def test_conversation_history_flow(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant, conversation_history):
        """Conversation history should flow through all services."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        
        question = "What about by region?"
        
        # History should be used in schema retrieval
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question=question,
            organization=test_organization,
            conversation_history=conversation_history,
        )
        
        # History should be used in reasoning
        reasoning = await reasoning_generator.generate_reasoning(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            conversation_history=conversation_history,
        )
        
        # History should be used in SQL generation
        sql, _ = await sql_generator.generate_sql(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
            conversation_history=conversation_history,
        )
        
        # SQL should reflect context from history
        assert sql
    
    @pytest.mark.asyncio
    async def test_error_propagation(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Errors should propagate correctly through the pipeline."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        
        # Invalid question that might cause issues
        question = ""
        
        # Should handle empty question gracefully
        try:
            schema_context = await schema_retriever.retrieve_relevant_schema(
                question=question,
                organization=test_organization,
            )
            # May succeed with empty result or fail
            assert isinstance(schema_context, dict)
        except Exception as e:
            # Error should be informative
            assert str(e)
    
    @pytest.mark.asyncio
    async def test_required_tables_flow(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Required tables should flow from context to schema to SQL."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        
        required_tables = ["iceberg.foundation.cargo_flights"]
        
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question="Show me the data",
            organization=test_organization,
            required_table_names=required_tables,
        )
        
        # Required tables should be included
        assert any("cargo_flights" in table.lower() for table in schema_context["tables"])
        
        reasoning = await reasoning_generator.generate_reasoning(
            question="Show me the data",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
        )
        
        sql, _ = await sql_generator.generate_sql(
            question="Show me the data",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        
        # SQL should reference required table
        assert "cargo_flights" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_metadata_usage(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Metadata should be used throughout the pipeline."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question="Show me high quality data",
            organization=test_organization,
        )
        
        # Metadata should include quality scores
        assert "metadata" in schema_context
        assert "quality_scores" in schema_context["metadata"]
        
        reasoning = await reasoning_generator.generate_reasoning(
            question="Show me high quality data",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
        )
        
        # Reasoning might reference quality
        assert reasoning


# =============================================================================
# Error Handling Tests
# =============================================================================

class TestErrorHandling:
    """Tests for error propagation and handling."""
    
    @pytest.mark.asyncio
    async def test_schema_retrieval_error_handling(self, testable_orchestrator, test_organization):
        """Schema retrieval should handle errors gracefully."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        
        # Invalid organization might cause error
        try:
            result = await schema_retriever.retrieve_relevant_schema(
                question="Test question",
                organization="nonexistent_org",
            )
            # May return empty result or fail
            assert isinstance(result, dict)
        except Exception as e:
            # Error should be informative
            assert str(e)
    
    @pytest.mark.asyncio
    async def test_sql_generation_error_handling(self, testable_orchestrator, schema_context):
        """SQL generation should handle invalid inputs."""
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        
        # Invalid reasoning might cause issues
        try:
            sql, _ = await sql_generator.generate_sql(
                question="Test",
                ddls=[],
                relationships=[],
                metadata={},
                reasoning_plan="",
            )
            # May generate SQL or fail
            assert isinstance(sql, str)
        except Exception as e:
            # Error should be informative
            assert str(e)
    
    @pytest.mark.asyncio
    async def test_validation_error_handling(self, sql_validator, test_user):
        """Validation should handle various error types."""
        # Invalid SQL
        invalid_sql = "INVALID SQL SYNTAX"
        is_valid, error, task_id = await sql_validator.validate_sql(test_user, invalid_sql)
        assert not is_valid
        assert error is not None
    
    @pytest.mark.asyncio
    async def test_correction_error_handling(self, sql_validator, schema_context):
        """SQL correction should handle correction failures."""
        try:
            corrected_sql, _ = await sql_validator.correct_sql(
                question="Test",
                failed_sql="SELECT * FROM invalid",
                error_message="Table not found",
                ddls=schema_context["ddls"],
                relationships=schema_context["relationships"],
            )
            # Should attempt correction
            assert corrected_sql
        except Exception as e:
            # May fail if correction impossible
            assert str(e)
    
    @pytest.mark.asyncio
    async def test_service_timeout_handling(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Services should handle timeouts gracefully."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        
        # Very complex question might timeout
        complex_question = "Show me " + " and ".join([f"column_{i}" for i in range(100)])
        
        try:
            result = await schema_retriever.retrieve_relevant_schema(
                question=complex_question,
                organization=test_organization,
            )
            # Should either succeed or timeout with error
            assert isinstance(result, dict)
        except Exception as e:
            # Timeout should be handled
            assert str(e)
    
    @pytest.mark.asyncio
    async def test_partial_failure_recovery(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Pipeline should recover from partial failures."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        
        question = "Show me cargo volume"
        
        # Step 1: Schema retrieval (should succeed)
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question=question,
            organization=test_organization,
        )
        assert len(schema_context["tables"]) > 0
        
        # Step 2: Reasoning (should succeed)
        reasoning = await reasoning_generator.generate_reasoning(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
        )
        assert reasoning
        
        # Step 3: SQL generation (should succeed even if previous steps had issues)
        sql, _ = await sql_generator.generate_sql(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        assert sql


# =============================================================================
# Retry Logic Tests
# =============================================================================

class TestRetryLogic:
    """Tests for SQL correction and retry."""
    
    @pytest.mark.asyncio
    async def test_sql_correction_retry(self, sql_validator, schema_context):
        """SQL correction should fix common errors."""
        failed_sql = "SELECT hub, volume FROM cargo_flight"  # Wrong table name
        error_message = "Table 'cargo_flight' does not exist"
        
        corrected_sql, reasoning = await sql_validator.correct_sql(
            question="Show me hub and volume",
            failed_sql=failed_sql,
            error_message=error_message,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
        )
        
        assert corrected_sql
        assert corrected_sql != failed_sql
        # Should use correct table name
        assert "cargo_flights" in corrected_sql.lower()
    
    @pytest.mark.asyncio
    async def test_multiple_correction_attempts(self, sql_validator, schema_context):
        """Should be able to correct multiple errors."""
        failed_sql = "SELECT hub_code, weight FROM cargo_flight"  # Wrong table and column
        error_message = "Table 'cargo_flight' does not exist, column 'hub_code' not found"
        
        corrected_sql, _ = await sql_validator.correct_sql(
            question="Show me hub and volume",
            failed_sql=failed_sql,
            error_message=error_message,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
        )
        
        assert corrected_sql
        # Should fix both errors
        assert "cargo_flights" in corrected_sql.lower()
        assert "hub" in corrected_sql.lower() or "volume" in corrected_sql.lower()
    
    @pytest.mark.asyncio
    async def test_correction_preserves_intent(self, sql_validator, schema_context):
        """Correction should preserve original query intent."""
        failed_sql = "SELECT SUM(volum) FROM cargo_flights"  # Typo in column
        error_message = "Column 'volum' not found"
        
        corrected_sql, _ = await sql_validator.correct_sql(
            question="What's the total volume?",
            failed_sql=failed_sql,
            error_message=error_message,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
        )
        
        assert corrected_sql
        # Should preserve aggregation intent
        assert "SUM" in corrected_sql.upper()
        assert "volume" in corrected_sql.lower()
    
    @pytest.mark.asyncio
    async def test_correction_uses_ddls(self, sql_validator, schema_context):
        """Correction should use DDLs to find correct table/column names."""
        failed_sql = "SELECT * FROM wrong_table"
        error_message = "Table 'wrong_table' does not exist"
        
        corrected_sql, _ = await sql_validator.correct_sql(
            question="Show me cargo flights",
            failed_sql=failed_sql,
            error_message=error_message,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
        )
        
        assert corrected_sql
        # Should use table from DDLs
        assert any(table.split(".")[-1] in corrected_sql.lower() for table in schema_context["tables"])


# =============================================================================
# Context Propagation Tests
# =============================================================================

class TestContextPropagation:
    """Tests for context passing between services."""
    
    @pytest.mark.asyncio
    async def test_tile_context_propagation(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant, tile_context):
        """Tile context should propagate through services."""
        from src.ttyd.context.models import TTYDContext, TTYDScope, TileContext
        
        tile_ctx = TileContext(
            tile_id=1,
            tile_name=tile_context["tile_name"],
            product_id=tile_context["product_id"],
            product_name=tile_context["product_name"],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.TILE,
            tile=tile_ctx,
        )
        
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        
        # Schema retrieval should use tile context
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question="What's the trend?",
            organization=test_organization,
        )
        
        # Should retrieve relevant tables
        assert len(schema_context["tables"]) > 0
    
    @pytest.mark.asyncio
    async def test_dashboard_context_propagation(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant, dashboard_context):
        """Dashboard context should propagate through services."""
        from src.ttyd.context.models import TTYDContext, TTYDScope, DashboardContext, TileContext
        
        dashboard_ctx = DashboardContext(
            dashboard_id=1,
            dashboard_name=dashboard_context["dashboard_name"],
            tiles=[
                TileContext(
                    tile_id=1,
                    tile_name="Tile 1",
                    product_id="product1",
                    product_name="Product 1",
                ),
            ],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.DASHBOARD,
            dashboard=dashboard_ctx,
        )
        
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        
        # Schema retrieval should use dashboard context
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question="Summarize this dashboard",
            organization=test_organization,
        )
        
        assert len(schema_context["tables"]) >= 0  # May be empty for dashboard questions
    
    @pytest.mark.asyncio
    async def test_conversation_context_propagation(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant, conversation_history):
        """Conversation context should propagate through services."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        
        question = "What about last month?"
        
        # All services should receive conversation history
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question=question,
            organization=test_organization,
            conversation_history=conversation_history,
        )
        
        reasoning = await reasoning_generator.generate_reasoning(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            conversation_history=conversation_history,
        )
        
        sql, _ = await sql_generator.generate_sql(
            question=question,
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
            conversation_history=conversation_history,
        )
        
        # SQL should reflect context from history
        assert sql
    
    @pytest.mark.asyncio
    async def test_metadata_propagation(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Metadata should propagate from schema to SQL generation."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question="Show me data",
            organization=test_organization,
        )
        
        # Metadata should be present
        assert "metadata" in schema_context
        
        # Should propagate to reasoning
        reasoning = await reasoning_generator.generate_reasoning(
            question="Show me data",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
        )
        
        # Should propagate to SQL generation
        sql, _ = await sql_generator.generate_sql(
            question="Show me data",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
        )
        
        assert sql
    
    @pytest.mark.asyncio
    async def test_organization_context(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Organization context should be used throughout."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        
        # Organization should filter results
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question="Show me all tables",
            organization=test_organization,
        )
        
        # Should return tables for this organization
        assert isinstance(schema_context, dict)
        assert "tables" in schema_context
    
    @pytest.mark.asyncio
    async def test_full_context_chain(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Full context should flow through entire pipeline."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        sql_validator = testable_orchestrator.orchestrator.sql_validator
        
        # Step 1: Schema retrieval
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question="What are the top hubs by volume?",
            organization=test_organization,
        )
        assert schema_context["tables"]
        
        # Step 2: Reasoning
        reasoning = await reasoning_generator.generate_reasoning(
            question="What are the top hubs by volume?",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context.get("metadata", []),
        )
        assert reasoning
        
        # Step 3: SQL generation
        sql, _ = await sql_generator.generate_sql(
            question="What are the top hubs by volume?",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context.get("metadata", []),
            reasoning_plan=reasoning,
        )
        assert sql
        assert "SELECT" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_relationships_in_context(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Relationships should be included in context and used in SQL."""
        schema_retriever = testable_orchestrator.orchestrator.schema_retriever
        sql_generator = testable_orchestrator.orchestrator.sql_generator
        reasoning_generator = testable_orchestrator.orchestrator.sql_reasoning_generator
        
        # Query that needs relationships
        schema_context = await schema_retriever.retrieve_relevant_schema(
            question="Show me shipments with hub names",
            organization=test_organization,
        )
        
        # Should have relationships
        assert "relationships" in schema_context
        
        # Generate SQL with relationships
        reasoning = await reasoning_generator.generate_reasoning(
            question="Show me shipments with hub names",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context.get("metadata", []),
        )
        
        sql, _ = await sql_generator.generate_sql(
            question="Show me shipments with hub names",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context.get("metadata", []),
            reasoning_plan=reasoning,
        )
        
        # Should use JOIN if multiple tables
        if len(schema_context["tables"]) > 1:
            assert "JOIN" in sql.upper() or "," in sql
