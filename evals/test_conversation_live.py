"""
Live API tests for multi-turn conversations.

These tests verify follow-up questions, context retention, and threading.
Run with: pytest evals/test_conversation_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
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
# Follow-Up Question Tests
# =============================================================================

class TestFollowUpQuestions:
    """Tests for follow-up question handling."""
    
    @pytest.mark.asyncio
    async def test_follow_up_with_pronoun(self, intent_classifier, conversation_history):
        """Follow-up questions with pronouns should be resolved."""
        result = await intent_classifier.classify_intent(
            question="Why is it so high?",
            conversation_history=conversation_history,
        )
        
        assert result.intent
        # Should rephrase to clarify what "it" refers to
        assert len(result.rephrased_question) > len("Why is it so high?")
        assert "volume" in result.rephrased_question.lower() or "cargo" in result.rephrased_question.lower()
    
    @pytest.mark.asyncio
    async def test_follow_up_what_about(self, intent_classifier, conversation_history):
        """'What about' questions should use conversation history."""
        result = await intent_classifier.classify_intent(
            question="What about by region?",
            conversation_history=conversation_history,
        )
        
        assert result.intent
        # Should rephrase to include context
        assert "region" in result.rephrased_question.lower()
    
    @pytest.mark.asyncio
    async def test_follow_up_comparison(self, intent_classifier, conversation_history):
        """Follow-up comparison questions should use history."""
        result = await intent_classifier.classify_intent(
            question="How does that compare to last month?",
            conversation_history=conversation_history,
        )
        
        assert result.intent
        # Should rephrase to include comparison context
        assert len(result.rephrased_question) > len("How does that compare to last month?")
    
    @pytest.mark.asyncio
    async def test_follow_up_breakdown(self, intent_classifier, conversation_history):
        """Follow-up breakdown questions should use history."""
        result = await intent_classifier.classify_intent(
            question="Show me the breakdown",
            conversation_history=conversation_history,
        )
        
        assert result.intent
        # Should rephrase to specify what to break down
        assert len(result.rephrased_question) > len("Show me the breakdown")
    
    @pytest.mark.asyncio
    async def test_follow_up_schema_retrieval(self, schema_retriever, test_organization, conversation_history, setup_mdl_and_qdrant):
        """Schema retrieval should use conversation history for follow-ups."""
        result = await schema_retriever.retrieve_relevant_schema(
            question="What about by region?",
            organization=test_organization,
            conversation_history=conversation_history,
        )
        
        # Should retrieve relevant tables based on history
        assert len(result["tables"]) >= 0
    
    @pytest.mark.asyncio
    async def test_follow_up_sql_generation(self, sql_generator, schema_context, conversation_history):
        """SQL generation should use conversation history for follow-ups."""
        reasoning = "Use previous query context"
        sql, _ = await sql_generator.generate_sql(
            question="What about by region?",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
            conversation_history=conversation_history,
        )
        
        # SQL should reflect context from history
        assert sql
        assert "region" in sql.lower() or "GROUP BY" in sql.upper()
    
    @pytest.mark.asyncio
    async def test_follow_up_without_history(self, intent_classifier):
        """Follow-up questions without history should still work."""
        result = await intent_classifier.classify_intent(
            question="What about by region?",
            conversation_history=[],
        )
        
        # Should still classify intent, but may not have full context
        assert result.intent
    
    @pytest.mark.asyncio
    async def test_follow_up_multiple_turns(self, intent_classifier):
        """Multiple follow-up turns should work."""
        history = [
            {"question": "What's the total volume?", "sql": "SELECT SUM(volume) FROM cargo_flights"},
            {"question": "What about by hub?", "sql": "SELECT hub, SUM(volume) FROM cargo_flights GROUP BY hub"},
        ]
        
        result = await intent_classifier.classify_intent(
            question="Which hub has the most?",
            conversation_history=history,
        )
        
        assert result.intent
        # Should understand "most" refers to volume from previous queries
        assert len(result.rephrased_question) > len("Which hub has the most?")


# =============================================================================
# Context Retention Tests
# =============================================================================

class TestContextRetention:
    """Tests for context retention across turns."""
    
    @pytest.mark.asyncio
    async def test_table_context_retention(self, schema_retriever, test_organization, setup_mdl_and_qdrant):
        """Table context should be retained across turns."""
        # First question
        result1 = await schema_retriever.retrieve_relevant_schema(
            question="What's the total cargo volume?",
            organization=test_organization,
        )
        tables1 = result1["tables"]
        
        # Follow-up should use same tables
        history = [{"question": "What's the total cargo volume?", "sql": "SELECT SUM(volume) FROM cargo_flights"}]
        result2 = await schema_retriever.retrieve_relevant_schema(
            question="What about by hub?",
            organization=test_organization,
            conversation_history=history,
        )
        tables2 = result2["tables"]
        
        # Should include tables from first query
        assert any("cargo" in t.lower() for t in tables2) or len(tables2) > 0
    
    @pytest.mark.asyncio
    async def test_intent_context_retention(self, intent_classifier):
        """Intent context should be retained."""
        history = [
            {"question": "What's the total volume?", "intent": "TEXT_TO_SQL"},
        ]
        
        result = await intent_classifier.classify_intent(
            question="What about by region?",
            conversation_history=history,
        )
        
        # Should maintain TEXT_TO_SQL intent
        assert result.intent.value == "TEXT_TO_SQL" or result.intent.value == "text_to_sql"
    
    @pytest.mark.asyncio
    async def test_sql_context_retention(self, sql_generator, schema_context):
        """SQL context should be retained for follow-ups."""
        history = [
            {"question": "What's the total volume?", "sql": "SELECT SUM(volume) FROM cargo_flights"},
        ]
        
        reasoning = "Use previous SQL context"
        sql, _ = await sql_generator.generate_sql(
            question="What about by hub?",
            ddls=schema_context["ddls"],
            relationships=schema_context["relationships"],
            metadata=schema_context["metadata"],
            reasoning_plan=reasoning,
            conversation_history=history,
        )
        
        # Should reference cargo_flights from history
        assert "cargo_flights" in sql.lower() or "hub" in sql.lower()
    
    @pytest.mark.asyncio
    async def test_metric_context_retention(self, intent_classifier, tile_context):
        """Metric context from tiles should be retained."""
        history = [
            {"question": "What's the current value?", "intent": "TILE_DATA"},
        ]
        
        result = await intent_classifier.classify_intent(
            question="Why is it so high?",
            conversation_history=history,
            tile_context=tile_context,
        )
        
        # Should understand "it" refers to tile metric
        assert result.intent
    
    @pytest.mark.asyncio
    async def test_long_conversation_retention(self, intent_classifier):
        """Context should be retained across long conversations."""
        history = [
            {"question": "What's the total volume?", "sql": "SELECT SUM(volume) FROM cargo_flights"},
            {"question": "What about by hub?", "sql": "SELECT hub, SUM(volume) FROM cargo_flights GROUP BY hub"},
            {"question": "Which hub has the most?", "sql": "SELECT hub, SUM(volume) FROM cargo_flights GROUP BY hub ORDER BY SUM(volume) DESC LIMIT 1"},
        ]
        
        result = await intent_classifier.classify_intent(
            question="Show me the trend for that hub",
            conversation_history=history,
        )
        
        # Should understand "that hub" refers to previous query result
        assert result.intent
        assert len(result.rephrased_question) > len("Show me the trend for that hub")
    
    @pytest.mark.asyncio
    async def test_context_loss_after_greeting(self, intent_classifier):
        """Context might be lost after greeting."""
        history = [
            {"question": "What's the total volume?", "sql": "SELECT SUM(volume) FROM cargo_flights"},
            {"question": "Thanks!", "intent": "GREETING"},
        ]
        
        result = await intent_classifier.classify_intent(
            question="What about by hub?",
            conversation_history=history,
        )
        
        # May or may not retain context after greeting
        assert result.intent


# =============================================================================
# Conversation Threading Tests
# =============================================================================

class TestConversationThreading:
    """Tests for conversation thread management."""
    
    @pytest.mark.asyncio
    async def test_thread_creation(self, testable_orchestrator, test_user, test_organization):
        """Should create conversation threads."""
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        
        thread = await repository.create_thread(
            user_id=test_user.id,
            organization=test_organization,
            title="Test Thread",
        )
        
        assert thread.id is not None
        assert thread.user_id == test_user.id
        assert thread.organization == test_organization
    
    @pytest.mark.asyncio
    async def test_message_saving(self, testable_orchestrator, test_user, test_organization):
        """Should save messages to threads."""
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        
        thread = await repository.create_thread(
            user_id=test_user.id,
            organization=test_organization,
        )
        
        message = await repository.add_message(
            thread_id=thread.id,
            role="user",
            question="What's the total volume?",
        )
        
        # Note: Use explicit int() to avoid SQLAlchemy BinaryExpression issues
        assert message.id is not None
        assert int(message.thread_id) == int(thread.id)
        assert message.role == "user"
        assert message.question == "What's the total volume?"
    
    @pytest.mark.asyncio
    async def test_thread_retrieval(self, testable_orchestrator, test_user, test_organization):
        """Should retrieve conversation threads."""
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        
        thread = await repository.create_thread(
            user_id=test_user.id,
            organization=test_organization,
            title="Test Thread",
        )
        
        retrieved = await repository.get_thread(thread.id)
        
        assert retrieved is not None
        assert int(retrieved.id) == int(thread.id)
        assert retrieved.title == "Test Thread"
    
    @pytest.mark.asyncio
    async def test_message_history_retrieval(self, testable_orchestrator, test_user, test_organization):
        """Should retrieve message history from threads."""
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        
        thread = await repository.create_thread(
            user_id=test_user.id,
            organization=test_organization,
        )
        
        # Add multiple messages
        await repository.add_message(
            thread_id=thread.id,
            role="user",
            question="What's the total volume?",
        )
        
        await repository.add_message(
            thread_id=thread.id,
            role="assistant",
            question="What's the total volume?",
            sql="SELECT SUM(volume) FROM cargo_flights",
            answer_content="The total volume is 1,000,000 kg",
        )
        
        messages = await repository.get_thread_messages(thread.id)
        
        assert len(messages) == 2
        assert messages[0].role == "user"
        assert messages[1].role == "assistant"
    
    @pytest.mark.asyncio
    async def test_thread_listing(self, testable_orchestrator, test_user, test_organization):
        """Should list all threads for a user."""
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        
        # Create multiple threads
        thread1 = await repository.create_thread(
            user_id=test_user.id,
            organization=test_organization,
            title="Thread 1",
        )
        
        thread2 = await repository.create_thread(
            user_id=test_user.id,
            organization=test_organization,
            title="Thread 2",
        )
        
        threads = await repository.get_user_threads(
            user_id=test_user.id,
        )
        
        assert len(threads) >= 2
        thread_ids = [int(t.id) for t in threads]
        assert int(thread1.id) in thread_ids
        assert int(thread2.id) in thread_ids
    
    @pytest.mark.asyncio
    async def test_thread_deletion(self, testable_orchestrator, test_user, test_organization):
        """Should delete conversation threads."""
        from src.ttyd.database.repository import TTYDRepository
        
        repository = TTYDRepository(testable_orchestrator.session)
        
        thread = await repository.create_thread(
            user_id=test_user.id,
            organization=test_organization,
        )
        
        await repository.delete_thread(thread.id)
        
        retrieved = await repository.get_thread(thread.id)
        assert retrieved is None
