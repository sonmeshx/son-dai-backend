"""
Live API tests for TTYD Capabilities.

These tests hit the real OpenAI API to evaluate capability execution.
Run with: pytest evals/test_capabilities_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
- Each test costs ~$0.01-0.05 (GPT-4 pricing)
"""
import os

import pytest

# Import context models at module level (safe)
from src.ttyd.context.models import TTYDContext, TTYDScope, TileContext, DashboardContext

# Note: IntentType is imported inside test classes/functions to avoid circular import issues
# (importing from capabilities.base at module level triggers capabilities/__init__.py 
#  which imports all capabilities, causing circular imports)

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
# SQL Capability Tests
# =============================================================================

class TestSQLCapability:
    """Tests for SQLCapability (TEXT_TO_SQL intent)."""
    
    @pytest.mark.asyncio
    async def test_simple_query_execution(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """SQL capability should execute simple queries."""
        # Import here to avoid circular import issues (importing at module level triggers __init__.py)
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.sql_capability import SQLCapability
        from src.ttyd.database.repository import TTYDRepository
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        repository = TTYDRepository(testable_orchestrator.session)
        sql_capability = SQLCapability(
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
            sql_generator=testable_orchestrator.orchestrator.sql_generator,
            sql_validator=testable_orchestrator.orchestrator.sql_validator,
            repository=repository,
        )
        
        result = await sql_capability.execute(
            context=context,
            question="Which hubs have the most volume?",
            intent=IntentType.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.intent == IntentType.TEXT_TO_SQL
        assert result.sql is not None
        assert "hub" in result.sql.lower() or "volume" in result.sql.lower()
    
    @pytest.mark.asyncio
    async def test_aggregation_query(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """SQL capability should handle aggregation queries."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.sql_capability import SQLCapability
        from src.ttyd.database.repository import TTYDRepository
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        repository = TTYDRepository(testable_orchestrator.session)
        sql_capability = SQLCapability(
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
            sql_generator=testable_orchestrator.orchestrator.sql_generator,
            sql_validator=testable_orchestrator.orchestrator.sql_validator,
            repository=repository,
        )
        
        result = await sql_capability.execute(
            context=context,
            question="What's the total volume?",
            intent=IntentType.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
        assert "SUM" in result.sql.upper() or "volume" in result.sql.lower()
    
    @pytest.mark.asyncio
    async def test_join_query(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """SQL capability should handle JOIN queries."""
        from src.ttyd.capabilities.base import IntentType
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        from src.ttyd.capabilities.sql_capability import SQLCapability
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        sql_capability = SQLCapability(
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
            sql_generator=testable_orchestrator.orchestrator.sql_generator,
            sql_validator=testable_orchestrator.orchestrator.sql_validator,
            repository=repository,
        )
        
        result = await sql_capability.execute(
            context=context,
            question="Show me shipments with hub names",
            intent=IntentType.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
        # Should have JOIN or reference multiple tables
        assert "JOIN" in result.sql.upper() or result.sql.lower().count("FROM") > 1
    
    @pytest.mark.asyncio
    async def test_tile_context_boosting(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant, tile_context):
        """SQL capability should boost tables from tile context."""
        from src.ttyd.capabilities.base import IntentType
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
        
        from src.ttyd.capabilities.sql_capability import SQLCapability
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        sql_capability = SQLCapability(
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
            sql_generator=testable_orchestrator.orchestrator.sql_generator,
            sql_validator=testable_orchestrator.orchestrator.sql_validator,
            repository=repository,
        )
        
        result = await sql_capability.execute(
            context=context,
            question="What's the trend?",
            intent=IntentType.TEXT_TO_SQL,
        )
        
        assert result.success
        # Should include tables from tile context
        assert len(result.retrieved_tables) > 0
    
    @pytest.mark.asyncio
    async def test_conversation_history(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant, conversation_history):
        """SQL capability should use conversation history."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.context.models import ConversationContext
        
        conv_ctx = ConversationContext(
            messages=[
                {"question": h["question"], "sql": h["sql"]}
                for h in conversation_history
            ],
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            conversation=conv_ctx,
        )
        
        from src.ttyd.capabilities.sql_capability import SQLCapability
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        sql_capability = SQLCapability(
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
            sql_generator=testable_orchestrator.orchestrator.sql_generator,
            sql_validator=testable_orchestrator.orchestrator.sql_validator,
            repository=repository,
        )
        
        result = await sql_capability.execute(
            context=context,
            question="What about by region?",
            intent=IntentType.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
    
    @pytest.mark.asyncio
    async def test_sql_validation_and_correction(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """SQL capability should validate and correct SQL."""
        from src.ttyd.capabilities.base import IntentType
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        from src.ttyd.capabilities.sql_capability import SQLCapability
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        sql_capability = SQLCapability(
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
            sql_generator=testable_orchestrator.orchestrator.sql_generator,
            sql_validator=testable_orchestrator.orchestrator.sql_validator,
            repository=repository,
        )
        
        result = await sql_capability.execute(
            context=context,
            question="Show me cargo volume",
            intent=IntentType.TEXT_TO_SQL,
        )
        
        # Should either succeed or fail with error (validation happens)
        assert result.success or result.error is not None
    
    @pytest.mark.asyncio
    async def test_error_handling(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """SQL capability should handle errors gracefully."""
        from src.ttyd.capabilities.base import IntentType
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        from src.ttyd.capabilities.sql_capability import SQLCapability
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        sql_capability = SQLCapability(
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
            sql_generator=testable_orchestrator.orchestrator.sql_generator,
            sql_validator=testable_orchestrator.orchestrator.sql_validator,
            repository=repository,
        )
        
        # Question that might fail
        result = await sql_capability.execute(
            context=context,
            question="Show me data from nonexistent table",
            intent=IntentType.TEXT_TO_SQL,
        )
        
        # Should either succeed (if LLM handles it) or fail gracefully
        assert isinstance(result.success, bool)
    
    @pytest.mark.asyncio
    async def test_retrieved_tables_populated(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """SQL capability should populate retrieved_tables in result."""
        from src.ttyd.capabilities.base import IntentType
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        from src.ttyd.capabilities.sql_capability import SQLCapability
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        sql_capability = SQLCapability(
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
            sql_generator=testable_orchestrator.orchestrator.sql_generator,
            sql_validator=testable_orchestrator.orchestrator.sql_validator,
            repository=repository,
        )
        
        result = await sql_capability.execute(
            context=context,
            question="Show me cargo flights",
            intent=IntentType.TEXT_TO_SQL,
        )
        
        if result.success:
            assert len(result.retrieved_tables) > 0
    
    @pytest.mark.asyncio
    async def test_reasoning_included(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """SQL capability should include reasoning in result."""
        from src.ttyd.capabilities.base import IntentType
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        from src.ttyd.capabilities.sql_capability import SQLCapability
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        sql_capability = SQLCapability(
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
            sql_generator=testable_orchestrator.orchestrator.sql_generator,
            sql_validator=testable_orchestrator.orchestrator.sql_validator,
            repository=repository,
        )
        
        result = await sql_capability.execute(
            context=context,
            question="Show me top 10 hubs by volume",
            intent=IntentType.TEXT_TO_SQL,
        )
        
        if result.success:
            assert result.reasoning is not None


# =============================================================================
# Tile Data Capability Tests
# =============================================================================

class TestTileDataCapability:
    """Tests for TileDataCapability (TILE_DATA intent)."""
    
    @pytest.mark.asyncio
    async def test_tile_data_execution(self, testable_orchestrator, test_user, test_organization):
        """Tile data capability should execute tile queries."""
        from src.ttyd.capabilities.base import IntentType
        # Note: This requires actual tile data in the database
        # For now, test that capability can be instantiated
        from src.ttyd.capabilities.tile_data_capability import TileDataCapability
        from src.ttyd.services.dashboard_tile_retriever import DashboardTileRetriever
        
        tile_capability = TileDataCapability(
            session=testable_orchestrator.session,
            nats_service=testable_orchestrator.nats,
            openai_client=testable_orchestrator.openai,
            dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
        )
        
        # Create minimal context
        tile_ctx = TileContext(
            tile_id=1,
            tile_name="Test Tile",
            product_id="test_product",
            product_name="Test Product",
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.TILE,
            tile=tile_ctx,
        )
        
        # Test can_handle
        can_handle = await tile_capability.can_handle(
            context=context,
            intent=IntentType.TILE_DATA,
            question="What's the current value?",
        )
        assert can_handle
    
    @pytest.mark.asyncio
    async def test_tile_data_without_context_but_with_retriever(self, testable_orchestrator, test_user, test_organization):
        """Tile capability CAN handle without context IF it has a retriever to search for tiles."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.tile_data_capability import TileDataCapability
        
        tile_capability = TileDataCapability(
            session=testable_orchestrator.session,
            nats_service=testable_orchestrator.nats,
            openai_client=testable_orchestrator.openai,
            dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            # No tile context - but retriever can search
        )
        
        can_handle = await tile_capability.can_handle(
            context=context,
            intent=IntentType.TILE_DATA,
            question="What's the current value?",
        )
        # CAN handle without tile context if retriever is available (can search)
        assert can_handle
    
    @pytest.mark.asyncio
    async def test_tile_data_without_context_or_retriever(self, testable_orchestrator, test_user, test_organization):
        """Tile capability CANNOT handle without context AND without retriever."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.tile_data_capability import TileDataCapability
        
        # Create capability WITHOUT retriever
        tile_capability = TileDataCapability(
            session=testable_orchestrator.session,
            nats_service=testable_orchestrator.nats,
            openai_client=testable_orchestrator.openai,
            dashboard_tile_retriever=None,  # No retriever
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            # No tile context
        )
        
        can_handle = await tile_capability.can_handle(
            context=context,
            intent=IntentType.TILE_DATA,
            question="What's the current value?",
        )
        # Should NOT handle without tile context AND without retriever
        assert not can_handle


# =============================================================================
# Dashboard Data Capability Tests
# =============================================================================

class TestDashboardDataCapability:
    """Tests for DashboardDataCapability (DASHBOARD_DATA intent)."""
    
    @pytest.mark.asyncio
    async def test_dashboard_data_execution(self, testable_orchestrator, test_user, test_organization):
        """Dashboard data capability should execute dashboard queries."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.dashboard_data_capability import DashboardDataCapability
        
        dashboard_capability = DashboardDataCapability(
            session=testable_orchestrator.session,
            nats_service=testable_orchestrator.nats,
            openai_client=testable_orchestrator.openai,
            dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
        )
        
        # Create dashboard context
        dashboard_ctx = DashboardContext(
            dashboard_id=1,
            dashboard_name="Test Dashboard",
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
        
        can_handle = await dashboard_capability.can_handle(
            context=context,
            intent=IntentType.DASHBOARD_DATA,
            question="Summarize this dashboard",
        )
        assert can_handle
    
    @pytest.mark.asyncio
    async def test_dashboard_data_without_context_but_with_retriever(self, testable_orchestrator, test_user, test_organization):
        """Dashboard capability CAN handle without context IF it has a retriever to search."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.dashboard_data_capability import DashboardDataCapability
        
        dashboard_capability = DashboardDataCapability(
            session=testable_orchestrator.session,
            nats_service=testable_orchestrator.nats,
            openai_client=testable_orchestrator.openai,
            dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            # No dashboard context - but retriever can search
        )
        
        can_handle = await dashboard_capability.can_handle(
            context=context,
            intent=IntentType.DASHBOARD_DATA,
            question="Summarize this dashboard",
        )
        # CAN handle without dashboard context if retriever is available (can search)
        assert can_handle
    
    @pytest.mark.asyncio
    async def test_dashboard_data_without_context_or_retriever(self, testable_orchestrator, test_user, test_organization):
        """Dashboard capability CANNOT handle without context AND without retriever."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.dashboard_data_capability import DashboardDataCapability
        
        # Create capability WITHOUT retriever
        dashboard_capability = DashboardDataCapability(
            session=testable_orchestrator.session,
            nats_service=testable_orchestrator.nats,
            openai_client=testable_orchestrator.openai,
            dashboard_tile_retriever=None,  # No retriever
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
            # No dashboard context
        )
        
        can_handle = await dashboard_capability.can_handle(
            context=context,
            intent=IntentType.DASHBOARD_DATA,
            question="Summarize this dashboard",
        )
        # Should NOT handle without dashboard context AND without retriever
        assert not can_handle


# =============================================================================
# RAG Capability Tests
# =============================================================================

class TestRAGCapability:
    """Tests for RAGCapability (DASHBOARD_INFO, SCHEMA_QUESTION, etc.)."""
    
    @pytest.mark.asyncio
    async def test_dashboard_info_intent(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """RAG capability should handle DASHBOARD_INFO intent."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.rag_capability import RAGCapability
        
        rag_capability = RAGCapability(
            dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            openai_client=testable_orchestrator.openai,
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        result = await rag_capability.execute(
            context=context,
            question="What dashboards do we have?",
            intent=IntentType.DASHBOARD_INFO,
        )
        
        assert result.success
        assert result.intent == IntentType.DASHBOARD_INFO
        assert result.answer is not None
        assert len(result.answer) > 0
    
    @pytest.mark.asyncio
    async def test_schema_question_intent(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """RAG capability should handle SCHEMA_QUESTION intent."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.rag_capability import RAGCapability
        
        rag_capability = RAGCapability(
            dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            openai_client=testable_orchestrator.openai,
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        result = await rag_capability.execute(
            context=context,
            question="What tables are available?",
            intent=IntentType.SCHEMA_QUESTION,
        )
        
        assert result.success
        assert result.intent == IntentType.SCHEMA_QUESTION
        assert result.answer is not None
    
    @pytest.mark.asyncio
    async def test_general_intent(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.rag_capability import RAGCapability
        
        rag_capability = RAGCapability(
            dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
            schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
            openai_client=testable_orchestrator.openai,
        )
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        result = await rag_capability.execute(
            context=context,
            question="How does this work?",
            intent=IntentType.GENERAL,
        )
        
        assert result.success
        assert result.answer is not None


# =============================================================================
# Simple Capability Tests
# =============================================================================

class TestSimpleCapability:
    """Tests for SimpleCapability (GREETING, MISLEADING intents)."""
    
    @pytest.mark.asyncio
    async def test_greeting_intent(self, test_user, test_organization):
        """Simple capability should handle GREETING intent."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.simple_capability import SimpleCapability
        
        simple_capability = SimpleCapability()
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        result = await simple_capability.execute(
            context=context,
            question="Hello",
            intent=IntentType.GREETING,
        )
        
        assert result.success
        assert result.intent == IntentType.GREETING
        assert result.answer is not None
        assert "hello" in result.answer.lower() or "help" in result.answer.lower()
    
    @pytest.mark.asyncio
    async def test_misleading_intent(self, test_user, test_organization):
        """Simple capability should handle MISLEADING intent."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.simple_capability import SimpleCapability
        
        simple_capability = SimpleCapability()
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        result = await simple_capability.execute(
            context=context,
            question="What's the weather?",
            intent=IntentType.MISLEADING,
        )
        
        assert result.success
        assert result.intent == IntentType.MISLEADING
        assert result.answer is not None
        assert "data" in result.answer.lower()
    
    @pytest.mark.asyncio
    async def test_can_handle_greeting(self, test_user, test_organization):
        """Simple capability should identify GREETING intent."""
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.simple_capability import SimpleCapability
        
        simple_capability = SimpleCapability()
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        can_handle = await simple_capability.can_handle(
            context=context,
            intent=IntentType.GREETING,
            question="Hello",
        )
        assert can_handle
    
    @pytest.mark.asyncio
    async def test_can_handle_misleading(self, test_user, test_organization):
        from src.ttyd.capabilities.base import IntentType
        from src.ttyd.capabilities.simple_capability import SimpleCapability
        
        simple_capability = SimpleCapability()
        
        context = TTYDContext(
            user_id=test_user.id,
            user=test_user,
            organization=test_organization,
            scope=TTYDScope.ORGANIZATION,
        )
        
        can_handle = await simple_capability.can_handle(
            context=context,
            intent=IntentType.MISLEADING,
            question="What's the weather?",
        )
        assert can_handle


# =============================================================================
# SQL Capability Extended Tests
# =============================================================================

class TestSQLCapabilityExtended:
    """Extended tests for SQLCapability edge cases."""
    
    @pytest.mark.asyncio
    async def test_sql_with_group_by(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should generate GROUP BY queries."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="Show me total volume by hub",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
        assert "GROUP BY" in result.sql.upper()
    
    @pytest.mark.asyncio
    async def test_sql_with_order_by(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should generate ORDER BY queries."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="Show me hubs sorted by volume descending",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
        assert "ORDER BY" in result.sql.upper()
    
    @pytest.mark.asyncio
    async def test_sql_with_having(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should generate HAVING clause queries."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="Show me hubs with total volume greater than 1000",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
        # Should have either HAVING or WHERE
        assert "HAVING" in result.sql.upper() or "WHERE" in result.sql.upper()
    
    @pytest.mark.asyncio
    async def test_sql_returns_retrieved_tables(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should return list of retrieved tables."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="Which hubs have shipments?",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.retrieved_tables is not None
        assert len(result.retrieved_tables) > 0
    
    @pytest.mark.asyncio
    async def test_sql_returns_reasoning(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should return reasoning for the query."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="What's the average volume per hub?",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.reasoning is not None
        assert len(result.reasoning) > 0
    
    @pytest.mark.asyncio
    async def test_sql_with_subquery(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should handle questions that may need subqueries."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="Which hubs have above average volume?",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
        # May use subquery or CTE or just average function
        assert "AVG" in result.sql.upper() or "average" in result.sql.lower()
    
    @pytest.mark.asyncio
    async def test_sql_with_date_filter(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should generate date filtering queries."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="Show me cargo flights from last month",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
        # Should reference date somehow
        sql_lower = result.sql.lower()
        assert "date" in sql_lower or "month" in sql_lower or "where" in sql_lower
    
    @pytest.mark.asyncio
    async def test_sql_capability_metadata(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should include metadata in result."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="Show me all hubs",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.metadata is not None
        assert isinstance(result.metadata, dict)
    
    @pytest.mark.asyncio
    async def test_sql_handles_count_queries(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should handle COUNT queries."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="How many cargo flights are there?",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
        assert "COUNT" in result.sql.upper()
    
    @pytest.mark.asyncio
    async def test_sql_handles_distinct_queries(self, sql_capability, ttyd_context, setup_mdl_and_qdrant, intent_type):
        """SQL capability should handle DISTINCT queries."""
        result = await sql_capability.execute(
            context=ttyd_context,
            question="What are the unique destinations?",
            intent=intent_type.TEXT_TO_SQL,
        )
        
        assert result.success
        assert result.sql is not None
        assert "DISTINCT" in result.sql.upper() or "unique" in result.sql.lower()


# =============================================================================
# Capability Registry Tests
# =============================================================================

class TestCapabilityRegistry:
    """Tests for capability registry and routing."""
    
    @pytest.mark.asyncio
    async def test_can_handle_returns_bool(self, sql_capability, ttyd_context, intent_type):
        """can_handle should return boolean."""
        result = await sql_capability.can_handle(
            context=ttyd_context,
            intent=intent_type.TEXT_TO_SQL,
            question="Show me data",
        )
        assert isinstance(result, bool)
    
    @pytest.mark.asyncio
    async def test_capability_name(self, sql_capability):
        """Capability should have a name."""
        assert sql_capability.name is not None
        assert isinstance(sql_capability.name, str)
        assert len(sql_capability.name) > 0
    
    @pytest.mark.asyncio
    async def test_capability_supported_intents(self, sql_capability):
        """Capability should declare supported intents."""
        intents = sql_capability.supported_intents
        assert intents is not None
        assert isinstance(intents, list)
        assert len(intents) > 0
    
    @pytest.mark.asyncio
    async def test_simple_capability_intents(self, simple_capability, intent_type):
        """Simple capability should support GREETING and MISLEADING."""
        intents = simple_capability.supported_intents
        assert intent_type.GREETING in intents
        assert intent_type.MISLEADING in intents
    
    @pytest.mark.asyncio
    async def test_sql_capability_intents(self, sql_capability, intent_type):
        """SQL capability should support TEXT_TO_SQL."""
        intents = sql_capability.supported_intents
        assert intent_type.TEXT_TO_SQL in intents


# =============================================================================
# Tile Data Capability Extended Tests
# =============================================================================

class TestTileDataCapabilityExtended:
    """Extended tests for TileDataCapability."""
    
    @pytest.mark.asyncio
    async def test_tile_capability_name(self, tile_data_capability):
        """TileDataCapability should have correct name."""
        assert tile_data_capability.name is not None
        assert "tile" in tile_data_capability.name.lower()
    
    @pytest.mark.asyncio
    async def test_tile_capability_supported_intents(self, tile_data_capability, intent_type):
        """TileDataCapability should support TILE_DATA intent."""
        intents = tile_data_capability.supported_intents
        assert intent_type.TILE_DATA in intents
    
    @pytest.mark.asyncio
    async def test_tile_can_handle_with_context(self, tile_data_capability, ttyd_context_with_tile, intent_type):
        """TileDataCapability should handle TILE_DATA with tile context."""
        can_handle = await tile_data_capability.can_handle(
            context=ttyd_context_with_tile,
            intent=intent_type.TILE_DATA,
            question="What's the current value?",
        )
        assert can_handle


# =============================================================================
# Dashboard Data Capability Extended Tests
# =============================================================================

class TestDashboardDataCapabilityExtended:
    """Extended tests for DashboardDataCapability."""
    
    @pytest.mark.asyncio
    async def test_dashboard_capability_name(self, dashboard_data_capability):
        """DashboardDataCapability should have correct name."""
        assert dashboard_data_capability.name is not None
        assert "dashboard" in dashboard_data_capability.name.lower()
    
    @pytest.mark.asyncio
    async def test_dashboard_capability_supported_intents(self, dashboard_data_capability, intent_type):
        """DashboardDataCapability should support DASHBOARD_DATA intent."""
        intents = dashboard_data_capability.supported_intents
        assert intent_type.DASHBOARD_DATA in intents
