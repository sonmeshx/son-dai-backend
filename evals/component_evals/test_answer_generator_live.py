"""
Live API tests for AnswerGenerator.

These tests evaluate the natural language answer generation from SQL results.
Run with: pytest evals/test_answer_generator_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
"""
import os

import pytest

from src.ttyd.services.answer_generator import AnswerGenerator, AnswerResult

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
def answer_generator(openai_client):
    """Create AnswerGenerator instance."""
    return AnswerGenerator(openai_client)


# =============================================================================
# generate_answer Tests
# =============================================================================

class TestGenerateAnswer:
    """Tests for generate_answer method."""
    
    @pytest.mark.asyncio
    async def test_basic_answer_generation(self, answer_generator):
        """Should generate natural language answer from results."""
        question = "What is the total volume by hub?"
        sql = "SELECT hub, SUM(volume) as total FROM cargo_flights GROUP BY hub"
        result_data = {
            "columns": ["hub", "total"],
            "rows": [
                ["JFK", 15000],
                ["LAX", 12000],
                ["ORD", 8000],
            ]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        assert isinstance(result, AnswerResult)
        assert result.content
        assert len(result.content) > 20
        assert result.num_rows_used == 3
        assert result.was_limited is False
    
    @pytest.mark.asyncio
    async def test_answer_mentions_data_points(self, answer_generator):
        """Answer should reference actual data points."""
        question = "Which hub has the most volume?"
        sql = "SELECT hub, volume FROM cargo_flights ORDER BY volume DESC LIMIT 1"
        result_data = {
            "columns": ["hub", "volume"],
            "rows": [["Singapore", 45000]]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        # Should mention Singapore or the volume
        assert "singapore" in result.content.lower() or "45" in result.content
    
    @pytest.mark.asyncio
    async def test_answer_for_empty_results(self, answer_generator):
        """Should handle empty results gracefully."""
        question = "Show me flights from XYZ"
        sql = "SELECT * FROM cargo_flights WHERE hub = 'XYZ'"
        result_data = {
            "columns": ["id", "hub", "volume"],
            "rows": []
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        assert result.content
        # Should indicate no results or empty
        assert any(x in result.content.lower() for x in ["no ", "empty", "0 ", "zero", "none", "didn't find"])
    
    @pytest.mark.asyncio
    async def test_answer_for_aggregation(self, answer_generator):
        """Should properly describe aggregation results."""
        question = "What is the average volume?"
        sql = "SELECT AVG(volume) as avg_volume FROM cargo_flights"
        result_data = {
            "columns": ["avg_volume"],
            "rows": [[12500.5]]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        assert result.content
        assert "12" in result.content or "average" in result.content.lower()
    
    @pytest.mark.asyncio
    async def test_answer_for_count(self, answer_generator):
        """Should properly describe count results."""
        question = "How many flights are there?"
        sql = "SELECT COUNT(*) as total FROM cargo_flights"
        result_data = {
            "columns": ["total"],
            "rows": [[1542]]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        assert result.content
        assert "1542" in result.content or "1,542" in result.content


# =============================================================================
# generate_answer_streaming Tests
# =============================================================================

class TestGenerateAnswerStreaming:
    """Tests for generate_answer_streaming method."""
    
    @pytest.mark.asyncio
    async def test_streaming_produces_chunks(self, answer_generator):
        """Should stream answer in chunks."""
        question = "What is the total volume?"
        sql = "SELECT SUM(volume) as total FROM cargo_flights"
        result_data = {
            "columns": ["total"],
            "rows": [[35000]]
        }
        
        chunks = []
        async for chunk in answer_generator.generate_answer_streaming(question, sql, result_data):
            chunks.append(chunk)
        
        assert len(chunks) > 0
        # Combined chunks should form a complete answer
        full_answer = "".join(chunks)
        assert len(full_answer) > 10
    
    @pytest.mark.asyncio
    async def test_streaming_matches_non_streaming(self, answer_generator):
        """Streaming and non-streaming should produce similar answers."""
        question = "Which hub has the most flights?"
        sql = "SELECT hub, COUNT(*) as cnt FROM cargo_flights GROUP BY hub ORDER BY cnt DESC"
        result_data = {
            "columns": ["hub", "cnt"],
            "rows": [
                ["JFK", 500],
                ["LAX", 300],
            ]
        }
        
        # Get streaming answer
        chunks = []
        async for chunk in answer_generator.generate_answer_streaming(question, sql, result_data):
            chunks.append(chunk)
        streaming_answer = "".join(chunks)
        
        # Get non-streaming answer
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        # Both should mention JFK (the top hub)
        assert "jfk" in streaming_answer.lower() or "500" in streaming_answer
        assert "jfk" in result.content.lower() or "500" in result.content


# =============================================================================
# Data Preprocessing Tests
# =============================================================================

class TestDataPreprocessing:
    """Tests for data preprocessing logic."""
    
    def test_preprocess_small_data(self, answer_generator):
        """Should not limit small datasets."""
        result_data = {
            "columns": ["id"],
            "rows": [[i] for i in range(10)]
        }
        
        processed, was_limited = answer_generator._preprocess_data(result_data)
        
        assert len(processed["rows"]) == 10
        assert was_limited is False
    
    def test_preprocess_large_row_count(self, answer_generator):
        """Should limit datasets exceeding MAX_ROWS_FOR_CONTEXT."""
        result_data = {
            "columns": ["id"],
            "rows": [[i] for i in range(2000)]
        }
        
        processed, was_limited = answer_generator._preprocess_data(result_data)
        
        assert len(processed["rows"]) <= answer_generator.MAX_ROWS_FOR_CONTEXT
        assert was_limited is True
    
    def test_preprocess_empty_data(self, answer_generator):
        """Should handle empty data."""
        result_data = {
            "columns": ["id"],
            "rows": []
        }
        
        processed, was_limited = answer_generator._preprocess_data(result_data)
        
        assert processed["rows"] == []
        assert was_limited is False
    
    def test_preprocess_preserves_columns(self, answer_generator):
        """Should preserve column names."""
        result_data = {
            "columns": ["hub", "volume", "date"],
            "rows": [["JFK", 1000, "2024-01-01"]]
        }
        
        processed, _ = answer_generator._preprocess_data(result_data)
        
        assert processed["columns"] == ["hub", "volume", "date"]


# =============================================================================
# Answer Quality Tests
# =============================================================================

class TestAnswerQuality:
    """Tests for answer quality and correctness."""
    
    @pytest.mark.asyncio
    async def test_answer_is_natural_language(self, answer_generator):
        """Answer should be natural language, not JSON or code."""
        question = "Show me the top hubs"
        sql = "SELECT hub, volume FROM cargo_flights ORDER BY volume DESC LIMIT 3"
        result_data = {
            "columns": ["hub", "volume"],
            "rows": [
                ["JFK", 15000],
                ["LAX", 12000],
                ["ORD", 8000],
            ]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        # Should not look like JSON or code
        assert not result.content.strip().startswith("{")
        assert not result.content.strip().startswith("[")
        assert "SELECT" not in result.content.upper()
    
    @pytest.mark.asyncio
    async def test_answer_addresses_question(self, answer_generator):
        """Answer should address the specific question asked."""
        question = "What is the total volume for JFK?"
        sql = "SELECT SUM(volume) as total FROM cargo_flights WHERE hub = 'JFK'"
        result_data = {
            "columns": ["total"],
            "rows": [[15000]]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        # Should mention JFK or the specific total
        assert "jfk" in result.content.lower() or "15" in result.content
    
    @pytest.mark.asyncio
    async def test_answer_handles_null_values(self, answer_generator):
        """Should handle null values in results."""
        question = "Show me hub volumes"
        sql = "SELECT hub, volume FROM cargo_flights"
        result_data = {
            "columns": ["hub", "volume"],
            "rows": [
                ["JFK", 15000],
                ["LAX", None],  # Null value
                ["ORD", 8000],
            ]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        # Should not crash, should produce some answer
        assert result.content
        assert len(result.content) > 10


# =============================================================================
# Edge Cases
# =============================================================================

class TestEdgeCases:
    """Tests for edge cases and error handling."""
    
    @pytest.mark.asyncio
    async def test_single_column_result(self, answer_generator):
        """Should handle single column results."""
        question = "List all hubs"
        sql = "SELECT DISTINCT hub FROM cargo_flights"
        result_data = {
            "columns": ["hub"],
            "rows": [["JFK"], ["LAX"], ["ORD"]]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        assert result.content
        assert result.num_rows_used == 3
    
    @pytest.mark.asyncio
    async def test_boolean_results(self, answer_generator):
        """Should handle boolean results."""
        question = "Are there any flights from JFK?"
        sql = "SELECT EXISTS(SELECT 1 FROM cargo_flights WHERE hub = 'JFK') as exists"
        result_data = {
            "columns": ["exists"],
            "rows": [[True]]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        assert result.content
        # Should indicate yes/true/exists
        assert any(x in result.content.lower() for x in ["yes", "true", "there are", "exist"])
    
    @pytest.mark.asyncio
    async def test_date_results(self, answer_generator):
        """Should handle date results."""
        question = "When was the last flight?"
        sql = "SELECT MAX(flight_date) as last_date FROM cargo_flights"
        result_data = {
            "columns": ["last_date"],
            "rows": [["2024-12-15"]]
        }
        
        result = await answer_generator.generate_answer(question, sql, result_data)
        
        assert result.content
        # Should mention the date
        assert "2024" in result.content or "december" in result.content.lower() or "15" in result.content
