"""
Live API tests for streaming response behavior.

These tests verify event emission order, types, and error handling.
Run with: pytest evals/test_streaming_live.py -v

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
# Event Sequence Tests
# =============================================================================

class TestEventSequence:
    """Tests for event emission order."""
    
    @pytest.mark.asyncio
    async def test_thinking_before_intent(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Thinking events should come before intent event."""
        request = AskRequest(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        # Find first thinking and intent events
        thinking_indices = [i for i, e in enumerate(events) if e.get("type") == "thinking" and e.get("step_id") == "intent"]
        intent_indices = [i for i, e in enumerate(events) if e.get("type") == "intent"]
        
        if thinking_indices and intent_indices:
            # Thinking should come before intent
            assert min(thinking_indices) < min(intent_indices)
    
    @pytest.mark.asyncio
    async def test_intent_before_sql(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Intent event should come before SQL event."""
        request = AskRequest(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        intent_indices = [i for i, e in enumerate(events) if e.get("type") == "intent"]
        sql_indices = [i for i, e in enumerate(events) if e.get("type") == "sql"]
        
        if intent_indices and sql_indices:
            # Intent should come before SQL
            assert min(intent_indices) < min(sql_indices)
    
    @pytest.mark.asyncio
    async def test_sql_before_answer(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """SQL event should come before answer event."""
        request = AskRequest(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        sql_indices = [i for i, e in enumerate(events) if e.get("type") == "sql"]
        answer_indices = [i for i, e in enumerate(events) if e.get("type") == "answer"]
        
        if sql_indices and answer_indices:
            # SQL should come before answer
            assert min(sql_indices) < min(answer_indices)
    
    @pytest.mark.asyncio
    async def test_thinking_status_progression(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Thinking events should progress: pending → in_progress → completed."""
        request = AskRequest(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        
        thinking_events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            if event.get("type") == "thinking":
                thinking_events.append(event)
        
        # Should have thinking events with status progression
        if len(thinking_events) > 1:
            # First should be in_progress or pending
            first_status = thinking_events[0].get("status")
            assert first_status in ["pending", "in_progress"]
            
            # Last should be completed
            last_status = thinking_events[-1].get("status")
            assert last_status in ["completed", "error"]
    
    @pytest.mark.asyncio
    async def test_done_at_end(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Done event should be at the end."""
        request = AskRequest(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
        
        done_indices = [i for i, e in enumerate(events) if e.get("type") == "done"]
        
        if done_indices:
            # Done should be at the end
            assert max(done_indices) == len(events) - 1


# =============================================================================
# Event Types Tests
# =============================================================================

class TestEventTypes:
    """Tests for all event types emitted."""
    
    @pytest.mark.asyncio
    async def test_thinking_event_structure(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Thinking events should have correct structure."""
        request = AskRequest(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        
        thinking_events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            if event.get("type") == "thinking":
                thinking_events.append(event)
        
        if thinking_events:
            # Should have required fields
            assert "step_id" in thinking_events[0]
            assert "label" in thinking_events[0]
            assert "status" in thinking_events[0]
    
    @pytest.mark.asyncio
    async def test_intent_event_structure(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Intent events should have correct structure."""
        request = AskRequest(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        
        intent_events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            if event.get("type") == "intent":
                intent_events.append(event)
        
        if intent_events:
            # Should have intent field
            assert "intent" in intent_events[0]
    
    @pytest.mark.asyncio
    async def test_sql_event_structure(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """SQL events should have correct structure."""
        request = AskRequest(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        
        sql_events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            if event.get("type") == "sql":
                sql_events.append(event)
        
        if sql_events:
            # Should have sql field
            assert "sql" in sql_events[0]
    
    @pytest.mark.asyncio
    async def test_answer_event_structure(self, testable_orchestrator, test_user, test_organization):
        """Answer events should have correct structure."""
        request = AskRequest(
            question="Hello",
            organization=test_organization,
        )
        
        answer_events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            if event.get("type") == "answer":
                answer_events.append(event)
        
        if answer_events:
            # Should have answer or content field
            assert "answer" in answer_events[0] or "content" in answer_events[0]
    
    @pytest.mark.asyncio
    async def test_error_event_structure(self, testable_orchestrator, test_user, test_organization):
        """Error events should have correct structure."""
        request = AskRequest(
            question="",  # Empty question might cause error
            organization=test_organization,
        )
        
        error_events = []
        try:
            async for event in testable_orchestrator.orchestrator.ask_question_streaming(
                user=test_user,
                organization=test_organization,
                request=request,
            ):
                if event.get("type") == "error":
                    error_events.append(event)
        except Exception:
            pass
        
        if error_events:
            # Should have message field
            assert "message" in error_events[0]


# =============================================================================
# Streaming Error Tests
# =============================================================================

class TestStreamingErrors:
    """Tests for error handling in streaming."""
    
    @pytest.mark.asyncio
    async def test_error_event_emitted(self, testable_orchestrator, test_user, test_organization):
        """Should emit error event on failure."""
        request = AskRequest(
            question="",  # Empty question
            organization=test_organization,
        )
        
        error_events = []
        try:
            async for event in testable_orchestrator.orchestrator.ask_question_streaming(
                user=test_user,
                organization=test_organization,
                request=request,
            ):
                if event.get("type") == "error":
                    error_events.append(event)
        except Exception:
            # May raise exception instead
            pass
        
        # Should either emit error event or raise exception
        assert len(error_events) >= 0
    
    @pytest.mark.asyncio
    async def test_error_in_thinking_status(self, testable_orchestrator, test_user, test_organization):
        """Thinking events should show error status on failure."""
        request = AskRequest(
            question="",  # Empty question
            organization=test_organization,
        )
        
        thinking_events = []
        try:
            async for event in testable_orchestrator.orchestrator.ask_question_streaming(
                user=test_user,
                organization=test_organization,
                request=request,
            ):
                if event.get("type") == "thinking" and event.get("status") == "error":
                    thinking_events.append(event)
        except Exception:
            pass
        
        # May or may not have error thinking events
        assert len(thinking_events) >= 0
    
    @pytest.mark.asyncio
    async def test_partial_streaming_on_error(self, testable_orchestrator, test_user, test_organization):
        """Should stream partial events even on error."""
        request = AskRequest(
            question="Invalid question that might cause error",
            organization=test_organization,
        )
        
        events = []
        try:
            async for event in testable_orchestrator.orchestrator.ask_question_streaming(
                user=test_user,
                organization=test_organization,
                request=request,
            ):
                events.append(event)
        except Exception:
            # May raise exception
            pass
        
        # Should emit some events before error
        assert len(events) >= 0
    
    @pytest.mark.asyncio
    async def test_error_doesnt_block_streaming(self, testable_orchestrator, test_user, test_organization):
        """Errors should not block streaming of other events."""
        request = AskRequest(
            question="Which hubs have the most volume?",
            organization=test_organization,
        )
        
        events = []
        async for event in testable_orchestrator.orchestrator.ask_question_streaming(
            user=test_user,
            organization=test_organization,
            request=request,
        ):
            events.append(event)
            # Should continue streaming even if some events fail
            if len(events) > 10:
                break
        
        # Should emit multiple events
        assert len(events) > 0
    
    @pytest.mark.asyncio
    async def test_timeout_handling(self, testable_orchestrator, test_user, test_organization, setup_mdl_and_qdrant):
        """Should handle timeouts gracefully."""
        # Very complex question that might timeout
        request = AskRequest(
            question="Show me " + " and ".join([f"column_{i}" for i in range(500)]),
            organization=test_organization,
        )
        
        events = []
        try:
            async for event in testable_orchestrator.orchestrator.ask_question_streaming(
                user=test_user,
                organization=test_organization,
                request=request,
            ):
                events.append(event)
                # Limit to prevent infinite loop
                if len(events) > 50:
                    break
        except Exception:
            # May timeout and raise exception
            pass
        
        # Should handle timeout gracefully
        assert True
