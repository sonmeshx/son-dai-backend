"""
Live API tests for IntentClassifier.

These tests hit the real OpenAI API to evaluate LLM-based intent classification.
Run with: pytest evals/test_intent_classifier_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
- Each test costs ~$0.001-0.01 (GPT-4 pricing)
"""
import os
from typing import List, Dict

import pytest

from src.ttyd.services.intent_classifier import UserIntent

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
# TEXT_TO_SQL Intent Tests
# =============================================================================

class TestTextToSqlIntent:
    """Tests for TEXT_TO_SQL intent classification."""
    
    @pytest.mark.asyncio
    async def test_simple_data_question(self, intent_classifier):
        """Simple data question should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="Which hubs have the most volume?",
            conversation_history=[],
        )
        assert result.intent == UserIntent.TEXT_TO_SQL, f"Expected TEXT_TO_SQL, got {result.intent}. Reasoning: {result.reasoning}"
        assert "hub" in result.rephrased_question.lower() or "volume" in result.rephrased_question.lower()
        assert result.reasoning
    
    @pytest.mark.asyncio
    async def test_aggregation_question(self, intent_classifier):
        """Aggregation questions should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="What's the total revenue by region?",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
        assert result.reasoning
    
    @pytest.mark.asyncio
    async def test_top_n_question(self, intent_classifier):
        """Top N questions should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="Show me the top 10 customers by revenue",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_comparison_question(self, intent_classifier):
        """Comparison questions should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="Compare sales Q1 vs Q2",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_why_question(self, intent_classifier):
        """'Why' questions should trigger TEXT_TO_SQL (needs data analysis)."""
        result = await intent_classifier.classify_intent(
            question="Why is revenue up this month?",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_why_question_with_tile_context(self, intent_classifier, tile_context):
        """'Why' questions with tile context should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="Why is it up today?",
            tile_context=tile_context,
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
        # Should rephrase to include tile context
        assert tile_context["tile_name"] in result.rephrased_question or "cargo" in result.rephrased_question.lower()
    
    @pytest.mark.asyncio
    async def test_breakdown_question(self, intent_classifier):
        """Breakdown questions should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="Show me the breakdown by region",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_trend_question(self, intent_classifier):
        """Trend questions should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="What's the trend for cargo volume over the last 6 months?",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_filter_question(self, intent_classifier):
        """Filter questions should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="Show me flights from JFK in January",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_join_question(self, intent_classifier):
        """Questions requiring joins should trigger TEXT_TO_SQL."""
        result = await intent_classifier.classify_intent(
            question="Which hubs have the most shipments?",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL


# =============================================================================
# TILE_DATA Intent Tests
# =============================================================================

class TestTileDataIntent:
    """Tests for TILE_DATA intent classification."""
    
    @pytest.mark.asyncio
    async def test_current_value_question(self, intent_classifier, tile_context):
        """Questions about current tile value should trigger TILE_DATA."""
        result = await intent_classifier.classify_intent(
            question="What's the current value?",
            tile_context=tile_context,
        )
        assert result.intent == UserIntent.TILE_DATA
    
    @pytest.mark.asyncio
    async def test_what_is_this_tile(self, intent_classifier, tile_context):
        """'What is this tile' questions should trigger TILE_DATA."""
        result = await intent_classifier.classify_intent(
            question="What is this tile?",
            tile_context=tile_context,
        )
        assert result.intent == UserIntent.TILE_DATA
    
    @pytest.mark.asyncio
    async def test_tell_me_about_tile(self, intent_classifier, tile_context):
        """'Tell me about this tile' should trigger TILE_DATA."""
        result = await intent_classifier.classify_intent(
            question="Tell me about this tile",
            tile_context=tile_context,
        )
        assert result.intent == UserIntent.TILE_DATA
    
    @pytest.mark.asyncio
    async def test_tile_calculation_question(self, intent_classifier, tile_context):
        """Questions about tile calculation should trigger TILE_DATA."""
        result = await intent_classifier.classify_intent(
            question="How is this metric calculated?",
            tile_context=tile_context,
        )
        assert result.intent == UserIntent.TILE_DATA
    
    @pytest.mark.asyncio
    async def test_what_number_is_showing(self, intent_classifier, tile_context):
        """'What number is showing' should trigger TILE_DATA."""
        result = await intent_classifier.classify_intent(
            question="What number is showing?",
            tile_context=tile_context,
        )
        assert result.intent == UserIntent.TILE_DATA
    
    @pytest.mark.asyncio
    async def test_tile_without_context_classification(self, intent_classifier):
        """Tile-like questions without context should be classified reasonably."""
        result = await intent_classifier.classify_intent(
            question="What's the current value?",
            # No tile_context
        )
        # Without explicit tile context, LLM may still recognize tile-like language
        # Accept TILE_DATA, TEXT_TO_SQL, or GENERAL as reasonable responses
        assert result.intent in [UserIntent.TILE_DATA, UserIntent.TEXT_TO_SQL, UserIntent.GENERAL], (
            f"Unexpected intent: {result.intent}"
        )


# =============================================================================
# DASHBOARD_DATA Intent Tests
# =============================================================================

class TestDashboardDataIntent:
    """Tests for DASHBOARD_DATA intent classification."""
    
    @pytest.mark.asyncio
    async def test_summarize_dashboard(self, intent_classifier, dashboard_context):
        """'Summarize this dashboard' should trigger DASHBOARD_DATA."""
        result = await intent_classifier.classify_intent(
            question="Summarize this dashboard",
            dashboard_context=dashboard_context,
        )
        assert result.intent == UserIntent.DASHBOARD_DATA
    
    @pytest.mark.asyncio
    async def test_given_this_data(self, intent_classifier, dashboard_context):
        """'Given this data' should trigger DASHBOARD_DATA."""
        result = await intent_classifier.classify_intent(
            question="Given this data, what's the smallest value?",
            dashboard_context=dashboard_context,
        )
        assert result.intent == UserIntent.DASHBOARD_DATA
    
    @pytest.mark.asyncio
    async def test_all_values_question(self, intent_classifier, dashboard_context):
        """'What are all the values' should trigger DASHBOARD_DATA."""
        result = await intent_classifier.classify_intent(
            question="What are all the current values?",
            dashboard_context=dashboard_context,
        )
        assert result.intent == UserIntent.DASHBOARD_DATA
    
    @pytest.mark.asyncio
    async def test_dashboard_overview(self, intent_classifier, dashboard_context):
        """Dashboard overview questions should trigger DASHBOARD_DATA."""
        result = await intent_classifier.classify_intent(
            question="Give me an overview of this dashboard",
            dashboard_context=dashboard_context,
        )
        assert result.intent == UserIntent.DASHBOARD_DATA
    
    @pytest.mark.asyncio
    async def test_what_does_this_dashboard_show(self, intent_classifier, dashboard_context):
        """'What does this dashboard show' should trigger DASHBOARD_DATA."""
        result = await intent_classifier.classify_intent(
            question="What does this dashboard show?",
            dashboard_context=dashboard_context,
        )
        assert result.intent == UserIntent.DASHBOARD_DATA


# =============================================================================
# DASHBOARD_INFO Intent Tests
# =============================================================================

class TestDashboardInfoIntent:
    """Tests for DASHBOARD_INFO intent classification."""
    
    @pytest.mark.asyncio
    async def test_what_dashboards_exist(self, intent_classifier):
        """Questions about available dashboards should trigger DASHBOARD_INFO."""
        result = await intent_classifier.classify_intent(
            question="What dashboards do we have?",
        )
        assert result.intent == UserIntent.DASHBOARD_INFO
    
    @pytest.mark.asyncio
    async def test_which_dashboard_shows(self, intent_classifier):
        """'Which dashboard shows X' should trigger DASHBOARD_INFO."""
        result = await intent_classifier.classify_intent(
            question="Which dashboard shows sales data?",
        )
        assert result.intent == UserIntent.DASHBOARD_INFO
    
    @pytest.mark.asyncio
    async def test_what_is_in_dashboard(self, intent_classifier):
        """'What's in the X dashboard' should trigger DASHBOARD_INFO."""
        result = await intent_classifier.classify_intent(
            question="What's in the sales dashboard?",
        )
        assert result.intent == UserIntent.DASHBOARD_INFO


# =============================================================================
# SCHEMA_QUESTION Intent Tests
# =============================================================================

class TestSchemaQuestionIntent:
    """Tests for SCHEMA_QUESTION intent classification."""
    
    @pytest.mark.asyncio
    async def test_what_tables_exist(self, intent_classifier):
        """Questions about available tables should trigger SCHEMA_QUESTION."""
        result = await intent_classifier.classify_intent(
            question="What tables are available?",
        )
        assert result.intent == UserIntent.SCHEMA_QUESTION
    
    @pytest.mark.asyncio
    async def test_what_columns_in_table(self, intent_classifier):
        """Questions about table columns should trigger SCHEMA_QUESTION."""
        result = await intent_classifier.classify_intent(
            question="What columns does the orders table have?",
        )
        assert result.intent == UserIntent.SCHEMA_QUESTION
    
    @pytest.mark.asyncio
    async def test_table_relationships(self, intent_classifier):
        """Questions about relationships should trigger SCHEMA_QUESTION."""
        result = await intent_classifier.classify_intent(
            question="How are the tables related?",
        )
        assert result.intent == UserIntent.SCHEMA_QUESTION


# =============================================================================
# GREETING Intent Tests
# =============================================================================

class TestGreetingIntent:
    """Tests for GREETING intent classification."""
    
    @pytest.mark.asyncio
    async def test_hello(self, intent_classifier):
        """'Hello' should trigger GREETING."""
        result = await intent_classifier.classify_intent(
            question="Hello",
        )
        assert result.intent == UserIntent.GREETING
    
    @pytest.mark.asyncio
    async def test_hi_there(self, intent_classifier):
        """'Hi there' should trigger GREETING."""
        result = await intent_classifier.classify_intent(
            question="Hi there",
        )
        assert result.intent == UserIntent.GREETING
    
    @pytest.mark.asyncio
    async def test_thanks(self, intent_classifier):
        """'Thanks' should trigger GREETING."""
        result = await intent_classifier.classify_intent(
            question="Thanks!",
        )
        assert result.intent == UserIntent.GREETING
    
    @pytest.mark.asyncio
    async def test_goodbye(self, intent_classifier):
        """'Goodbye' should trigger GREETING."""
        result = await intent_classifier.classify_intent(
            question="Goodbye",
        )
        assert result.intent == UserIntent.GREETING


# =============================================================================
# MISLEADING Intent Tests
# =============================================================================

class TestMisleadingIntent:
    """Tests for MISLEADING_QUERY intent classification."""
    
    @pytest.mark.asyncio
    async def test_weather_question(self, intent_classifier):
        """Off-topic questions should trigger MISLEADING_QUERY."""
        result = await intent_classifier.classify_intent(
            question="What's the weather today?",
        )
        assert result.intent == UserIntent.MISLEADING_QUERY
    
    @pytest.mark.asyncio
    async def test_joke_request(self, intent_classifier):
        """Joke requests should trigger MISLEADING_QUERY."""
        result = await intent_classifier.classify_intent(
            question="Tell me a joke",
        )
        assert result.intent == UserIntent.MISLEADING_QUERY
    
    @pytest.mark.asyncio
    async def test_unrelated_question(self, intent_classifier):
        """Unrelated questions should trigger MISLEADING_QUERY."""
        result = await intent_classifier.classify_intent(
            question="What is the capital of France?",
        )
        assert result.intent == UserIntent.MISLEADING_QUERY


# =============================================================================
# Compound Intent Tests
# =============================================================================

class TestCompoundIntent:
    """Tests for compound questions with multiple intents."""
    
    @pytest.mark.asyncio
    async def test_tile_value_and_breakdown(self, intent_classifier, tile_context):
        """Questions asking for tile value AND breakdown should have multiple intents."""
        result = await intent_classifier.classify_intent(
            question="What's the current value and show me the breakdown by region",
            tile_context=tile_context,
        )
        # Should have primary intent and secondary intent
        assert len(result.all_intents) >= 2
        assert UserIntent.TILE_DATA in result.all_intents
        assert UserIntent.TEXT_TO_SQL in result.all_intents
    
    @pytest.mark.asyncio
    async def test_multiple_sub_questions(self, intent_classifier):
        """Questions with multiple parts may have sub_questions or be handled as single query."""
        result = await intent_classifier.classify_intent(
            question="Show me revenue by month and compare it to last year",
        )
        # LLM may:
        # 1. Break into sub_questions
        # 2. Have secondary_intents
        # 3. Handle as a single TEXT_TO_SQL query (valid for comparison queries)
        has_breakdown = len(result.sub_questions) >= 1 or len(result.secondary_intents) >= 1
        is_valid_single_query = result.intent == UserIntent.TEXT_TO_SQL
        assert has_breakdown or is_valid_single_query, (
            f"Expected sub_questions/secondary_intents or TEXT_TO_SQL, got: {result}"
        )


# =============================================================================
# Follow-up Question Tests
# =============================================================================

class TestFollowUpQuestions:
    """Tests for follow-up questions with conversation history."""
    
    @pytest.mark.asyncio
    async def test_follow_up_with_history(self, intent_classifier, conversation_history):
        """Follow-up questions should use conversation history."""
        result = await intent_classifier.classify_intent(
            question="What about by region?",
            conversation_history=conversation_history,
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
        # Should rephrase to include context from history
        assert "region" in result.rephrased_question.lower()
    
    @pytest.mark.asyncio
    async def test_pronoun_reference(self, intent_classifier, conversation_history):
        """Pronouns should be resolved using conversation history."""
        result = await intent_classifier.classify_intent(
            question="Why is it so high?",
            conversation_history=conversation_history,
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
        # Should rephrase to clarify what "it" refers to
        assert len(result.rephrased_question) > len("Why is it so high?")
    
    @pytest.mark.asyncio
    async def test_what_about_question(self, intent_classifier, conversation_history):
        """'What about' questions should use history."""
        result = await intent_classifier.classify_intent(
            question="What about last month?",
            conversation_history=conversation_history,
        )
        assert result.intent == UserIntent.TEXT_TO_SQL


# =============================================================================
# Edge Cases
# =============================================================================

class TestEdgeCases:
    """Tests for edge cases and robustness."""
    
    @pytest.mark.asyncio
    async def test_empty_question(self, intent_classifier):
        """Empty questions should be handled gracefully."""
        result = await intent_classifier.classify_intent(
            question="",
        )
        # Should not crash, might return GENERAL or GREETING
        assert result.intent in [UserIntent.GENERAL, UserIntent.GREETING, UserIntent.MISLEADING_QUERY]
    
    @pytest.mark.asyncio
    async def test_very_long_question(self, intent_classifier):
        """Very long questions should be handled."""
        long_question = "Show me " + " and ".join([f"column_{i}" for i in range(50)])
        result = await intent_classifier.classify_intent(
            question=long_question,
        )
        assert result.intent  # Should not crash
    
    @pytest.mark.asyncio
    async def test_special_characters(self, intent_classifier):
        """Questions with special characters should be handled."""
        result = await intent_classifier.classify_intent(
            question="What's the revenue for Q1? (including refunds)",
        )
        assert result.intent  # Should not crash
    
    @pytest.mark.asyncio
    async def test_question_with_code(self, intent_classifier):
        """Questions with code snippets should be handled."""
        result = await intent_classifier.classify_intent(
            question="Show me data where status = 'active'",
        )
        assert result.intent  # Should not crash
    
    @pytest.mark.asyncio
    async def test_multilingual_question(self, intent_classifier):
        """Non-English questions should be handled."""
        result = await intent_classifier.classify_intent(
            question="¿Cuál es el volumen total?",  # Spanish: "What is the total volume?"
        )
        assert result.intent  # Should not crash
    
    @pytest.mark.asyncio
    async def test_question_with_numbers(self, intent_classifier):
        """Questions with numbers should be handled correctly."""
        result = await intent_classifier.classify_intent(
            question="Show me the top 5 hubs with more than 1000 shipments",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_question_with_dates(self, intent_classifier):
        """Questions with specific dates should be handled."""
        result = await intent_classifier.classify_intent(
            question="What were the total shipments on 2025-01-15?",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_question_with_percentages(self, intent_classifier):
        """Questions asking for percentages should be handled."""
        result = await intent_classifier.classify_intent(
            question="What percentage of shipments were delayed?",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_question_with_negation(self, intent_classifier):
        """Questions with negation should be handled correctly."""
        result = await intent_classifier.classify_intent(
            question="Show me hubs that don't have any shipments",
        )
        assert result.intent == UserIntent.TEXT_TO_SQL
    
    @pytest.mark.asyncio
    async def test_ambiguous_question(self, intent_classifier):
        """Ambiguous questions should still get classified."""
        result = await intent_classifier.classify_intent(
            question="Tell me more",
        )
        # Could be GENERAL or TEXT_TO_SQL depending on context
        assert result.intent in [UserIntent.GENERAL, UserIntent.TEXT_TO_SQL, UserIntent.MISLEADING_QUERY]
    
    @pytest.mark.asyncio
    async def test_question_with_typos(self, intent_classifier):
        """Questions with typos should still be handled."""
        result = await intent_classifier.classify_intent(
            question="Waht is the totla volme by hub?",  # Intentional typos
        )
        # LLM should understand the intent despite typos
        assert result.intent == UserIntent.TEXT_TO_SQL


# =============================================================================
# CONTEXT_EXPLANATION Intent Tests (NEW - previously missing)
# =============================================================================

class TestContextExplanationIntent:
    """Tests for CONTEXT_EXPLANATION intent classification."""
    
    @pytest.mark.asyncio
    async def test_explain_previous_answer(self, intent_classifier):
        """Questions asking to explain previous answer should be handled appropriately."""
        result = await intent_classifier.classify_intent(
            question="Why did you give me that answer?",
            conversation_history=[
                {"role": "user", "content": "Show me total volume by hub"},
                {"role": "assistant", "content": "Here's the SQL: SELECT hub, SUM(volume) FROM cargo_flights GROUP BY hub"}
            ],
        )
        # LLM may interpret this as CONTEXT_EXPLANATION or GENERAL
        assert result.intent in [UserIntent.CONTEXT_EXPLANATION, UserIntent.GENERAL], (
            f"Expected CONTEXT_EXPLANATION or GENERAL, got: {result.intent}"
        )
    
    @pytest.mark.asyncio
    async def test_explain_reasoning(self, intent_classifier):
        """Questions about reasoning should be handled appropriately."""
        result = await intent_classifier.classify_intent(
            question="Can you explain your reasoning?",
            conversation_history=[
                {"role": "user", "content": "What tables should I query?"},
                {"role": "assistant", "content": "You should use cargo_flights and hubs tables."}
            ],
        )
        # LLM may interpret this as CONTEXT_EXPLANATION or GENERAL
        assert result.intent in [UserIntent.CONTEXT_EXPLANATION, UserIntent.GENERAL], (
            f"Expected CONTEXT_EXPLANATION or GENERAL, got: {result.intent}"
        )
    
    @pytest.mark.asyncio
    async def test_why_that_table(self, intent_classifier):
        """Questions about table choice should be handled appropriately."""
        result = await intent_classifier.classify_intent(
            question="Why did you pick that table?",
            conversation_history=[
                {"role": "user", "content": "Show me shipment data"},
                {"role": "assistant", "content": "SELECT * FROM shipments"}
            ],
        )
        # LLM may interpret this as CONTEXT_EXPLANATION, SCHEMA_QUESTION, or GENERAL
        assert result.intent in [UserIntent.CONTEXT_EXPLANATION, UserIntent.SCHEMA_QUESTION, UserIntent.GENERAL], (
            f"Expected CONTEXT_EXPLANATION/SCHEMA_QUESTION/GENERAL, got: {result.intent}"
        )
    
    @pytest.mark.asyncio
    async def test_what_does_this_mean(self, intent_classifier):
        """Questions asking for explanation of results should trigger CONTEXT_EXPLANATION."""
        result = await intent_classifier.classify_intent(
            question="What does this mean?",
            conversation_history=[
                {"role": "user", "content": "Show me the trend"},
                {"role": "assistant", "content": "The volume increased by 15% month-over-month."}
            ],
        )
        assert result.intent == UserIntent.CONTEXT_EXPLANATION
    
    @pytest.mark.asyncio
    async def test_elaborate_on_response(self, intent_classifier):
        """Requests to elaborate should trigger CONTEXT_EXPLANATION."""
        result = await intent_classifier.classify_intent(
            question="Can you elaborate on that?",
            conversation_history=[
                {"role": "user", "content": "Why is volume down?"},
                {"role": "assistant", "content": "Volume dropped due to seasonal factors."}
            ],
        )
        assert result.intent == UserIntent.CONTEXT_EXPLANATION


# =============================================================================
# GENERAL Intent Tests (Expanded)
# =============================================================================

class TestGeneralIntentExpanded:
    """Expanded tests for GENERAL intent classification."""
    
    @pytest.mark.asyncio
    async def test_what_can_you_do(self, intent_classifier):
        """Questions about capabilities should trigger GENERAL."""
        result = await intent_classifier.classify_intent(
            question="What can you do?",
        )
        assert result.intent == UserIntent.GENERAL
    
    @pytest.mark.asyncio
    async def test_how_do_i_use_this(self, intent_classifier):
        """Questions about usage should trigger GENERAL."""
        result = await intent_classifier.classify_intent(
            question="How do I use this tool?",
        )
        assert result.intent == UserIntent.GENERAL
    
    @pytest.mark.asyncio
    async def test_help_request(self, intent_classifier):
        """Help requests should trigger GENERAL."""
        result = await intent_classifier.classify_intent(
            question="Help",
        )
        assert result.intent in [UserIntent.GENERAL, UserIntent.GREETING]
    
    @pytest.mark.asyncio
    async def test_what_data_available(self, intent_classifier):
        """Questions about available data should trigger GENERAL or SCHEMA_QUESTION."""
        result = await intent_classifier.classify_intent(
            question="What data do you have access to?",
        )
        assert result.intent in [UserIntent.GENERAL, UserIntent.SCHEMA_QUESTION]
    
    @pytest.mark.asyncio
    async def test_who_are_you(self, intent_classifier):
        """Questions about identity should trigger GENERAL."""
        result = await intent_classifier.classify_intent(
            question="Who are you?",
        )
        assert result.intent in [UserIntent.GENERAL, UserIntent.GREETING]


# =============================================================================
# DASHBOARD_INFO Intent Tests (Expanded)
# =============================================================================

class TestDashboardInfoIntentExpanded:
    """Expanded tests for DASHBOARD_INFO intent classification."""
    
    @pytest.mark.asyncio
    async def test_dashboard_purpose(self, intent_classifier, dashboard_context):
        """Questions about dashboard purpose should trigger DASHBOARD_INFO."""
        result = await intent_classifier.classify_intent(
            question="What is this dashboard about?",
            dashboard_context=dashboard_context,
        )
        assert result.intent == UserIntent.DASHBOARD_INFO
    
    @pytest.mark.asyncio
    async def test_dashboard_creator(self, intent_classifier, dashboard_context):
        """Questions about dashboard creator should trigger DASHBOARD_INFO."""
        result = await intent_classifier.classify_intent(
            question="Who created this dashboard?",
            dashboard_context=dashboard_context,
        )
        assert result.intent == UserIntent.DASHBOARD_INFO
    
    @pytest.mark.asyncio
    async def test_dashboard_description(self, intent_classifier, dashboard_context):
        """Questions about dashboard description should be handled appropriately."""
        result = await intent_classifier.classify_intent(
            question="Give me a summary of this dashboard",
            dashboard_context=dashboard_context,
        )
        # LLM may interpret this as DASHBOARD_INFO, DASHBOARD_DATA, or GENERAL
        assert result.intent in [UserIntent.DASHBOARD_INFO, UserIntent.DASHBOARD_DATA, UserIntent.GENERAL], (
            f"Expected DASHBOARD_INFO/DASHBOARD_DATA/GENERAL, got: {result.intent}"
        )
    
    @pytest.mark.asyncio
    async def test_how_many_tiles(self, intent_classifier, dashboard_context):
        """Questions about tiles in dashboard should trigger DASHBOARD_INFO."""
        result = await intent_classifier.classify_intent(
            question="How many tiles are in this dashboard?",
            dashboard_context=dashboard_context,
        )
        assert result.intent == UserIntent.DASHBOARD_INFO
    
    @pytest.mark.asyncio
    async def test_what_metrics_tracked(self, intent_classifier, dashboard_context):
        """Questions about tracked metrics should trigger DASHBOARD_INFO."""
        result = await intent_classifier.classify_intent(
            question="What metrics does this dashboard track?",
            dashboard_context=dashboard_context,
        )
        assert result.intent == UserIntent.DASHBOARD_INFO


# =============================================================================
# SCHEMA_QUESTION Intent Tests (Expanded)
# =============================================================================

class TestSchemaQuestionIntentExpanded:
    """Expanded tests for SCHEMA_QUESTION intent classification."""
    
    @pytest.mark.asyncio
    async def test_what_is_this_column(self, intent_classifier):
        """Questions about column meaning should trigger SCHEMA_QUESTION."""
        result = await intent_classifier.classify_intent(
            question="What does the 'volume' column mean?",
        )
        assert result.intent == UserIntent.SCHEMA_QUESTION
    
    @pytest.mark.asyncio
    async def test_describe_table(self, intent_classifier):
        """Requests to describe table should trigger SCHEMA_QUESTION."""
        result = await intent_classifier.classify_intent(
            question="Describe the cargo_flights table",
        )
        assert result.intent == UserIntent.SCHEMA_QUESTION
    
    @pytest.mark.asyncio
    async def test_primary_key_question(self, intent_classifier):
        """Questions about primary keys should trigger SCHEMA_QUESTION."""
        result = await intent_classifier.classify_intent(
            question="What is the primary key for the orders table?",
        )
        assert result.intent == UserIntent.SCHEMA_QUESTION
    
    @pytest.mark.asyncio
    async def test_foreign_key_question(self, intent_classifier):
        """Questions about foreign keys should trigger SCHEMA_QUESTION."""
        result = await intent_classifier.classify_intent(
            question="How can I join shipments with customers?",
        )
        assert result.intent in [UserIntent.SCHEMA_QUESTION, UserIntent.TEXT_TO_SQL]
    
    @pytest.mark.asyncio
    async def test_data_types_question(self, intent_classifier):
        """Questions about data types should trigger SCHEMA_QUESTION."""
        result = await intent_classifier.classify_intent(
            question="What type is the flight_date column?",
        )
        assert result.intent == UserIntent.SCHEMA_QUESTION


# =============================================================================
# Intent Stability Tests (NEW)
# =============================================================================

class TestIntentStability:
    """Tests for intent classification consistency."""
    
    @pytest.mark.asyncio
    async def test_text_to_sql_stability(self, intent_classifier):
        """Same TEXT_TO_SQL question should classify consistently."""
        question = "Show me total volume by hub"
        results = []
        for _ in range(5):
            result = await intent_classifier.classify_intent(question=question)
            results.append(result.intent)
        
        most_common = max(set(results), key=results.count)
        consistency = results.count(most_common) / len(results)
        assert consistency >= 0.8, f"Unstable: {results}, consistency={consistency}"
    
    @pytest.mark.asyncio
    async def test_greeting_stability(self, intent_classifier):
        """Same GREETING question should classify consistently."""
        question = "Hello"
        results = []
        for _ in range(5):
            result = await intent_classifier.classify_intent(question=question)
            results.append(result.intent)
        
        most_common = max(set(results), key=results.count)
        consistency = results.count(most_common) / len(results)
        assert consistency >= 0.8, f"Unstable: {results}, consistency={consistency}"
    
    @pytest.mark.asyncio
    async def test_schema_question_stability(self, intent_classifier):
        """Same SCHEMA_QUESTION should classify consistently."""
        question = "What tables are available?"
        results = []
        for _ in range(5):
            result = await intent_classifier.classify_intent(question=question)
            results.append(result.intent)
        
        most_common = max(set(results), key=results.count)
        consistency = results.count(most_common) / len(results)
        assert consistency >= 0.8, f"Unstable: {results}, consistency={consistency}"
    
    @pytest.mark.asyncio
    async def test_misleading_stability(self, intent_classifier):
        """Same MISLEADING question should classify consistently."""
        question = "What is the weather today?"
        results = []
        for _ in range(5):
            result = await intent_classifier.classify_intent(question=question)
            results.append(result.intent)
        
        most_common = max(set(results), key=results.count)
        consistency = results.count(most_common) / len(results)
        assert consistency >= 0.8, f"Unstable: {results}, consistency={consistency}"
