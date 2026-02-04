"""
Live API tests for ResultSummarizer.

These tests evaluate the result summarization for conversation context.
Run with: pytest evals/test_result_summarizer_live.py -v

Requirements:
- OPENAI_API_KEY or MX_OPENAI_API_KEY environment variable must be set
"""
import os

import pytest

from src.ttyd.services.result_summarizer import ResultSummarizer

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
def result_summarizer(openai_client):
    """Create ResultSummarizer instance."""
    return ResultSummarizer(openai_client)


# =============================================================================
# summarize_results Tests
# =============================================================================

class TestSummarizeResults:
    """Tests for summarize_results method."""
    
    @pytest.mark.asyncio
    async def test_basic_summarization(self, result_summarizer):
        """Should generate a summary from query results."""
        question = "What is the total volume by hub?"
        sql = "SELECT hub, SUM(volume) as total FROM cargo_flights GROUP BY hub"
        data = [
            {"hub": "JFK", "total": 15000},
            {"hub": "LAX", "total": 12000},
            {"hub": "ORD", "total": 8000},
        ]
        
        summary = await result_summarizer.summarize_results(question, sql, data)
        
        assert summary
        assert len(summary) > 10
        # Should mention key data points
        assert any(x in summary.lower() for x in ["jfk", "lax", "15000", "15,000", "volume"])
    
    @pytest.mark.asyncio
    async def test_empty_data_returns_no_results(self, result_summarizer):
        """Should handle empty data gracefully."""
        question = "Show me flights"
        sql = "SELECT * FROM cargo_flights WHERE 1=0"
        data = []
        
        summary = await result_summarizer.summarize_results(question, sql, data)
        
        assert summary == "Query returned no results."
    
    @pytest.mark.asyncio
    async def test_single_row_data(self, result_summarizer):
        """Should handle single row results."""
        question = "What is the total volume?"
        sql = "SELECT SUM(volume) as total FROM cargo_flights"
        data = [{"total": 35000}]
        
        summary = await result_summarizer.summarize_results(question, sql, data)
        
        assert summary
        assert "35000" in summary or "35,000" in summary or "total" in summary.lower()
    
    @pytest.mark.asyncio
    async def test_trend_data_captures_pattern(self, result_summarizer):
        """Should capture trends in time-series data."""
        question = "Show me monthly volume trends"
        sql = "SELECT month, volume FROM cargo_flights ORDER BY month"
        data = [
            {"month": "Jan", "volume": 1000},
            {"month": "Feb", "volume": 1200},
            {"month": "Mar", "volume": 1500},
            {"month": "Apr", "volume": 1800},
            {"month": "May", "volume": 2200},
        ]
        
        summary = await result_summarizer.summarize_results(question, sql, data)
        
        assert summary
        # Should mention increase/growth/trend
        assert any(x in summary.lower() for x in ["increas", "grow", "trend", "rose", "1000", "2200"])
    
    @pytest.mark.asyncio
    async def test_comparison_data(self, result_summarizer):
        """Should highlight comparisons in data."""
        question = "Compare volume between hubs"
        sql = "SELECT hub, volume FROM cargo_flights"
        data = [
            {"hub": "Singapore", "volume": 45000},
            {"hub": "Hong Kong", "volume": 28000},
            {"hub": "Dubai", "volume": 15000},
        ]
        
        summary = await result_summarizer.summarize_results(question, sql, data)
        
        assert summary
        # Should mention the dominant hub or comparison
        assert "singapore" in summary.lower() or "45" in summary
    
    @pytest.mark.asyncio
    async def test_large_dataset_limited(self, result_summarizer):
        """Should handle large datasets by limiting rows analyzed."""
        question = "Show all flights"
        sql = "SELECT * FROM cargo_flights"
        # Generate 100 rows
        data = [{"id": i, "hub": f"HUB{i % 5}", "volume": i * 100} for i in range(100)]
        
        summary = await result_summarizer.summarize_results(question, sql, data, max_rows_to_analyze=50)
        
        assert summary
        # Should still produce a useful summary
        assert len(summary) > 20


# =============================================================================
# summarize_from_answer Tests
# =============================================================================

class TestSummarizeFromAnswer:
    """Tests for summarize_from_answer method."""
    
    @pytest.mark.asyncio
    async def test_extract_findings_from_answer(self, result_summarizer):
        """Should extract key findings from answer text."""
        question = "What is the headcount trend?"
        answer = """Based on the data, headcount has grown significantly over the past 6 months. 
        Starting at 45 employees in June, the team expanded to 59 by December. 
        The largest increases occurred in November (+8) and December (+6)."""
        
        summary = await result_summarizer.summarize_from_answer(question, answer)
        
        assert summary
        # Should capture key numbers
        assert any(x in summary for x in ["45", "59", "6 months", "November", "December"])
    
    @pytest.mark.asyncio
    async def test_empty_answer_returns_empty(self, result_summarizer):
        """Should handle empty answer gracefully."""
        question = "What is the volume?"
        answer = ""
        
        summary = await result_summarizer.summarize_from_answer(question, answer)
        
        assert summary == ""
    
    @pytest.mark.asyncio
    async def test_short_answer_preserved(self, result_summarizer):
        """Should handle short answers."""
        question = "What is the total?"
        answer = "The total volume is 35,000 units."
        
        summary = await result_summarizer.summarize_from_answer(question, answer)
        
        assert summary
        assert "35" in summary or "volume" in summary.lower()


# =============================================================================
# Helper Method Tests
# =============================================================================

class TestHelperMethods:
    """Tests for helper methods."""
    
    def test_format_dict_data(self, result_summarizer):
        """Should format dict-style data correctly."""
        data = [
            {"hub": "JFK", "volume": 1000},
            {"hub": "LAX", "volume": 2000},
        ]
        
        formatted = result_summarizer._format_data_for_analysis(data, len(data))
        
        assert "hub" in formatted
        assert "volume" in formatted
        assert "JFK" in formatted
        assert "1000" in formatted
    
    def test_format_array_data(self, result_summarizer):
        """Should format array-style data correctly."""
        data = [
            ["JFK", 1000],
            ["LAX", 2000],
        ]
        
        formatted = result_summarizer._format_data_for_analysis(data, len(data))
        
        assert "JFK" in formatted
        assert "1000" in formatted
    
    def test_format_truncated_data(self, result_summarizer):
        """Should indicate when data is truncated."""
        data = [{"id": i} for i in range(10)]
        
        formatted = result_summarizer._format_data_for_analysis(data, total_rows=100)
        
        assert "90 more rows" in formatted
    
    def test_basic_summary_fallback(self, result_summarizer):
        """Should generate basic summary without LLM."""
        data = [
            {"metric": 10},
            {"metric": 20},
            {"metric": 30},
        ]
        
        summary = result_summarizer._generate_basic_summary(data, len(data))
        
        assert "3 row" in summary
        assert "10" in summary or "30" in summary  # Should mention range
    
    def test_basic_summary_empty_data(self, result_summarizer):
        """Should handle empty data in basic summary."""
        summary = result_summarizer._generate_basic_summary([], 0)
        
        assert "no results" in summary.lower()
