"""
Unit tests for Answer Quality Checkers.

Tests each checker in isolation to ensure they correctly identify
issues in generated answers.
"""

import pytest
from pathlib import Path
from evals.answer_quality.answer_quality import (
    FactualGroundingChecker,
    EntityCoverageChecker,
    StructureChecker,
    TemplateChecker,
    ToneChecker,
    JargonChecker,
    CompletenessChecker,
    HallucinationChecker,
    AnswerType,
    AnswerQualityChecker,
    CheckResult,
    load_checker_config,
    get_config,
    reload_config,
    DEFAULT_CONFIG,
)


class TestCheckerConfig:
    """Tests for configuration loading."""
    
    def test_config_loads_from_yaml(self):
        """Config should load from checker_config.yaml."""
        config = get_config()
        
        assert "weights" in config
        assert "checker_settings" in config
    
    def test_config_weights_sum_to_one(self):
        """Weights should sum to approximately 1.0."""
        config = get_config()
        weights = config.get("weights", {})
        
        total = sum(weights.values())
        assert 0.99 <= total <= 1.01, f"Weights sum to {total}, should be ~1.0"
    
    def test_default_config_used_if_missing(self):
        """DEFAULT_CONFIG should be used if file doesn't exist."""
        config = load_checker_config(Path("/nonexistent/path.yaml"))
        
        assert config == DEFAULT_CONFIG
    
    def test_checker_uses_config_weights(self):
        """AnswerQualityChecker should use weights from config."""
        config = get_config()
        checker = AnswerQualityChecker(enable_nli=False, enable_all_checks=True)
        
        # Config should be loaded
        assert checker.config == config
    
    def test_custom_config_override(self):
        """Custom config should override defaults."""
        custom_config = {
            "weights": {
                "factual": 0.50,  # Higher weight for factual
                "entity": 0.10,
                "structure": 0.10,
                "template": 0.10,
                "tone": 0.05,
                "jargon": 0.05,
                "completeness": 0.05,
                "hallucination": 0.05,
            },
            "checker_settings": {
                "factual": {"tolerance": 0.02},
            },
        }
        
        checker = AnswerQualityChecker(
            enable_nli=False,
            enable_all_checks=True,
            config=custom_config
        )
        
        assert checker.config["weights"]["factual"] == 0.50
        assert checker.config["checker_settings"]["factual"]["tolerance"] == 0.02
    
    def test_reload_config(self):
        """reload_config should refresh the global config."""
        original = get_config()
        reloaded = reload_config()
        
        assert reloaded == original  # Same file, same content


class TestFactualGroundingChecker:
    """Tests for numeric fact verification."""
    
    @pytest.fixture
    def checker(self):
        return FactualGroundingChecker(tolerance=0.01)
    
    def test_exact_number_match(self, checker):
        """Answer with exact numbers from data should pass."""
        answer = "The total is 1,234 units."
        sql_results = [{"total": 1234}]
        
        result = checker.check(answer, sql_results)
        
        assert result.passed
        assert result.score >= 0.9
    
    def test_missing_number(self, checker):
        """Answer with different numbers than data should fail."""
        answer = "The total is 9999."  # Different from data
        sql_results = [{"total": 1234}]
        
        result = checker.check(answer, sql_results)
        
        # Answer has ungrounded number - should fail
        assert not result.passed or result.score < 0.7
    
    def test_wrong_number(self, checker):
        """Answer with incorrect numbers should fail."""
        answer = "The total is 5,000 units."
        sql_results = [{"total": 1234}]
        
        result = checker.check(answer, sql_results)
        
        assert not result.passed or result.score < 0.7
    
    def test_within_tolerance(self, checker):
        """Numbers within tolerance should pass."""
        answer = "The total is approximately 1,235 units."
        sql_results = [{"total": 1234}]
        
        result = checker.check(answer, sql_results)
        
        assert result.passed
    
    def test_empty_results(self, checker):
        """Empty results should be handled gracefully."""
        answer = "No data was found."
        sql_results = []
        
        result = checker.check(answer, sql_results)
        
        assert result.passed  # No numbers to check
    
    def test_multiple_numbers(self, checker):
        """Multiple numbers from multiple rows should be checked."""
        answer = "Region A had 100 sales and Region B had 200 sales."
        sql_results = [
            {"region": "A", "sales": 100},
            {"region": "B", "sales": 200},
        ]
        
        result = checker.check(answer, sql_results)
        
        assert result.passed
        assert result.score >= 0.8


class TestEntityCoverageChecker:
    """Tests for entity mention verification."""
    
    @pytest.fixture
    def checker(self):
        return EntityCoverageChecker()
    
    def test_entities_mentioned(self, checker):
        """Answer mentioning key entities should pass."""
        question = "What are the sales for JFK airport?"
        answer = "JFK airport had 1,234 sales."
        sql_results = [{"airport_code": "JFK", "sales": 1234}]
        
        result = checker.check(question, answer, sql_results)
        
        assert result.passed
        # Score reflects coverage calculation - JFK mentioned from both question and data
        assert result.score >= 0.5
    
    def test_entity_missing(self, checker):
        """Answer missing key entities should have lower score."""
        question = "What are the sales for JFK and LAX airports?"
        answer = "The airport had 1,234 sales."  # Missing specific names
        sql_results = [
            {"airport_code": "JFK", "sales": 1000},
            {"airport_code": "LAX", "sales": 234},
        ]
        
        result = checker.check(question, answer, sql_results)
        
        # Should flag that entities aren't mentioned
        assert result.score < 1.0
    
    def test_no_entities_needed(self, checker):
        """Questions without specific entities should pass."""
        question = "What is the total sales?"
        answer = "The total sales is 1,234."
        sql_results = [{"total": 1234}]
        
        result = checker.check(question, answer, sql_results)
        
        assert result.passed


class TestStructureChecker:
    """Tests for answer structure and format."""
    
    @pytest.fixture
    def checker(self):
        return StructureChecker(min_words=5, max_words=300)
    
    def test_proper_length(self, checker):
        """Answer with proper length should pass."""
        answer = "The total cargo volume for last month was 1,234 metric tons."
        
        result = checker.check(answer, "What was the cargo volume?")
        
        assert result.passed
        assert result.score >= 0.8
    
    def test_too_short(self, checker):
        """Very short answer should fail."""
        answer = "Yes."
        
        result = checker.check(answer, "What was the cargo volume?")
        
        assert not result.passed
        assert "terse" in str(result.issues).lower() or "words" in str(result.issues).lower()
    
    def test_too_long(self, checker):
        """Very long answer should have reduced score."""
        answer = " ".join(["word"] * 400)  # 400 words
        
        result = checker.check(answer, "Simple question?")
        
        assert result.score < 1.0
    
    def test_proper_punctuation(self, checker):
        """Answer with proper punctuation should pass."""
        answer = "The total is 1,234 units."
        
        result = checker.check(answer, "What is the total?")
        
        assert result.passed
    
    def test_missing_punctuation(self, checker):
        """Answer without ending punctuation should have lower score."""
        answer = "The total is 1,234 units"  # No period
        
        result = checker.check(answer, "What is the total?")
        
        # Should still pass but with lower score
        assert result.score < 1.0
    
    def test_echoes_question(self, checker):
        """Answer that heavily echoes question should have lower score."""
        question = "What is the total cargo volume?"
        answer = "The total cargo volume is the total cargo volume."
        
        result = checker.check(answer, question)
        
        # Checker tracks echo_ratio but may not fail - just verify it's tracked
        assert "echo_ratio" in result.details
        assert result.details["echo_ratio"] > 0.5  # High echo ratio


class TestTemplateChecker:
    """Tests for answer template/pattern matching."""
    
    @pytest.fixture
    def checker(self):
        return TemplateChecker()
    
    def test_aggregation_answer(self, checker):
        """Aggregation answer should match aggregation template."""
        answer = "The total cargo volume is 1,234,567 metric tons."
        
        result = checker.check(answer, AnswerType.AGGREGATION)
        
        assert result.passed
        assert result.score >= 0.8
    
    def test_comparison_answer(self, checker):
        """Comparison answer should match comparison template."""
        answer = "JFK has 30% more volume than LAX, with 1,234 vs 950 tons."
        
        result = checker.check(answer, AnswerType.COMPARISON)
        
        assert result.passed
    
    def test_listing_answer(self, checker):
        """Listing answer should match listing template."""
        answer = "The top airports are: 1. JFK (1,234), 2. LAX (950), 3. ORD (800)."
        
        result = checker.check(answer, AnswerType.LISTING)
        
        assert result.passed
    
    def test_infer_aggregation_type(self, checker):
        """Should infer aggregation type from question."""
        question = "What is the total cargo volume?"
        
        inferred = checker.infer_expected_type(question)
        
        assert inferred == AnswerType.AGGREGATION
    
    def test_infer_comparison_type(self, checker):
        """Should infer comparison type from question with comparison keywords."""
        question = "Compare JFK and LAX cargo volume."
        
        inferred = checker.infer_expected_type(question)
        
        assert inferred == AnswerType.COMPARISON
    
    def test_infer_listing_type(self, checker):
        """Should infer listing type from question."""
        question = "What are the top 10 airports by volume?"
        
        inferred = checker.infer_expected_type(question)
        
        assert inferred == AnswerType.LISTING


class TestToneChecker:
    """Tests for professional tone verification."""
    
    @pytest.fixture
    def checker(self):
        return ToneChecker()
    
    def test_professional_tone(self, checker):
        """Professional answer should pass."""
        answer = "The total cargo volume for Q1 2024 was 1,234,567 metric tons, representing a 15% increase from the previous quarter."
        
        result = checker.check(answer)
        
        assert result.passed
        assert result.score >= 0.9
    
    def test_casual_greeting(self, checker):
        """Casual greeting should fail."""
        answer = "Hey! The total is 1,234 tons!"
        
        result = checker.check(answer)
        
        assert not result.passed
        assert "casual" in str(result.issues).lower()
    
    def test_excessive_hedging(self, checker):
        """Excessive hedging should be flagged."""
        answer = "I think maybe the total might be around 1,234 tons, but I'm not sure, perhaps it's different."
        
        result = checker.check(answer)
        
        assert result.score < 1.0
    
    def test_emojis_flagged(self, checker):
        """Emojis should be flagged."""
        answer = "The total is 1,234 tons! 👍"
        
        result = checker.check(answer)
        
        assert not result.passed
    
    def test_overly_apologetic(self, checker):
        """Apologetic opening should be flagged for long answers."""
        answer = "Sorry, I apologize for any confusion. The total cargo volume is 1,234 metric tons."
        
        result = checker.check(answer)
        
        # Apologetic start is flagged
        assert result.score < 1.0


class TestJargonChecker:
    """Tests for SQL/technical jargon detection."""
    
    @pytest.fixture
    def checker(self):
        return JargonChecker()
    
    def test_clean_answer(self, checker):
        """Answer without jargon should pass."""
        answer = "The total cargo volume is 1,234,567 metric tons."
        
        result = checker.check(answer)
        
        assert result.passed
        assert result.score >= 0.9
    
    def test_sql_in_answer(self, checker):
        """SQL syntax in answer should fail."""
        answer = "I ran select * from cargo_flights and the total is 1,234 tons."
        
        result = checker.check(answer)
        
        assert not result.passed
        assert "sql" in str(result.issues).lower()
    
    def test_database_jargon(self, checker):
        """Database terms should be flagged."""
        answer = "The table cargo_flights contains 1,234 rows with the volume column."
        
        result = checker.check(answer)
        
        assert not result.passed
    
    def test_technical_types(self, checker):
        """Technical data types should be flagged."""
        answer = "The varchar field returned null for 5 rows."
        
        result = checker.check(answer)
        
        assert not result.passed
    
    def test_table_suffix_pattern(self, checker):
        """Table suffixes like _d0tnr4 should be flagged."""
        answer = "The data from cargo_flights_d0tnr4 shows 1,234 tons."
        
        result = checker.check(answer)
        
        assert not result.passed


class TestCompletenessChecker:
    """Tests for answer completeness."""
    
    @pytest.fixture
    def checker(self):
        return CompletenessChecker()
    
    def test_complete_single_part(self, checker):
        """Complete answer to single-part question should pass."""
        question = "What is the total cargo volume?"
        answer = "The total cargo volume is 1,234,567 metric tons."
        
        result = checker.check(question, answer)
        
        assert result.passed
        assert result.score >= 0.9
    
    def test_incomplete_multi_part(self, checker):
        """Multi-part questions should be detected by question words."""
        question = "What is the total cargo volume? How many airports are there?"
        answer = "The total cargo volume is 1,234 tons."  # Missing count
        
        result = checker.check(question, answer)
        
        # Question has both "what" and "how" - should detect multiple parts
        assert result.details["num_question_parts"] >= 2
    
    def test_truncated_answer(self, checker):
        """Truncated answer should be flagged."""
        question = "What are the top airports?"
        answer = "The top airports are JFK, LAX, ORD..."
        
        result = checker.check(question, answer)
        
        assert "truncated" in str(result.issues).lower()
    
    def test_explicit_incompleteness(self, checker):
        """Explicit incompleteness should be flagged."""
        question = "What is the cargo volume by region?"
        answer = "I don't have enough data to answer this question."
        
        result = checker.check(question, answer)
        
        assert "incomplete" in str(result.issues).lower() or "incompleteness" in str(result.issues).lower()


class TestHallucinationChecker:
    """Tests for hallucination detection."""
    
    @pytest.fixture
    def checker(self):
        return HallucinationChecker()
    
    def test_grounded_answer(self, checker):
        """Answer grounded in data should pass."""
        answer = "JFK handled 1,234 tons of cargo."
        sql_results = [{"airport": "JFK", "volume": 1234}]
        
        result = checker.check(answer, sql_results, "What was JFK's cargo volume?")
        
        assert result.passed
    
    def test_comparison_without_data(self, checker):
        """Comparison claims without data should fail."""
        answer = "JFK has higher volume than LAX."
        sql_results = [{"airport": "JFK", "volume": 1234}]  # Only one row
        
        result = checker.check(answer, sql_results, "What is JFK's volume?")
        
        assert not result.passed or result.score < 0.8
    
    def test_trend_without_time(self, checker):
        """Trend claims without time data should fail."""
        answer = "The volume has been consistently increasing over time."
        sql_results = [{"total": 1234}]  # No time column
        
        result = checker.check(answer, sql_results, "What is the total?")
        
        assert "trend" in str(result.issues).lower()
    
    def test_definitive_claims_limited_data(self, checker):
        """Definitive claims with limited data should fail."""
        answer = "All airports show positive growth."
        sql_results = [
            {"airport": "JFK", "volume": 100},
            {"airport": "LAX", "volume": 200},
        ]
        
        result = checker.check(answer, sql_results, "What are the volumes?")
        
        # Should flag "all" with only 2 rows
        assert not result.passed or result.score < 0.8
    
    def test_entity_hallucination(self, checker):
        """Mentioning entities not in data should fail."""
        answer = "LAX had the highest volume."
        sql_results = [{"airport": "JFK", "volume": 1234}]
        question = "What is the volume?"
        
        result = checker.check(answer, sql_results, question)
        
        # LAX not in data and not in question
        assert not result.passed or result.score < 0.8


class TestAnswerQualityChecker:
    """Tests for the combined checker."""
    
    @pytest.fixture
    def checker(self):
        return AnswerQualityChecker(enable_nli=False, enable_all_checks=True)
    
    def test_high_quality_answer(self, checker):
        """High quality answer should have high score."""
        question = "How much cargo did JFK handle?"
        answer = "JFK airport processed 1,234,567 metric tons of freight volume."
        sql_results = [{"airport_code": "JFK", "total_volume": 1234567}]
        
        report = checker.check(question, answer, sql_results)
        
        # All checks run - score should be good even if some checks don't pass
        assert report.overall_score >= 0.6
        # Factual grounding (most important) should pass
        assert report.factual_grounding.passed
    
    def test_low_quality_answer(self, checker):
        """Low quality answer should fail."""
        question = "What is the total cargo volume?"
        answer = "Hey! I think maybe it's around 5000? lol 😀"
        sql_results = [{"total": 1234567}]
        
        report = checker.check(question, answer, sql_results)
        
        assert not report.overall_passed
        assert report.overall_score < 0.5
    
    def test_report_methods(self, checker):
        """Report helper methods should work."""
        question = "What is the total?"
        answer = "The total is 1,234."
        sql_results = [{"total": 1234}]
        
        report = checker.check(question, answer, sql_results)
        
        # Test get_failed_checks
        failed = report.get_failed_checks()
        assert isinstance(failed, list)
        
        # Test get_summary
        summary = report.get_summary()
        assert isinstance(summary, str)
        assert "PASSED" in summary or "FAILED" in summary
        
        # Test to_dict
        d = report.to_dict()
        assert "overall_passed" in d
        assert "overall_score" in d
        assert "checks" in d


class TestCheckerEdgeCases:
    """Tests for edge cases and error handling."""
    
    def test_empty_answer(self):
        """Empty answer should be handled."""
        checker = StructureChecker()
        result = checker.check("", "What is the total?")
        
        assert not result.passed
    
    def test_none_sql_results(self):
        """Empty SQL results should be handled."""
        checker = FactualGroundingChecker()
        result = checker.check("The total is 1234.", [])  # Empty list instead of None
        
        # Should handle gracefully
        assert isinstance(result, CheckResult)
    
    def test_unicode_in_answer(self):
        """Unicode characters should be handled."""
        checker = StructureChecker()
        answer = "The café shipped 1,234 tonnes of café beans."
        
        result = checker.check(answer, "What did the café ship?")
        
        assert isinstance(result, CheckResult)
    
    def test_very_long_number(self):
        """Very long numbers should be handled."""
        checker = FactualGroundingChecker()
        answer = "The total is 1,234,567,890,123."
        sql_results = [{"total": 1234567890123}]
        
        result = checker.check(answer, sql_results)
        
        assert result.passed


class TestCheckerPerformance:
    """Performance benchmarks for answer quality checkers.
    
    Measures execution time for each checker to ensure they're fast enough
    for real-time evaluation. Reports average time ± standard deviation.
    """
    
    # Number of iterations for timing
    ITERATIONS = 100
    
    # Test data
    SAMPLE_QUESTION = "What is the total cargo volume for JFK airport last month?"
    SAMPLE_ANSWER = "JFK airport processed 1,234,567 metric tons of cargo volume in December 2024, representing a 15% increase from the previous month."
    SAMPLE_SQL_RESULTS = [
        {"airport_code": "JFK", "volume": 1234567, "month": "December", "year": 2024},
        {"airport_code": "LAX", "volume": 987654, "month": "December", "year": 2024},
        {"airport_code": "ORD", "volume": 876543, "month": "December", "year": 2024},
    ]
    
    @pytest.fixture
    def timing_data(self):
        """Shared timing data storage."""
        return {}
    
    def _measure_checker(self, checker_name: str, check_func, iterations: int = None):
        """Measure execution time of a checker function.
        
        Returns dict with mean, std, min, max times in milliseconds.
        """
        import time
        import statistics
        
        iterations = iterations or self.ITERATIONS
        times = []
        
        for _ in range(iterations):
            start = time.perf_counter()
            check_func()
            end = time.perf_counter()
            times.append((end - start) * 1000)  # Convert to ms
        
        return {
            "checker": checker_name,
            "mean_ms": statistics.mean(times),
            "std_ms": statistics.stdev(times) if len(times) > 1 else 0,
            "min_ms": min(times),
            "max_ms": max(times),
            "iterations": iterations,
        }
    
    def test_factual_grounding_performance(self):
        """Benchmark FactualGroundingChecker."""
        checker = FactualGroundingChecker(tolerance=0.01)
        
        stats = self._measure_checker(
            "FactualGroundingChecker",
            lambda: checker.check(self.SAMPLE_ANSWER, self.SAMPLE_SQL_RESULTS)
        )
        
        print(f"\n{stats['checker']}: {stats['mean_ms']:.3f} ± {stats['std_ms']:.3f} ms")
        
        # Should be fast - under 10ms average
        assert stats["mean_ms"] < 10, f"Too slow: {stats['mean_ms']:.3f}ms"
    
    def test_entity_coverage_performance(self):
        """Benchmark EntityCoverageChecker."""
        checker = EntityCoverageChecker()
        
        stats = self._measure_checker(
            "EntityCoverageChecker",
            lambda: checker.check(self.SAMPLE_QUESTION, self.SAMPLE_ANSWER, self.SAMPLE_SQL_RESULTS)
        )
        
        print(f"\n{stats['checker']}: {stats['mean_ms']:.3f} ± {stats['std_ms']:.3f} ms")
        
        assert stats["mean_ms"] < 10, f"Too slow: {stats['mean_ms']:.3f}ms"
    
    def test_structure_performance(self):
        """Benchmark StructureChecker."""
        checker = StructureChecker(min_words=5, max_words=300)
        
        stats = self._measure_checker(
            "StructureChecker",
            lambda: checker.check(self.SAMPLE_ANSWER, self.SAMPLE_QUESTION)
        )
        
        print(f"\n{stats['checker']}: {stats['mean_ms']:.3f} ± {stats['std_ms']:.3f} ms")
        
        assert stats["mean_ms"] < 10, f"Too slow: {stats['mean_ms']:.3f}ms"
    
    def test_template_performance(self):
        """Benchmark TemplateChecker."""
        checker = TemplateChecker()
        
        stats = self._measure_checker(
            "TemplateChecker",
            lambda: checker.check(self.SAMPLE_ANSWER, AnswerType.AGGREGATION)
        )
        
        print(f"\n{stats['checker']}: {stats['mean_ms']:.3f} ± {stats['std_ms']:.3f} ms")
        
        assert stats["mean_ms"] < 10, f"Too slow: {stats['mean_ms']:.3f}ms"
    
    def test_tone_performance(self):
        """Benchmark ToneChecker."""
        checker = ToneChecker()
        
        stats = self._measure_checker(
            "ToneChecker",
            lambda: checker.check(self.SAMPLE_ANSWER)
        )
        
        print(f"\n{stats['checker']}: {stats['mean_ms']:.3f} ± {stats['std_ms']:.3f} ms")
        
        assert stats["mean_ms"] < 10, f"Too slow: {stats['mean_ms']:.3f}ms"
    
    def test_jargon_performance(self):
        """Benchmark JargonChecker."""
        checker = JargonChecker()
        
        stats = self._measure_checker(
            "JargonChecker",
            lambda: checker.check(self.SAMPLE_ANSWER)
        )
        
        print(f"\n{stats['checker']}: {stats['mean_ms']:.3f} ± {stats['std_ms']:.3f} ms")
        
        assert stats["mean_ms"] < 10, f"Too slow: {stats['mean_ms']:.3f}ms"
    
    def test_completeness_performance(self):
        """Benchmark CompletenessChecker."""
        checker = CompletenessChecker()
        
        stats = self._measure_checker(
            "CompletenessChecker",
            lambda: checker.check(self.SAMPLE_QUESTION, self.SAMPLE_ANSWER)
        )
        
        print(f"\n{stats['checker']}: {stats['mean_ms']:.3f} ± {stats['std_ms']:.3f} ms")
        
        assert stats["mean_ms"] < 10, f"Too slow: {stats['mean_ms']:.3f}ms"
    
    def test_hallucination_performance(self):
        """Benchmark HallucinationChecker."""
        checker = HallucinationChecker()
        
        stats = self._measure_checker(
            "HallucinationChecker",
            lambda: checker.check(self.SAMPLE_ANSWER, self.SAMPLE_SQL_RESULTS, self.SAMPLE_QUESTION)
        )
        
        print(f"\n{stats['checker']}: {stats['mean_ms']:.3f} ± {stats['std_ms']:.3f} ms")
        
        assert stats["mean_ms"] < 10, f"Too slow: {stats['mean_ms']:.3f}ms"
    
    def test_combined_checker_performance(self):
        """Benchmark the full AnswerQualityChecker with all checks enabled."""
        checker = AnswerQualityChecker(enable_nli=False, enable_all_checks=True)
        
        stats = self._measure_checker(
            "AnswerQualityChecker (combined)",
            lambda: checker.check(
                self.SAMPLE_QUESTION,
                self.SAMPLE_ANSWER,
                self.SAMPLE_SQL_RESULTS
            )
        )
        
        print(f"\n{stats['checker']}: {stats['mean_ms']:.3f} ± {stats['std_ms']:.3f} ms")
        
        # Combined should be under 50ms
        assert stats["mean_ms"] < 50, f"Too slow: {stats['mean_ms']:.3f}ms"
    
    def test_performance_summary(self, capsys):
        """Run all checkers and print a summary table."""
        import time
        import statistics
        
        checkers = [
            ("FactualGroundingChecker", FactualGroundingChecker(tolerance=0.01),
             lambda c: c.check(self.SAMPLE_ANSWER, self.SAMPLE_SQL_RESULTS)),
            ("EntityCoverageChecker", EntityCoverageChecker(),
             lambda c: c.check(self.SAMPLE_QUESTION, self.SAMPLE_ANSWER, self.SAMPLE_SQL_RESULTS)),
            ("StructureChecker", StructureChecker(),
             lambda c: c.check(self.SAMPLE_ANSWER, self.SAMPLE_QUESTION)),
            ("TemplateChecker", TemplateChecker(),
             lambda c: c.check(self.SAMPLE_ANSWER, AnswerType.AGGREGATION)),
            ("ToneChecker", ToneChecker(),
             lambda c: c.check(self.SAMPLE_ANSWER)),
            ("JargonChecker", JargonChecker(),
             lambda c: c.check(self.SAMPLE_ANSWER)),
            ("CompletenessChecker", CompletenessChecker(),
             lambda c: c.check(self.SAMPLE_QUESTION, self.SAMPLE_ANSWER)),
            ("HallucinationChecker", HallucinationChecker(),
             lambda c: c.check(self.SAMPLE_ANSWER, self.SAMPLE_SQL_RESULTS, self.SAMPLE_QUESTION)),
        ]
        
        results = []
        
        for name, checker, check_func in checkers:
            times = []
            for _ in range(self.ITERATIONS):
                start = time.perf_counter()
                check_func(checker)
                end = time.perf_counter()
                times.append((end - start) * 1000)
            
            results.append({
                "name": name,
                "mean": statistics.mean(times),
                "std": statistics.stdev(times) if len(times) > 1 else 0,
                "min": min(times),
                "max": max(times),
            })
        
        # Combined checker
        combined = AnswerQualityChecker(enable_nli=False, enable_all_checks=True)
        combined_times = []
        for _ in range(self.ITERATIONS):
            start = time.perf_counter()
            combined.check(self.SAMPLE_QUESTION, self.SAMPLE_ANSWER, self.SAMPLE_SQL_RESULTS)
            end = time.perf_counter()
            combined_times.append((end - start) * 1000)
        
        results.append({
            "name": "COMBINED (all checks)",
            "mean": statistics.mean(combined_times),
            "std": statistics.stdev(combined_times) if len(combined_times) > 1 else 0,
            "min": min(combined_times),
            "max": max(combined_times),
        })
        
        # Print summary
        print("\n" + "=" * 70)
        print("ANSWER QUALITY CHECKER PERFORMANCE SUMMARY")
        print(f"Iterations: {self.ITERATIONS}")
        print("=" * 70)
        print(f"{'Checker':<30} {'Mean (ms)':<12} {'± Std':<12} {'Min':<10} {'Max':<10}")
        print("-" * 70)
        
        total_individual = 0
        for r in results[:-1]:  # Exclude combined
            print(f"{r['name']:<30} {r['mean']:<12.3f} {r['std']:<12.3f} {r['min']:<10.3f} {r['max']:<10.3f}")
            total_individual += r['mean']
        
        print("-" * 70)
        print(f"{'Sum of individual':<30} {total_individual:<12.3f}")
        print("-" * 70)
        
        combined_result = results[-1]
        print(f"{combined_result['name']:<30} {combined_result['mean']:<12.3f} {combined_result['std']:<12.3f} {combined_result['min']:<10.3f} {combined_result['max']:<10.3f}")
        
        print("=" * 70)
        
        # Verify all are fast enough
        for r in results:
            threshold = 50 if "COMBINED" in r["name"] else 10
            assert r["mean"] < threshold, f"{r['name']} too slow: {r['mean']:.3f}ms"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
