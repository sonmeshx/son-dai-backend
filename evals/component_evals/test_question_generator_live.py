"""
Live API tests for QuestionGenerator.

These tests evaluate suggested and recommended question generation.
Run with: pytest evals/test_question_generator_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
"""
import os

import pytest

from src.ttyd.services.question_generator import QuestionGenerator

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


@pytest.fixture
def question_generator(openai_client, ttyd_repository):
    """Create QuestionGenerator instance."""
    return QuestionGenerator(openai_client, ttyd_repository)


# =============================================================================
# generate_suggested_questions Tests
# =============================================================================

class TestGenerateSuggestedQuestions:
    """Tests for generate_suggested_questions method."""
    
    @pytest.mark.asyncio
    async def test_generates_questions(self, question_generator):
        """Should generate suggested questions from schema context."""
        schema_context = """
        Tables available:
        - cargo_flights (flight_id, hub, destination, volume, flight_date)
        - hubs (hub_id, hub_name, city, country)
        """
        
        questions = await question_generator.generate_suggested_questions(
            schema_context=schema_context,
            max_questions=5,
        )
        
        assert isinstance(questions, list)
        assert len(questions) > 0
        assert len(questions) <= 5
        
        # Each question should have required fields
        for q in questions:
            assert "question" in q
            assert len(q["question"]) > 10
    
    @pytest.mark.asyncio
    async def test_questions_are_relevant(self, question_generator):
        """Generated questions should be relevant to the schema."""
        schema_context = """
        Tables: cargo_flights (hub, volume, flight_date)
        """
        
        questions = await question_generator.generate_suggested_questions(
            schema_context=schema_context,
            max_questions=3,
        )
        
        # At least one question should mention schema elements
        all_questions = " ".join([q["question"].lower() for q in questions])
        assert any(x in all_questions for x in ["hub", "volume", "flight", "cargo"])
    
    @pytest.mark.asyncio
    async def test_questions_have_category(self, question_generator):
        """Questions should include category classification."""
        schema_context = "Tables: orders (id, customer, amount, date)"
        
        questions = await question_generator.generate_suggested_questions(
            schema_context=schema_context,
            max_questions=3,
        )
        
        # Should have category field
        for q in questions:
            if "category" in q:
                assert q["category"] in ["overview", "trend", "comparison", "detail"]
    
    @pytest.mark.asyncio
    async def test_respects_max_questions(self, question_generator):
        """Should respect max_questions limit."""
        schema_context = "Tables: users (id, name, email)"
        
        for max_q in [1, 3, 5]:
            questions = await question_generator.generate_suggested_questions(
                schema_context=schema_context,
                max_questions=max_q,
            )
            assert len(questions) <= max_q
    
    @pytest.mark.asyncio
    async def test_with_dashboard_context(self, question_generator):
        """Should incorporate dashboard context if provided."""
        schema_context = "Tables: sales (id, product, amount)"
        dashboard_context = "Dashboard: Sales Performance - showing monthly revenue and top products"
        
        questions = await question_generator.generate_suggested_questions(
            schema_context=schema_context,
            dashboard_context=dashboard_context,
            max_questions=3,
        )
        
        assert len(questions) > 0
        # Questions should be influenced by dashboard context
        all_questions = " ".join([q["question"].lower() for q in questions])
        # Should mention sales, revenue, or products
        assert any(x in all_questions for x in ["sales", "revenue", "product", "amount", "monthly"])


# =============================================================================
# generate_instant_recommendations Tests
# =============================================================================

class TestGenerateInstantRecommendations:
    """Tests for generate_instant_recommendations method."""
    
    @pytest.mark.asyncio
    async def test_generates_related_questions(self, question_generator):
        """Should generate questions related to previous ones."""
        previous_questions = [
            "What is the total volume by hub?",
            "Which hub has the most flights?",
        ]
        
        recommendations = await question_generator.generate_instant_recommendations(
            previous_questions=previous_questions,
            max_questions=3,
        )
        
        assert isinstance(recommendations, list)
        assert len(recommendations) > 0
        assert len(recommendations) <= 3
    
    @pytest.mark.asyncio
    async def test_recommendations_build_on_history(self, question_generator):
        """Recommendations should build on conversation history."""
        previous_questions = [
            "Show me revenue by region",
            "What about last month?",
        ]
        
        recommendations = await question_generator.generate_instant_recommendations(
            previous_questions=previous_questions,
            max_questions=3,
        )
        
        # Should mention related concepts
        all_recs = " ".join([r["question"].lower() for r in recommendations])
        assert any(x in all_recs for x in ["revenue", "region", "month", "compare", "trend"])
    
    @pytest.mark.asyncio
    async def test_handles_single_previous_question(self, question_generator):
        """Should work with just one previous question."""
        previous_questions = ["What is the total sales?"]
        
        recommendations = await question_generator.generate_instant_recommendations(
            previous_questions=previous_questions,
            max_questions=3,
        )
        
        assert len(recommendations) > 0
    
    @pytest.mark.asyncio
    async def test_with_schema_context(self, question_generator):
        """Should incorporate schema context if provided."""
        previous_questions = ["Show me the data"]
        schema_context = "Tables: cargo_flights (hub, volume, destination)"
        
        recommendations = await question_generator.generate_instant_recommendations(
            previous_questions=previous_questions,
            schema_context=schema_context,
            max_questions=3,
        )
        
        # Recommendations should be informed by schema
        all_recs = " ".join([r["question"].lower() for r in recommendations])
        assert any(x in all_recs for x in ["hub", "volume", "destination", "flight", "cargo"])


# =============================================================================
# Question Quality Tests
# =============================================================================

class TestQuestionQuality:
    """Tests for question quality."""
    
    @pytest.mark.asyncio
    async def test_questions_are_grammatical(self, question_generator):
        """Generated questions should be grammatically correct."""
        schema_context = "Tables: orders (id, customer, product, amount)"
        
        questions = await question_generator.generate_suggested_questions(
            schema_context=schema_context,
            max_questions=3,
        )
        
        for q in questions:
            question_text = q["question"]
            # Basic checks for grammatical questions
            assert question_text[0].isupper()  # Starts with capital
            assert question_text.endswith("?") or question_text.endswith(".")  # Proper ending
            assert len(question_text.split()) >= 3  # Not too short
    
    @pytest.mark.asyncio
    async def test_questions_are_varied(self, question_generator):
        """Generated questions should be varied."""
        schema_context = """
        Tables:
        - flights (id, origin, destination, passengers, date)
        - airports (code, name, city)
        """
        
        questions = await question_generator.generate_suggested_questions(
            schema_context=schema_context,
            max_questions=5,
        )
        
        # Questions should not be identical
        question_texts = [q["question"].lower() for q in questions]
        unique_questions = set(question_texts)
        assert len(unique_questions) == len(questions)


# =============================================================================
# Error Handling Tests
# =============================================================================

class TestErrorHandling:
    """Tests for error handling."""
    
    @pytest.mark.asyncio
    async def test_empty_schema_context(self, question_generator):
        """Should handle empty schema context gracefully."""
        questions = await question_generator.generate_suggested_questions(
            schema_context="",
            max_questions=3,
        )
        
        # Should return empty list or generic questions
        assert isinstance(questions, list)
    
    @pytest.mark.asyncio
    async def test_empty_previous_questions(self, question_generator):
        """Should handle empty previous questions."""
        recommendations = await question_generator.generate_instant_recommendations(
            previous_questions=[],
            max_questions=3,
        )
        
        # Should return empty list
        assert isinstance(recommendations, list)
