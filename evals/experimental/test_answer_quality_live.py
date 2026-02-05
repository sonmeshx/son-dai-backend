"""
Tests for Answer Quality Checkers.

These tests validate the deterministic answer quality evaluation approaches:
- Factual Grounding
- Entity Coverage
- Structure Checking
- Template Matching
- NLI Entailment (optional)
"""

import pytest
from evals.experimental.answer_quality import (
    FactualGroundingChecker,
    EntityCoverageChecker,
    StructureChecker,
    TemplateChecker,
    NLIEntailmentChecker,
    AnswerQualityChecker,
    AnswerType,
    check_answer_quality,
)


# =============================================================================
# Test Data Fixtures
# =============================================================================

@pytest.fixture
def sample_sql_results():
    """Sample SQL results for testing."""
    return [
        {"hub": "JFK", "total_volume": 5000, "flight_count": 25},
        {"hub": "LAX", "total_volume": 3500, "flight_count": 18},
        {"hub": "ORD", "total_volume": 2800, "flight_count": 15},
    ]


@pytest.fixture
def empty_sql_results():
    """Empty SQL results."""
    return []


@pytest.fixture
def single_row_results():
    """Single row SQL results."""
    return [{"total": 11300, "average": 3766.67}]


# =============================================================================
# Factual Grounding Checker Tests
# =============================================================================

class TestFactualGroundingChecker:
    """Tests for FactualGroundingChecker."""
    
    def test_grounded_numbers_pass(self, sample_sql_results):
        """Numbers that match SQL results should pass."""
        checker = FactualGroundingChecker()
        answer = "JFK has a total volume of 5000, while LAX has 3500."
        
        result = checker.check(answer, sample_sql_results)
        
        assert result.passed
        assert result.score == 1.0
        assert 5000.0 in result.details["grounded"]
        assert 3500.0 in result.details["grounded"]
    
    def test_ungrounded_numbers_fail(self, sample_sql_results):
        """Numbers not in SQL results should fail."""
        checker = FactualGroundingChecker()
        answer = "JFK has a total volume of 7500."  # Wrong number
        
        result = checker.check(answer, sample_sql_results)
        
        assert not result.passed
        assert result.score < 1.0
        assert 7500.0 in result.details["ungrounded"]
    
    def test_mixed_grounded_ungrounded(self, sample_sql_results):
        """Mix of grounded and ungrounded numbers."""
        checker = FactualGroundingChecker()
        answer = "JFK has 5000 volume and LAX has 9999."  # 9999 is wrong
        
        result = checker.check(answer, sample_sql_results)
        
        assert not result.passed
        assert 0 < result.score < 1.0
        assert 5000.0 in result.details["grounded"]
        assert 9999.0 in result.details["ungrounded"]
    
    def test_no_numbers_in_answer(self, sample_sql_results):
        """Answer with no numbers should pass (nothing to verify)."""
        checker = FactualGroundingChecker()
        answer = "JFK is the busiest hub followed by LAX."
        
        result = checker.check(answer, sample_sql_results)
        
        assert result.passed
        assert result.score == 1.0
    
    def test_numbers_with_commas(self, sample_sql_results):
        """Numbers with comma formatting should be parsed correctly."""
        checker = FactualGroundingChecker()
        answer = "The total volume is 5,000 units."
        
        result = checker.check(answer, sample_sql_results)
        
        assert result.passed
        assert 5000.0 in result.details["grounded"]
    
    def test_tolerance_for_close_numbers(self):
        """Numbers close to data values should pass within tolerance."""
        checker = FactualGroundingChecker(tolerance=0.05)  # 5% tolerance
        sql_results = [{"value": 1000}]
        answer = "The value is approximately 1020."  # 2% off
        
        result = checker.check(answer, sql_results)
        
        assert result.passed
    
    def test_empty_results(self, empty_sql_results):
        """Empty SQL results with numbers in answer should fail."""
        checker = FactualGroundingChecker()
        answer = "The total is 5000."
        
        result = checker.check(answer, empty_sql_results)
        
        assert not result.passed
        assert 5000.0 in result.details["ungrounded"]


# =============================================================================
# Entity Coverage Checker Tests
# =============================================================================

class TestEntityCoverageChecker:
    """Tests for EntityCoverageChecker."""
    
    def test_good_coverage(self, sample_sql_results):
        """Answer with good entity coverage should pass."""
        checker = EntityCoverageChecker()
        question = "What is the total volume for each hub?"
        answer = "The total volume by hub is: JFK with 5000, LAX with 3500, and ORD with 2800."
        
        result = checker.check(question, answer, sample_sql_results)
        
        assert result.passed
        assert result.score >= 0.6  # Threshold based on weighted coverage
    
    def test_missing_question_entities(self, sample_sql_results):
        """Answer missing key question terms should have low score."""
        checker = EntityCoverageChecker(question_threshold=0.5)
        question = "What is the total volume for each hub?"
        answer = "The numbers are 5000, 3500, and 2800."  # Missing "volume" and "hub"
        
        result = checker.check(question, answer, sample_sql_results)
        
        assert result.details["question_coverage"] < 0.5
    
    def test_missing_data_entities(self, sample_sql_results):
        """Answer missing data values should have lower coverage."""
        checker = EntityCoverageChecker()
        question = "What is the total volume for each hub?"
        answer = "JFK has the highest volume."  # Missing LAX, ORD
        
        result = checker.check(question, answer, sample_sql_results)
        
        # Should still have some coverage (JFK mentioned)
        assert result.details["data_coverage"] > 0
        assert result.details["data_coverage"] < 1.0
    
    def test_quoted_entities(self, sample_sql_results):
        """Quoted terms in question should be extracted."""
        checker = EntityCoverageChecker()
        question = 'Show flights from "JFK" hub'
        answer = "The JFK hub has 25 flights."
        
        result = checker.check(question, answer, sample_sql_results)
        
        assert "JFK" in result.details["question_entities"]
    
    def test_domain_terms(self, sample_sql_results):
        """Domain-specific terms should be recognized."""
        checker = EntityCoverageChecker()
        question = "Show total cargo volume"
        answer = "The total cargo volume is 11300."
        
        result = checker.check(question, answer, sample_sql_results)
        
        # "cargo" and "volume" are domain terms
        assert result.details["question_coverage"] > 0


# =============================================================================
# Structure Checker Tests
# =============================================================================

class TestStructureChecker:
    """Tests for StructureChecker."""
    
    def test_well_formed_answer(self):
        """Well-formed answer should pass all checks."""
        checker = StructureChecker()
        question = "What is the total volume?"
        answer = "The total volume across all hubs is 11,300 units."
        
        result = checker.check(answer, question)
        
        assert result.passed
        assert result.score > 0.9
    
    def test_too_terse(self):
        """Very short answer should fail."""
        checker = StructureChecker(min_words=10)
        question = "What is the total volume?"
        answer = "11300."
        
        result = checker.check(answer, question)
        
        assert not result.passed
        assert "Too terse" in result.issues[0]
    
    def test_too_verbose(self):
        """Very long answer should fail."""
        checker = StructureChecker(max_words=20)
        question = "What is the total?"
        answer = " ".join(["word"] * 50)  # 50 words
        
        result = checker.check(answer, question)
        
        assert not result.passed
        assert "Too verbose" in result.issues[0]
    
    def test_missing_punctuation(self):
        """Answer without ending punctuation should be flagged."""
        checker = StructureChecker(require_punctuation=True)
        question = "What is the total?"
        answer = "The total is 5000"  # Missing period
        
        result = checker.check(answer, question)
        
        assert "Missing ending punctuation" in result.issues
    
    def test_lowercase_start(self):
        """Answer starting with lowercase should be flagged."""
        checker = StructureChecker()
        question = "What is the total?"
        answer = "the total is 5000."  # Starts lowercase
        
        result = checker.check(answer, question)
        
        assert "Does not start with capital letter" in result.issues
    
    def test_question_echo_detection(self):
        """Answer that just echoes question should be flagged."""
        checker = StructureChecker(max_question_echo=0.7)
        question = "What is the total volume for hubs?"
        answer = "The total volume for hubs is here."  # Heavy echo
        
        result = checker.check(answer, question)
        
        assert result.details["echo_ratio"] > 0.5
    
    def test_placeholder_detection(self):
        """Placeholder responses should be flagged."""
        checker = StructureChecker()
        question = "What is the total?"
        
        placeholders = [
            "I don't know the answer.",
            "Sorry, I cannot help with that.",
            "Unfortunately, no data is available.",
        ]
        
        for answer in placeholders:
            result = checker.check(answer, question)
            assert result.details["is_placeholder"]


# =============================================================================
# Template Checker Tests
# =============================================================================

class TestTemplateChecker:
    """Tests for TemplateChecker."""
    
    def test_aggregation_detected(self):
        """Aggregation answers should be detected."""
        checker = TemplateChecker()
        answer = "The total volume is 11,300 units."
        
        result = checker.check(answer, AnswerType.AGGREGATION)
        
        assert result.passed
        assert result.details["detected_type"] == "aggregation"
    
    def test_comparison_detected(self):
        """Comparison answers should be detected."""
        checker = TemplateChecker()
        answer = "JFK volume is higher than LAX volume."
        
        result = checker.check(answer, AnswerType.COMPARISON)
        
        assert result.passed
        assert result.details["detected_type"] == "comparison"
    
    def test_listing_detected(self):
        """Listing answers should be detected."""
        checker = TemplateChecker()
        answer = "The results include: JFK, LAX, and ORD."
        
        result = checker.check(answer, AnswerType.LISTING)
        
        assert result.passed
        assert result.details["detected_type"] == "listing"
    
    def test_error_detected(self):
        """Error responses should be detected."""
        checker = TemplateChecker()
        answer = "Unable to find data for the requested query."
        
        result = checker.check(answer, AnswerType.ERROR)
        
        assert result.passed
        assert result.details["detected_type"] == "error"
    
    def test_type_mismatch(self):
        """Mismatched expected vs detected type should fail."""
        checker = TemplateChecker()
        answer = "The total volume is 5000."  # Aggregation
        
        result = checker.check(answer, AnswerType.COMPARISON)  # Expected comparison
        
        assert not result.passed
        assert "Expected comparison" in result.issues[0]
    
    def test_infer_aggregation_type(self):
        """Should infer aggregation type from question."""
        checker = TemplateChecker()
        question = "What is the total volume?"
        
        inferred = checker.infer_expected_type(question)
        
        assert inferred == AnswerType.AGGREGATION
    
    def test_infer_comparison_type(self):
        """Should infer comparison type from question."""
        checker = TemplateChecker()
        question = "Compare JFK vs LAX volume"
        
        inferred = checker.infer_expected_type(question)
        
        assert inferred == AnswerType.COMPARISON
    
    def test_infer_listing_type(self):
        """Should infer listing type from question."""
        checker = TemplateChecker()
        question = "List all hubs"
        
        inferred = checker.infer_expected_type(question)
        
        assert inferred == AnswerType.LISTING


# =============================================================================
# NLI Entailment Checker Tests
# =============================================================================

class TestNLIEntailmentChecker:
    """Tests for NLIEntailmentChecker."""
    
    def test_results_to_description(self, sample_sql_results):
        """Should convert SQL results to natural language."""
        description = NLIEntailmentChecker.results_to_description(sample_sql_results)
        
        assert "3 row(s)" in description
        assert "hub" in description
        assert "total_volume" in description
        assert "JFK" in description
    
    def test_empty_results_description(self, empty_sql_results):
        """Empty results should produce appropriate description."""
        description = NLIEntailmentChecker.results_to_description(empty_sql_results)
        
        assert "no results" in description.lower()
    
    @pytest.mark.skipif(
        True,  # Skip by default - requires transformers
        reason="Requires transformers library"
    )
    def test_entailment_check(self, sample_sql_results):
        """Test NLI entailment check (requires transformers)."""
        checker = NLIEntailmentChecker()
        data_desc = "JFK has 5000 volume. LAX has 3500 volume."
        answer = "JFK has the highest volume at 5000."
        
        result = checker.check(answer, data_desc)
        
        # Should be entailed or at least not contradicted
        assert result.details["label"] != "CONTRADICTION"
    
    def test_graceful_missing_dependency(self, sample_sql_results):
        """Should handle missing transformers gracefully."""
        checker = NLIEntailmentChecker()
        
        # This will either work or return a skipped result
        result = checker.check(
            "Test answer",
            "Test premise",
        )
        
        # Either passed with skip or actually ran
        assert result.passed or result.details.get("skipped")


# =============================================================================
# Combined Checker Tests
# =============================================================================

class TestAnswerQualityChecker:
    """Tests for the combined AnswerQualityChecker."""
    
    def test_high_quality_answer(self, sample_sql_results):
        """High quality answer should pass all checks."""
        checker = AnswerQualityChecker(enable_nli=False)
        question = "What is the total volume for each hub?"
        answer = "The total volume by hub is: JFK with 5000, LAX with 3500, and ORD with 2800."
        
        report = checker.check(question, answer, sample_sql_results)
        
        assert report.overall_passed
        assert report.overall_score > 0.8
        assert report.factual_grounding.passed
        assert report.structure.passed
    
    def test_low_quality_answer(self, sample_sql_results):
        """Low quality answer should fail."""
        checker = AnswerQualityChecker(enable_nli=False)
        question = "What is the total volume for each hub?"
        answer = "9999"  # Wrong number, too terse, no structure
        
        report = checker.check(question, answer, sample_sql_results)
        
        assert not report.overall_passed
        assert report.overall_score < 0.5
    
    def test_report_to_dict(self, sample_sql_results):
        """Report should serialize to dictionary."""
        checker = AnswerQualityChecker(enable_nli=False)
        question = "What is the total?"
        answer = "The total is 5000."
        
        report = checker.check(question, answer, sample_sql_results)
        report_dict = report.to_dict()
        
        assert "overall_passed" in report_dict
        assert "overall_score" in report_dict
        assert "checks" in report_dict
        assert "factual_grounding" in report_dict["checks"]
    
    def test_convenience_function(self, sample_sql_results):
        """Convenience function should work."""
        report = check_answer_quality(
            question="What is the volume?",
            answer="The volume is 5000.",
            sql_results=sample_sql_results,
            enable_nli=False,
        )
        
        assert report.overall_score > 0


# =============================================================================
# Integration with TTYD Tests
# =============================================================================

class TestTTYDIntegration:
    """Tests showing how to integrate with TTYD evaluation."""
    
    def test_evaluate_sql_answer(self, sample_sql_results):
        """
        Example of evaluating a TTYD SQL capability answer.
        
        This shows the pattern for integration with existing evals.
        """
        # Simulate TTYD output
        question = "Show me volume by hub"
        generated_sql = "SELECT hub, total_volume FROM cargo_flights GROUP BY hub"
        generated_answer = "The volume by hub is: JFK (5000), LAX (3500), ORD (2800)."
        
        # Check answer quality
        report = check_answer_quality(
            question=question,
            answer=generated_answer,
            sql_results=sample_sql_results,
            enable_nli=False,
        )
        
        # In a real test, you would assert based on the report
        assert report.factual_grounding.passed, (
            f"Factual grounding failed: {report.factual_grounding.issues}"
        )
        assert report.entity_coverage.score > 0.5, (
            f"Low entity coverage: {report.entity_coverage.score}"
        )
    
    def test_hallucination_detection(self):
        """
        Example of detecting hallucinated numbers.
        
        The model might generate numbers not in the data.
        """
        sql_results = [{"hub": "JFK", "volume": 1000}]
        
        # Hallucinated answer
        answer = "JFK has 5000 volume and LAX has 3000 volume."
        
        checker = FactualGroundingChecker()
        result = checker.check(answer, sql_results)
        
        # Should catch hallucinated numbers
        assert not result.passed
        assert 5000.0 in result.details["ungrounded"]
        assert 3000.0 in result.details["ungrounded"]
    
    def test_incomplete_answer_detection(self):
        """
        Example of detecting incomplete answers.
        
        The answer might miss key data points.
        """
        sql_results = [
            {"hub": "JFK", "volume": 5000},
            {"hub": "LAX", "volume": 3000},
            {"hub": "ORD", "volume": 2000},
        ]
        question = "What is the volume for all hubs?"
        
        # Incomplete answer (missing ORD)
        answer = "JFK has 5000 volume and LAX has 3000 volume."
        
        checker = EntityCoverageChecker()
        result = checker.check(question, answer, sql_results)
        
        # ORD should be in data entities but not mentioned
        assert "ORD" not in result.details["mentioned_from_data"]
    
    def test_verbose_answer_detection(self):
        """
        Example of detecting overly verbose answers.
        """
        question = "What is the total?"
        
        verbose_answer = (
            "Thank you for your question! I'd be happy to help you with that. "
            "Based on my analysis of the data, which I have carefully reviewed, "
            "I can tell you that the total value, after summing up all the "
            "individual components and double-checking my calculations, is 5000. "
            "I hope this information is helpful to you! Please let me know if "
            "you have any other questions."
        )
        
        checker = StructureChecker(max_words=50)
        result = checker.check(verbose_answer, question)
        
        assert not result.passed
        assert "Too verbose" in result.issues[0]


# =============================================================================
# Edge Cases
# =============================================================================

class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""
    
    def test_unicode_handling(self, sample_sql_results):
        """Should handle unicode characters."""
        checker = AnswerQualityChecker(enable_nli=False)
        question = "What is the volume?"
        answer = "The volume is 5000 units. 🎉"
        
        report = checker.check(question, answer, sample_sql_results)
        
        # Should not crash
        assert report.overall_score > 0
    
    def test_very_long_answer(self, sample_sql_results):
        """Should handle very long answers."""
        checker = AnswerQualityChecker(enable_nli=False)
        question = "What is the volume?"
        answer = "The volume is 5000. " * 100  # Very repetitive
        
        report = checker.check(question, answer, sample_sql_results)
        
        # Should flag as too verbose
        assert not report.structure.passed
    
    def test_empty_answer(self, sample_sql_results):
        """Should handle empty answers."""
        checker = AnswerQualityChecker(enable_nli=False)
        question = "What is the volume?"
        answer = ""
        
        report = checker.check(question, answer, sample_sql_results)
        
        # Should fail structure check
        assert not report.structure.passed
    
    def test_numeric_only_answer(self, single_row_results):
        """Should handle numeric-only answers."""
        checker = FactualGroundingChecker()
        answer = "11300"
        
        result = checker.check(answer, single_row_results)
        
        assert result.passed
        assert 11300.0 in result.details["grounded"]
    
    def test_decimal_precision(self):
        """Should handle decimal numbers correctly."""
        checker = FactualGroundingChecker(tolerance=0.001)
        sql_results = [{"average": 3766.67}]
        answer = "The average is 3766.67."
        
        result = checker.check(answer, sql_results)
        
        assert result.passed
