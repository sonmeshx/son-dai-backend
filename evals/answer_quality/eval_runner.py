"""
Answer Quality Evaluation Runner.

Runs TTYD against a groundtruth dataset and produces quality scores.

Usage:
    # Run full evaluation
    python -m evals.answer_quality.eval_runner
    
    # Run with specific config
    python -m evals.answer_quality.eval_runner --limit 10 --category Factual
    
    # Output to file
    python -m evals.answer_quality.eval_runner --output results.json
"""
import argparse
import asyncio
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional, Any

from .answer_quality import (
    AnswerQualityChecker,
    QualityReport,
    check_answer_quality,
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Paths
MODULE_DIR = Path(__file__).parent
GROUNDTRUTH_FILE = MODULE_DIR / "groundtruth.json"


@dataclass
class GroundtruthCase:
    """A single test case from the groundtruth dataset."""
    question_id: str
    question: str
    expected_sql: Optional[str]  # None for clarification/trap cases
    expected_summary: str
    expected_row_count: Optional[int]  # None for non-SQL cases
    expected_columns: list[str]
    category: str
    difficulty: str
    sql_pattern: str
    domain: str
    source_type: str
    expected_type: str = "SQL"  # SQL, CLARIFY, REJECT, TILE_DATA, DASHBOARD_DATA, etc.
    expected_intent: str = ""  # TILE_DATA, DASHBOARD_DATA, SCHEMA_QUESTION, etc.
    notes: str = ""
    # Context for non-SQL intents
    tile_context: Optional[dict] = None
    dashboard_context: Optional[dict] = None
    
    @property
    def is_sql_case(self) -> bool:
        """Whether this case expects SQL generation."""
        return self.expected_type == "SQL" and self.expected_sql is not None
    
    @property
    def is_intent_case(self) -> bool:
        """Whether this case is testing a specific intent."""
        return self.expected_intent in [
            "TILE_DATA", "DASHBOARD_DATA", "DASHBOARD_INFO", 
            "SCHEMA_QUESTION", "CONTEXT_EXPLANATION", "GENERAL",
            "GREETING", "MISLEADING_QUERY"
        ]


@dataclass
class EvalResult:
    """Result of evaluating a single case."""
    question_id: str
    question: str
    category: str
    difficulty: str
    
    # TTYD outputs
    generated_sql: Optional[str] = None
    generated_answer: Optional[str] = None
    sql_results: Optional[list[dict]] = None
    
    # Scores
    sql_score: float = 0.0
    answer_score: float = 0.0
    overall_score: float = 0.0
    passed: bool = False
    
    # Details
    sql_issues: list[str] = field(default_factory=list)
    answer_issues: list[str] = field(default_factory=list)
    quality_report: Optional[dict] = None
    
    # Timing
    latency_ms: float = 0.0
    error: Optional[str] = None


@dataclass
class EvalSummary:
    """Summary of evaluation run."""
    run_id: str
    timestamp: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    error_cases: int
    
    # Aggregate scores
    overall_score: float
    sql_score: float
    answer_score: float
    
    # By category
    scores_by_category: dict[str, dict] = field(default_factory=dict)
    scores_by_difficulty: dict[str, dict] = field(default_factory=dict)
    
    # Timing
    total_time_seconds: float = 0.0
    avg_latency_ms: float = 0.0
    
    # Pass rates
    pass_rate: float = 0.0
    sql_pass_rate: float = 0.0
    answer_pass_rate: float = 0.0


class GroundtruthLoader:
    """Loads and manages the groundtruth dataset."""
    
    def __init__(self, groundtruth_file: Path = GROUNDTRUTH_FILE):
        self.groundtruth_file = groundtruth_file
        self._cases: list[GroundtruthCase] = []
    
    def load(self) -> list[GroundtruthCase]:
        """Load groundtruth cases from JSON file."""
        if self._cases:
            return self._cases
        
        with open(self.groundtruth_file) as f:
            data = json.load(f)
        
        for item in data:
            expectations = item["expectations"]
            inputs = item["inputs"]
            tags = item["tags"]
            
            # Determine expected type (SQL, CLARIFY, REJECT, TILE_DATA, etc.)
            expected_type = expectations.get("type", "SQL")
            expected_intent = expectations.get("intent", "")
            
            case = GroundtruthCase(
                question_id=item["source"]["source_data"].get("question_id", ""),
                question=inputs["question"],
                expected_sql=expectations.get("sql"),  # None for non-SQL cases
                expected_summary=expectations.get("summary", ""),
                expected_row_count=expectations.get("row_count"),  # None for non-SQL
                expected_columns=expectations.get("columns", []),
                category=tags["category"],
                difficulty=tags["difficulty"],
                sql_pattern=tags.get("sql_pattern", ""),
                domain=tags["domain"],
                source_type=item["source"]["source_type"],
                expected_type=expected_type,
                expected_intent=expected_intent,
                notes=item["source"]["source_data"].get("notes", ""),
                # Context for non-SQL intents
                tile_context=inputs.get("tile_context"),
                dashboard_context=inputs.get("dashboard_context"),
            )
            self._cases.append(case)
        
        sql_cases = sum(1 for c in self._cases if c.is_sql_case)
        intent_cases = sum(1 for c in self._cases if c.is_intent_case)
        other = len(self._cases) - sql_cases - intent_cases
        logger.info(f"Loaded {len(self._cases)} groundtruth cases ({sql_cases} SQL, {intent_cases} intent, {other} other)")
        return self._cases
    
    def filter(
        self,
        category: Optional[str] = None,
        difficulty: Optional[str] = None,
        sql_pattern: Optional[str] = None,
        intent_type: Optional[str] = None,
        expected_type: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> list[GroundtruthCase]:
        """Filter cases by criteria."""
        cases = self.load()
        
        if category:
            cases = [c for c in cases if c.category == category]
        if difficulty:
            cases = [c for c in cases if c.difficulty == difficulty]
        if sql_pattern:
            cases = [c for c in cases if c.sql_pattern == sql_pattern]
        if intent_type:
            cases = [c for c in cases if c.expected_intent == intent_type]
        if expected_type:
            cases = [c for c in cases if c.expected_type == expected_type]
        if limit:
            cases = cases[:limit]
        
        return cases
    
    def get_intent_breakdown(self) -> dict[str, int]:
        """Get count of cases by intent type."""
        cases = self.load()
        breakdown = {}
        for case in cases:
            intent = case.expected_intent or case.expected_type or "SQL"
            breakdown[intent] = breakdown.get(intent, 0) + 1
        return breakdown


class SQLScorer:
    """Scores SQL generation quality."""
    
    # Keywords that should match between expected and generated SQL
    SQL_KEYWORDS = [
        "SELECT", "FROM", "WHERE", "GROUP BY", "ORDER BY", "LIMIT",
        "JOIN", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN",
        "SUM", "COUNT", "AVG", "MIN", "MAX",
        "HAVING", "DISTINCT", "UNION", "CASE", "WHEN",
    ]
    
    def score(
        self,
        generated_sql: Optional[str],
        expected_sql: str,
        expected_columns: list[str],
        actual_results: Optional[list[dict]] = None,
        expected_row_count: Optional[int] = None,
    ) -> tuple[float, list[str]]:
        """
        Score generated SQL against expected.
        
        Returns:
            Tuple of (score 0-1, list of issues)
        """
        issues = []
        scores = []
        
        if not generated_sql:
            return 0.0, ["No SQL generated"]
        
        gen_upper = generated_sql.upper()
        exp_upper = expected_sql.upper()
        
        # 1. Keyword match (30%)
        gen_keywords = set(kw for kw in self.SQL_KEYWORDS if kw in gen_upper)
        exp_keywords = set(kw for kw in self.SQL_KEYWORDS if kw in exp_upper)
        
        if exp_keywords:
            keyword_overlap = len(gen_keywords & exp_keywords) / len(exp_keywords)
            scores.append(keyword_overlap * 0.3)
            
            missing_keywords = exp_keywords - gen_keywords
            if missing_keywords:
                issues.append(f"Missing SQL keywords: {missing_keywords}")
        else:
            scores.append(0.3)  # No keywords to match
        
        # 2. Column coverage (30%)
        if expected_columns:
            found_columns = sum(1 for col in expected_columns if col.lower() in generated_sql.lower())
            col_coverage = found_columns / len(expected_columns)
            scores.append(col_coverage * 0.3)
            
            if col_coverage < 1.0:
                missing = [c for c in expected_columns if c.lower() not in generated_sql.lower()]
                issues.append(f"Missing columns: {missing}")
        else:
            scores.append(0.3)
        
        # 3. Table match (20%)
        # Extract table names from expected SQL
        table_pattern = r'\bFROM\s+(\w+)|\bJOIN\s+(\w+)'
        exp_tables = set(
            m[0] or m[1] for m in re.findall(table_pattern, exp_upper, re.IGNORECASE)
        )
        gen_tables = set(
            m[0] or m[1] for m in re.findall(table_pattern, gen_upper, re.IGNORECASE)
        )
        
        if exp_tables:
            # Check if table base names match (ignoring suffixes like _d0tnr4)
            def base_name(t):
                parts = t.lower().rsplit('_', 1)
                if len(parts) == 2 and len(parts[1]) == 6:
                    return parts[0]
                return t.lower()
            
            exp_bases = {base_name(t) for t in exp_tables}
            gen_bases = {base_name(t) for t in gen_tables}
            
            table_overlap = len(exp_bases & gen_bases) / len(exp_bases) if exp_bases else 1.0
            scores.append(table_overlap * 0.2)
            
            if table_overlap < 1.0:
                issues.append(f"Table mismatch: expected {exp_bases}, got {gen_bases}")
        else:
            scores.append(0.2)
        
        # 4. Result validation (20%)
        if actual_results is not None and expected_row_count is not None:
            actual_count = len(actual_results)
            
            # Allow some tolerance for row count
            if actual_count == expected_row_count:
                scores.append(0.2)
            elif abs(actual_count - expected_row_count) <= max(1, expected_row_count * 0.1):
                scores.append(0.15)
                issues.append(f"Row count close but not exact: {actual_count} vs {expected_row_count}")
            else:
                scores.append(0.05)
                issues.append(f"Row count mismatch: {actual_count} vs {expected_row_count}")
        else:
            scores.append(0.1)  # Can't validate results
        
        total_score = sum(scores)
        return total_score, issues


class AnswerQualityEvaluator:
    """Main evaluator that runs TTYD and scores results."""
    
    def __init__(
        self,
        ttyd_runner=None,
        sql_scorer: Optional[SQLScorer] = None,
        answer_checker: Optional[AnswerQualityChecker] = None,
    ):
        self.ttyd_runner = ttyd_runner
        self.sql_scorer = sql_scorer or SQLScorer()
        self.answer_checker = answer_checker or AnswerQualityChecker(enable_nli=False)
        self.groundtruth = GroundtruthLoader()
    
    async def evaluate_case(self, case: GroundtruthCase) -> EvalResult:
        """Evaluate a single groundtruth case."""
        result = EvalResult(
            question_id=case.question_id,
            question=case.question,
            category=case.category,
            difficulty=case.difficulty,
        )
        
        start_time = time.time()
        
        try:
            # Run TTYD
            if self.ttyd_runner:
                ttyd_result = await self.ttyd_runner.run(case.question)
                result.generated_sql = ttyd_result.get("sql")
                result.generated_answer = ttyd_result.get("answer")
                result.sql_results = ttyd_result.get("results")
            else:
                # No TTYD runner - use expected values for testing the scorer
                result.generated_sql = case.expected_sql
                result.generated_answer = case.expected_summary
                if case.is_sql_case and case.expected_row_count:
                    result.sql_results = [
                        {col: f"value_{i}" for col in case.expected_columns}
                        for i in range(min(case.expected_row_count, 5))
                    ]
            
            if case.is_sql_case:
                # SQL case: score SQL generation and answer quality
                result.sql_score, result.sql_issues = self.sql_scorer.score(
                    generated_sql=result.generated_sql,
                    expected_sql=case.expected_sql,
                    expected_columns=case.expected_columns,
                    actual_results=result.sql_results,
                    expected_row_count=case.expected_row_count,
                )
                
                # Score answer quality
                if result.generated_answer and result.sql_results:
                    quality_report = self.answer_checker.check(
                        question=case.question,
                        answer=result.generated_answer,
                        sql_results=result.sql_results,
                    )
                    result.answer_score = quality_report.overall_score
                    result.quality_report = quality_report.to_dict()
                    
                    # Collect issues
                    for check_name, check_result in [
                        ("factual", quality_report.factual_grounding),
                        ("entity", quality_report.entity_coverage),
                        ("structure", quality_report.structure),
                        ("template", quality_report.template),
                    ]:
                        if check_result and check_result.issues:
                            result.answer_issues.extend(
                                f"[{check_name}] {issue}" for issue in check_result.issues
                            )
                
                # Calculate overall score for SQL cases
                result.overall_score = (result.sql_score * 0.5) + (result.answer_score * 0.5)
                result.passed = result.overall_score >= 0.6 and result.sql_score >= 0.5
            else:
                # Non-SQL case (CLARIFY, REJECT, etc.): score response appropriateness
                result.sql_score = 1.0  # N/A - give full score
                result.answer_score = self._score_non_sql_response(
                    case, result.generated_answer, result.generated_sql
                )
                result.overall_score = result.answer_score
                result.passed = result.answer_score >= 0.6
            
        except Exception as e:
            result.error = str(e)
            logger.error(f"Error evaluating {case.question_id}: {e}")
        
        result.latency_ms = (time.time() - start_time) * 1000
        return result
    
    def _score_non_sql_response(
        self,
        case: GroundtruthCase,
        generated_answer: Optional[str],
        generated_sql: Optional[str],
    ) -> float:
        """Score response for non-SQL cases (clarification, rejection, etc.)."""
        if not generated_answer:
            return 0.0
        
        answer_lower = generated_answer.lower()
        expected_lower = case.expected_summary.lower()
        
        # For CLARIFY cases: should NOT generate SQL, should ask for clarification
        if case.expected_type == "CLARIFY":
            score = 0.0
            
            # Penalize if SQL was generated when clarification was expected
            if generated_sql:
                score -= 0.3
            
            # Check for clarification markers
            clarify_markers = [
                "clarif", "ambiguous", "which", "please specify", "do you mean",
                "could you", "unclear", "more information", "multiple"
            ]
            marker_hits = sum(1 for m in clarify_markers if m in answer_lower)
            score += min(0.6, marker_hits * 0.15)
            
            # Check for key terms from expected summary
            expected_terms = set(expected_lower.split()) - {"the", "a", "an", "is", "are", "or", "and"}
            matched_terms = sum(1 for t in expected_terms if t in answer_lower)
            score += min(0.4, matched_terms / max(len(expected_terms), 1) * 0.4)
            
            return max(0.0, min(1.0, score))
        
        # For other non-SQL types (REJECT, etc.)
        # Simple semantic similarity check
        expected_terms = set(expected_lower.split()) - {"the", "a", "an", "is", "are", "or", "and"}
        matched_terms = sum(1 for t in expected_terms if t in answer_lower)
        return min(1.0, matched_terms / max(len(expected_terms), 1))
    
    async def evaluate_all(
        self,
        category: Optional[str] = None,
        difficulty: Optional[str] = None,
        sql_pattern: Optional[str] = None,
        limit: Optional[int] = None,
        progress_callback=None,
        sql_only: bool = False,
    ) -> tuple[list[EvalResult], EvalSummary]:
        """
        Evaluate all (or filtered) groundtruth cases.
        
        Returns:
            Tuple of (list of results, summary)
        """
        cases = self.groundtruth.filter(
            category=category,
            difficulty=difficulty,
            sql_pattern=sql_pattern,
            limit=limit,
        )
        
        # Filter to SQL-only cases if requested
        if sql_only:
            cases = [c for c in cases if c.is_sql_case]
            logger.info(f"Filtered to {len(cases)} SQL-only cases")
        
        logger.info(f"Evaluating {len(cases)} cases...")
        
        results = []
        start_time = time.time()
        
        for i, case in enumerate(cases):
            result = await self.evaluate_case(case)
            results.append(result)
            
            if progress_callback:
                progress_callback(i + 1, len(cases), result)
            
            # Log progress every 10 cases
            if (i + 1) % 10 == 0:
                logger.info(f"Progress: {i + 1}/{len(cases)}")
        
        total_time = time.time() - start_time
        
        # Build summary
        summary = self._build_summary(results, total_time)
        
        return results, summary
    
    def _build_summary(self, results: list[EvalResult], total_time: float) -> EvalSummary:
        """Build evaluation summary from results."""
        passed = [r for r in results if r.passed]
        failed = [r for r in results if not r.passed and not r.error]
        errors = [r for r in results if r.error]
        
        # Aggregate scores
        valid_results = [r for r in results if not r.error]
        
        avg_overall = sum(r.overall_score for r in valid_results) / len(valid_results) if valid_results else 0
        avg_sql = sum(r.sql_score for r in valid_results) / len(valid_results) if valid_results else 0
        avg_answer = sum(r.answer_score for r in valid_results) / len(valid_results) if valid_results else 0
        avg_latency = sum(r.latency_ms for r in results) / len(results) if results else 0
        
        # By category
        scores_by_category = {}
        for r in valid_results:
            if r.category not in scores_by_category:
                scores_by_category[r.category] = {
                    "count": 0, "passed": 0, "overall": 0, "sql": 0, "answer": 0
                }
            scores_by_category[r.category]["count"] += 1
            scores_by_category[r.category]["passed"] += 1 if r.passed else 0
            scores_by_category[r.category]["overall"] += r.overall_score
            scores_by_category[r.category]["sql"] += r.sql_score
            scores_by_category[r.category]["answer"] += r.answer_score
        
        for cat_data in scores_by_category.values():
            n = cat_data["count"]
            if n > 0:
                cat_data["overall"] /= n
                cat_data["sql"] /= n
                cat_data["answer"] /= n
                cat_data["pass_rate"] = cat_data["passed"] / n
        
        # By difficulty
        scores_by_difficulty = {}
        for r in valid_results:
            if r.difficulty not in scores_by_difficulty:
                scores_by_difficulty[r.difficulty] = {
                    "count": 0, "passed": 0, "overall": 0, "sql": 0, "answer": 0
                }
            scores_by_difficulty[r.difficulty]["count"] += 1
            scores_by_difficulty[r.difficulty]["passed"] += 1 if r.passed else 0
            scores_by_difficulty[r.difficulty]["overall"] += r.overall_score
            scores_by_difficulty[r.difficulty]["sql"] += r.sql_score
            scores_by_difficulty[r.difficulty]["answer"] += r.answer_score
        
        for diff_data in scores_by_difficulty.values():
            n = diff_data["count"]
            if n > 0:
                diff_data["overall"] /= n
                diff_data["sql"] /= n
                diff_data["answer"] /= n
                diff_data["pass_rate"] = diff_data["passed"] / n
        
        return EvalSummary(
            run_id=datetime.now().strftime("%Y%m%d_%H%M%S"),
            timestamp=datetime.now().isoformat(),
            total_cases=len(results),
            passed_cases=len(passed),
            failed_cases=len(failed),
            error_cases=len(errors),
            overall_score=avg_overall,
            sql_score=avg_sql,
            answer_score=avg_answer,
            scores_by_category=scores_by_category,
            scores_by_difficulty=scores_by_difficulty,
            total_time_seconds=total_time,
            avg_latency_ms=avg_latency,
            pass_rate=len(passed) / len(results) if results else 0,
            sql_pass_rate=sum(1 for r in valid_results if r.sql_score >= 0.5) / len(valid_results) if valid_results else 0,
            answer_pass_rate=sum(1 for r in valid_results if r.answer_score >= 0.6) / len(valid_results) if valid_results else 0,
        )


def print_summary(summary: EvalSummary):
    """Print a formatted summary to console."""
    print("\n" + "=" * 70)
    print(f"ANSWER QUALITY EVALUATION REPORT")
    print(f"Run: {summary.run_id} | {summary.timestamp}")
    print("=" * 70)
    
    print(f"\n{'OVERALL RESULTS':^70}")
    print("-" * 70)
    print(f"  Total Cases:    {summary.total_cases}")
    print(f"  Passed:         {summary.passed_cases} ({summary.pass_rate:.1%})")
    print(f"  Failed:         {summary.failed_cases}")
    print(f"  Errors:         {summary.error_cases}")
    
    print(f"\n{'SCORES':^70}")
    print("-" * 70)
    print(f"  Overall Score:  {summary.overall_score:.1%}")
    print(f"  SQL Score:      {summary.sql_score:.1%} (pass rate: {summary.sql_pass_rate:.1%})")
    print(f"  Answer Score:   {summary.answer_score:.1%} (pass rate: {summary.answer_pass_rate:.1%})")
    
    print(f"\n{'BY CATEGORY':^70}")
    print("-" * 70)
    for cat, data in sorted(summary.scores_by_category.items()):
        print(f"  {cat:20} | Overall: {data['overall']:.1%} | SQL: {data['sql']:.1%} | "
              f"Answer: {data['answer']:.1%} | Pass: {data['pass_rate']:.1%} ({data['passed']}/{data['count']})")
    
    print(f"\n{'BY DIFFICULTY':^70}")
    print("-" * 70)
    for diff, data in sorted(summary.scores_by_difficulty.items()):
        print(f"  {diff:20} | Overall: {data['overall']:.1%} | SQL: {data['sql']:.1%} | "
              f"Answer: {data['answer']:.1%} | Pass: {data['pass_rate']:.1%} ({data['passed']}/{data['count']})")
    
    print(f"\n{'TIMING':^70}")
    print("-" * 70)
    print(f"  Total Time:     {summary.total_time_seconds:.1f}s")
    print(f"  Avg Latency:    {summary.avg_latency_ms:.0f}ms")
    
    print("\n" + "=" * 70)


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Run answer quality evaluation against groundtruth"
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Limit number of cases to evaluate"
    )
    parser.add_argument(
        "--category", type=str, default=None,
        help="Filter by category (e.g., Factual, Analytical)"
    )
    parser.add_argument(
        "--difficulty", type=str, default=None,
        help="Filter by difficulty (easy, medium, hard, trap)"
    )
    parser.add_argument(
        "--sql-pattern", type=str, default=None,
        help="Filter by SQL pattern (basic, aggregation, join, etc.)"
    )
    parser.add_argument(
        "--output", type=str, default=None,
        help="Output file for detailed results (JSON)"
    )
    parser.add_argument(
        "--quiet", action="store_true",
        help="Suppress progress output"
    )
    parser.add_argument(
        "--live", action="store_true",
        help="Run against live TTYD (requires infrastructure running)"
    )
    parser.add_argument(
        "--sql-only", action="store_true",
        help="Only evaluate SQL cases (skip clarification/trap cases)"
    )
    args = parser.parse_args()
    
    # Create TTYD runner if live mode
    ttyd_runner = None
    if args.live:
        from .ttyd_runner import TTYDRunner
        ttyd_runner = TTYDRunner()
        await ttyd_runner.initialize()
        print("Running in LIVE mode against actual TTYD infrastructure")
    
    # Create evaluator
    evaluator = AnswerQualityEvaluator(ttyd_runner=ttyd_runner)
    
    # Progress callback
    def progress(current, total, result):
        if not args.quiet:
            status = "✓" if result.passed else "✗"
            err = f" [ERROR: {result.error[:30]}...]" if result.error else ""
            print(f"[{current}/{total}] {status} {result.question_id}: {result.overall_score:.1%}{err}")
    
    try:
        # Run evaluation
        results, summary = await evaluator.evaluate_all(
            category=args.category,
            difficulty=args.difficulty,
            sql_pattern=args.sql_pattern,
            limit=args.limit,
            progress_callback=progress if not args.quiet else None,
            sql_only=args.sql_only,
        )
        
        # Print summary
        print_summary(summary)
        
        # Save detailed results if requested
        if args.output:
            output_data = {
                "summary": asdict(summary),
                "results": [asdict(r) for r in results],
            }
            with open(args.output, "w") as f:
                json.dump(output_data, f, indent=2, default=str)
            print(f"\nDetailed results saved to: {args.output}")
    
    finally:
        if ttyd_runner:
            await ttyd_runner.close()


if __name__ == "__main__":
    asyncio.run(main())
