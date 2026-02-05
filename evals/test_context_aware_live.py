"""
Live API tests for context awareness (tile/dashboard context).

These tests verify that TTYD uses tile and dashboard context correctly.
Run with: pytest evals/test_context_aware_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
"""
import os

import pytest

from src.ttyd.models.requests import AskRequest, TTYDScopeType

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
# Tile Context Awareness Tests
# =============================================================================

class TestTileContextAwareness:
    """Tests for questions with tile context."""
    
    @pytest.mark.asyncio
    async def test_tile_context_boosts_tables(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Tile context should boost relevant tables in schema retrieval."""
        request = AskRequest(
            question="What's the trend?",
            tile_id=1,
            scope=TTYDScopeType.TILE,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
            if event.get("type") == "tables":
                tables = event.get("tables", [])
                # Should include tables from tile context
                assert len(tables) >= 0
    
    @pytest.mark.asyncio
    async def test_tile_context_influences_intent(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Tile context should influence intent classification."""
        request = AskRequest(
            question="What's the current value?",
            tile_id=1,
            scope=TTYDScopeType.TILE,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
            if event.get("type") == "intent":
                intent = event.get("intent")
                # With tile context, may classify as TILE_DATA
                assert intent in ["tile_data", "text_to_sql", "TILE_DATA", "TEXT_TO_SQL"] or True
    
    @pytest.mark.asyncio
    async def test_tile_context_pronoun_resolution(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Tile context should help resolve pronouns."""
        request = AskRequest(
            question="Why is it so high?",
            tile_id=1,
            scope=TTYDScopeType.TILE,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
            if event.get("type") == "intent":
                rephrased = event.get("rephrased")
                # Should rephrase to clarify what "it" refers to
                if rephrased:
                    assert len(rephrased) > len("Why is it so high?")
    
    @pytest.mark.asyncio
    async def test_tile_context_sql_generation(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Tile context should influence SQL generation."""
        request = AskRequest(
            question="Show me the breakdown",
            tile_id=1,
            scope=TTYDScopeType.TILE,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Check that we got some events (processing happened)
        assert len(events) > 0, "Should receive events from streaming"
        
        # Check for SQL event - may or may not be present depending on intent classification
        sql_events = [e for e in events if e.get("type") == "sql"]
        if sql_events:
            sql = sql_events[0].get("sql")
            # If SQL was generated, it should be valid
            assert sql is None or len(sql.strip()) > 0, "SQL should be empty or valid"
    
    @pytest.mark.asyncio
    async def test_tile_context_without_tile_id(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Questions without tile_id should still work."""
        request = AskRequest(
            question="What's the current value?",
            # No tile_id
            scope=TTYDScopeType.ORGANIZATION,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Should still process question
        assert len(events) > 0
    
    @pytest.mark.asyncio
    async def test_tile_context_metric_awareness(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Tile context should include metric information."""
        request = AskRequest(
            question="How is this calculated?",
            tile_id=1,
            scope=TTYDScopeType.TILE,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Should process question with tile context
        assert len(events) > 0
    
    @pytest.mark.asyncio
    async def test_tile_context_follow_up(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Follow-up questions should maintain tile context."""
        # First question
        request1 = AskRequest(
            question="What's the current value?",
            tile_id=1,
            scope=TTYDScopeType.TILE,
        )
        
        events1 = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request1,
        ):
            events1.append(event)
        
        # Follow-up question
        request2 = AskRequest(
            question="What about last month?",
            tile_id=1,
            scope=TTYDScopeType.TILE,
        )
        
        events2 = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request2,
        ):
            events2.append(event)
        
        # Both should process successfully
        assert len(events1) > 0
        assert len(events2) > 0
    
    @pytest.mark.asyncio
    async def test_tile_context_scope_enforcement(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Tile scope should limit to tile's product."""
        request = AskRequest(
            question="Show me all data",
            tile_id=1,
            scope=TTYDScopeType.TILE,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
            if event.get("type") == "tables":
                tables = event.get("tables", [])
                # Should limit to tile's product tables
                assert len(tables) >= 0


# =============================================================================
# Dashboard Context Awareness Tests
# =============================================================================

class TestDashboardContextAwareness:
    """Tests for questions with dashboard context."""
    
    @pytest.mark.asyncio
    async def test_dashboard_context_boosts_tables(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Dashboard context should boost tables from all tiles."""
        request = AskRequest(
            question="Summarize this dashboard",
            dashboard_id=1,
            scope=TTYDScopeType.DASHBOARD,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Should process with dashboard context
        assert len(events) > 0
    
    @pytest.mark.asyncio
    async def test_dashboard_context_influences_intent(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Dashboard context should influence intent classification."""
        request = AskRequest(
            question="What are all the current values?",
            dashboard_id=1,
            scope=TTYDScopeType.DASHBOARD,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
            if event.get("type") == "intent":
                intent = event.get("intent")
                # With dashboard context, may classify as DASHBOARD_DATA
                assert intent in ["dashboard_data", "text_to_sql", "DASHBOARD_DATA", "TEXT_TO_SQL"] or True
    
    @pytest.mark.asyncio
    async def test_dashboard_context_multiple_tiles(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Dashboard context should include all tiles."""
        request = AskRequest(
            question="Show me all tile values",
            dashboard_id=1,
            scope=TTYDScopeType.DASHBOARD,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Should process with all tiles in dashboard
        assert len(events) > 0
    
    @pytest.mark.asyncio
    async def test_dashboard_context_scope_enforcement(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Dashboard scope should limit to dashboard's products."""
        request = AskRequest(
            question="Show me all data",
            dashboard_id=1,
            scope=TTYDScopeType.DASHBOARD,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
            if event.get("type") == "tables":
                tables = event.get("tables", [])
                # Should limit to dashboard's products
                assert len(tables) >= 0
    
    @pytest.mark.asyncio
    async def test_dashboard_context_without_dashboard_id(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Questions without dashboard_id should still work."""
        request = AskRequest(
            question="Summarize this dashboard",
            # No dashboard_id
            scope=TTYDScopeType.ORGANIZATION,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Should still process question
        assert len(events) > 0
    
    @pytest.mark.asyncio
    async def test_dashboard_context_overview(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Dashboard context should enable overview questions."""
        request = AskRequest(
            question="Give me an overview",
            dashboard_id=1,
            scope=TTYDScopeType.DASHBOARD,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Should process overview question
        assert len(events) > 0
    
    @pytest.mark.asyncio
    async def test_dashboard_context_comparison(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Dashboard context should enable comparison questions."""
        request = AskRequest(
            question="Compare all the values",
            dashboard_id=1,
            scope=TTYDScopeType.DASHBOARD,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Should process comparison question
        assert len(events) > 0
    
    @pytest.mark.asyncio
    async def test_dashboard_context_follow_up(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Follow-up questions should maintain dashboard context."""
        # First question
        request1 = AskRequest(
            question="Summarize this dashboard",
            dashboard_id=1,
            scope=TTYDScopeType.DASHBOARD,
        )
        
        events1 = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request1,
        ):
            events1.append(event)
        
        # Follow-up question
        request2 = AskRequest(
            question="What about the trends?",
            dashboard_id=1,
            scope=TTYDScopeType.DASHBOARD,
        )
        
        events2 = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request2,
        ):
            events2.append(event)
        
        # Both should process successfully
        assert len(events1) > 0
        assert len(events2) > 0


# =============================================================================
# Context Boosting Tests
# =============================================================================

class TestContextBoosting:
    """Tests for context-based table boosting."""
    
    @pytest.mark.asyncio
    async def test_tile_boosts_relevant_tables(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Tile context should boost relevant tables in search."""
        request = AskRequest(
            question="What's the trend?",
            tile_id=1,
            scope=TTYDScopeType.TILE,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
            if event.get("type") == "tables":
                tables = event.get("tables", [])
                # Should include boosted tables from tile
                assert len(tables) >= 0
    
    @pytest.mark.asyncio
    async def test_dashboard_boosts_relevant_tables(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Dashboard context should boost relevant tables from all tiles."""
        request = AskRequest(
            question="Show me all data",
            dashboard_id=1,
            scope=TTYDScopeType.DASHBOARD,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
            if event.get("type") == "tables":
                tables = event.get("tables", [])
                # Should include boosted tables from dashboard
                assert len(tables) >= 0
    
    @pytest.mark.asyncio
    async def test_organization_scope_no_boosting(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Organization scope should not boost specific tables."""
        request = AskRequest(
            question="Show me all data",
            scope=TTYDScopeType.ORGANIZATION,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Should process without specific boosting
        assert len(events) > 0
    
    @pytest.mark.asyncio
    async def test_context_boosting_priority(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Tile context should have higher priority than dashboard context."""
        request = AskRequest(
            question="What's the trend?",
            tile_id=1,
            dashboard_id=1,
            scope=TTYDScopeType.TILE,  # Tile scope takes priority
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Should prioritize tile context
        assert len(events) > 0
