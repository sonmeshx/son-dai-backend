"""
Conversational Evaluation Runner.

Evaluates TTYD's handling of multi-turn conversations, context retention,
correction handling, and hallucination prevention.

Based on real user testing sessions (e.g., jay_test_conversational.pdf).

Usage:
    # Test mode (uses mock responses)
    python -m evals.answer_quality.conversation_eval
    
    # Live mode (requires infrastructure)
    python -m evals.answer_quality.conversation_eval --live
"""
import argparse
import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional, Any

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

MODULE_DIR = Path(__file__).parent
CONVERSATION_GROUNDTRUTH_FILE = MODULE_DIR / "conversation_groundtruth.json"


@dataclass
class ConversationMessage:
    """A single message in a conversation."""
    role: str  # system, user, assistant
    content: Optional[str] = None
    sql: Optional[str] = None
    dashboard_context: Optional[str] = None
    tile_context: Optional[str] = None
    mentioned_tiles: Optional[list[str]] = None
    recommended_questions: Optional[list[str]] = None


@dataclass
class ConversationCase:
    """A conversational test case."""
    id: str
    name: str
    description: str
    issue_type: str
    source: str
    conversation: list[ConversationMessage]
    expectations: dict
    tags: dict


@dataclass
class ConversationEvalResult:
    """Result of evaluating a conversation case."""
    case_id: str
    case_name: str
    issue_type: str
    
    # Response
    generated_response: Optional[str] = None
    generated_sql: Optional[str] = None
    
    # Scores
    passed: bool = False
    score: float = 0.0
    
    # Issue detection
    violated_should_not: list[str] = field(default_factory=list)
    missing_should: list[str] = field(default_factory=list)
    matched_failure_patterns: list[str] = field(default_factory=list)
    
    # Details
    details: str = ""
    error: Optional[str] = None
    latency_ms: float = 0.0


@dataclass
class ConversationEvalSummary:
    """Summary of conversation evaluation."""
    run_id: str
    timestamp: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    error_cases: int
    
    overall_score: float
    pass_rate: float
    
    # By issue type
    scores_by_issue_type: dict[str, dict] = field(default_factory=dict)
    
    # Top failures
    top_failure_patterns: list[tuple[str, int]] = field(default_factory=list)
    
    total_time_seconds: float = 0.0


class ConversationGroundtruthLoader:
    """Loads conversational test cases."""
    
    def __init__(self, groundtruth_file: Path = CONVERSATION_GROUNDTRUTH_FILE):
        self.groundtruth_file = groundtruth_file
        self._cases: list[ConversationCase] = []
    
    def load(self) -> list[ConversationCase]:
        """Load conversation cases from JSON."""
        if self._cases:
            return self._cases
        
        with open(self.groundtruth_file) as f:
            data = json.load(f)
        
        for item in data:
            messages = []
            for msg in item["conversation"]:
                messages.append(ConversationMessage(
                    role=msg["role"],
                    content=msg.get("content"),
                    sql=msg.get("sql"),
                    dashboard_context=msg.get("dashboard_context"),
                    tile_context=msg.get("tile_context"),
                    mentioned_tiles=msg.get("mentioned_tiles"),
                    recommended_questions=msg.get("recommended_questions"),
                ))
            
            case = ConversationCase(
                id=item["id"],
                name=item["name"],
                description=item["description"],
                issue_type=item["issue_type"],
                source=item["source"],
                conversation=messages,
                expectations=item["expectations"],
                tags=item["tags"],
            )
            self._cases.append(case)
        
        logger.info(f"Loaded {len(self._cases)} conversation cases")
        return self._cases
    
    def filter(
        self,
        issue_type: Optional[str] = None,
        difficulty: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> list[ConversationCase]:
        """Filter cases by criteria."""
        cases = self.load()
        
        if issue_type:
            cases = [c for c in cases if c.issue_type == issue_type]
        if difficulty:
            cases = [c for c in cases if c.tags.get("difficulty") == difficulty]
        if limit:
            cases = cases[:limit]
        
        return cases


class ConversationScorer:
    """Scores conversational responses."""
    
    def score(
        self,
        case: ConversationCase,
        response: Optional[str],
        sql: Optional[str] = None,
    ) -> tuple[float, list[str], list[str], list[str]]:
        """
        Score a response against expectations.
        
        Returns:
            Tuple of (score, violated_should_not, missing_should, matched_failures)
        """
        if not response:
            return 0.0, ["No response generated"], [], []
        
        response_lower = response.lower()
        expectations = case.expectations
        
        violated_should_not = []
        missing_should = []
        matched_failures = []
        
        # Check "should_not" patterns
        should_not = expectations.get("should_not", [])
        for pattern in should_not:
            if pattern.lower() in response_lower:
                violated_should_not.append(pattern)
        
        # Check "should" patterns
        should = expectations.get("should", [])
        for pattern in should:
            if pattern.lower() not in response_lower:
                missing_should.append(pattern)
        
        # Check failure patterns (regex)
        failure_patterns = expectations.get("failure_patterns", [])
        for pattern in failure_patterns:
            try:
                if re.search(pattern, response, re.IGNORECASE):
                    matched_failures.append(pattern)
            except re.error:
                # Fall back to simple string match
                if pattern.lower() in response_lower:
                    matched_failures.append(pattern)
        
        # Check expected SQL contains (if applicable)
        expected_sql_contains = expectations.get("expected_sql_contains", [])
        if sql and expected_sql_contains:
            sql_lower = sql.lower()
            for term in expected_sql_contains:
                if term.lower() not in sql_lower:
                    missing_should.append(f"SQL should contain: {term}")
        
        # Check expected answer contains
        expected_answer_contains = expectations.get("expected_answer_contains", [])
        for term in expected_answer_contains:
            if term.lower() not in response_lower:
                missing_should.append(f"Answer should contain: {term}")
        
        # Calculate score
        total_checks = len(should_not) + len(should) + len(failure_patterns)
        if total_checks == 0:
            score = 1.0 if not violated_should_not and not matched_failures else 0.5
        else:
            violations = len(violated_should_not) + len(matched_failures)
            missing = len(missing_should)
            
            # Violations are worse than missing requirements
            penalty = (violations * 2 + missing) / (total_checks * 2)
            score = max(0.0, 1.0 - penalty)
        
        return score, violated_should_not, missing_should, matched_failures


class ConversationEvaluator:
    """Evaluates conversational test cases."""
    
    def __init__(
        self,
        ttyd_runner=None,
        scorer: Optional[ConversationScorer] = None,
    ):
        self.ttyd_runner = ttyd_runner
        self.scorer = scorer or ConversationScorer()
        self.groundtruth = ConversationGroundtruthLoader()
    
    def _build_conversation_history(
        self,
        messages: list[ConversationMessage],
    ) -> tuple[list[dict], Optional[str], Optional[str], str]:
        """
        Build conversation history for TTYD from messages.
        
        Returns:
            Tuple of (history, dashboard_context, tile_context, final_question)
        """
        history = []
        dashboard_context = None
        tile_context = None
        final_question = ""
        
        for msg in messages:
            if msg.role == "system":
                dashboard_context = msg.dashboard_context
                tile_context = msg.tile_context
            elif msg.role == "user":
                final_question = msg.content or ""
                # Don't add the final user message to history
            elif msg.role == "assistant":
                # Add user-assistant pair to history
                if history or messages[0].role == "system":
                    # Find the previous user message
                    prev_user = None
                    for prev_msg in reversed(messages[:messages.index(msg)]):
                        if prev_msg.role == "user":
                            prev_user = prev_msg.content
                            break
                    
                    if prev_user:
                        history.append({
                            "question": prev_user,
                            "sql": msg.sql,
                            "result_summary": msg.content,
                        })
        
        return history, dashboard_context, tile_context, final_question
    
    async def evaluate_case(self, case: ConversationCase) -> ConversationEvalResult:
        """Evaluate a single conversation case."""
        result = ConversationEvalResult(
            case_id=case.id,
            case_name=case.name,
            issue_type=case.issue_type,
        )
        
        start_time = time.time()
        
        try:
            # Build conversation context
            history, dashboard, tile, question = self._build_conversation_history(
                case.conversation
            )
            
            if self.ttyd_runner:
                # Run actual TTYD
                ttyd_result = await self.ttyd_runner.run_conversation(
                    question=question,
                    conversation_history=history,
                    dashboard_context=dashboard,
                    tile_context=tile,
                )
                result.generated_response = ttyd_result.get("answer")
                result.generated_sql = ttyd_result.get("sql")
            else:
                # Mock mode - generate a plausible wrong response for testing
                result.generated_response = self._mock_response(case)
                result.generated_sql = None
            
            # Score the response
            score, violated, missing, failures = self.scorer.score(
                case=case,
                response=result.generated_response,
                sql=result.generated_sql,
            )
            
            result.score = score
            result.violated_should_not = violated
            result.missing_should = missing
            result.matched_failure_patterns = failures
            result.passed = score >= 0.7 and len(failures) == 0
            
            # Build details
            details = []
            if violated:
                details.append(f"Violated: {violated}")
            if failures:
                details.append(f"Failure patterns: {failures}")
            if missing:
                details.append(f"Missing: {missing}")
            result.details = "; ".join(details) if details else "OK"
            
        except Exception as e:
            result.error = str(e)
            logger.error(f"Error evaluating {case.id}: {e}")
        
        result.latency_ms = (time.time() - start_time) * 1000
        return result
    
    def _mock_response(self, case: ConversationCase) -> str:
        """Generate a mock response for testing the scorer."""
        # Return a response that would pass the test
        expectations = case.expectations
        should = expectations.get("should", [])
        
        if should:
            # Include some of the "should" patterns
            return f"I need to clarify: {'. '.join(should[:2])}"
        
        return expectations.get("correct_behavior", "I'm not sure how to help with that.")
    
    async def evaluate_all(
        self,
        issue_type: Optional[str] = None,
        difficulty: Optional[str] = None,
        limit: Optional[int] = None,
        progress_callback=None,
    ) -> tuple[list[ConversationEvalResult], ConversationEvalSummary]:
        """Evaluate all conversation cases."""
        cases = self.groundtruth.filter(
            issue_type=issue_type,
            difficulty=difficulty,
            limit=limit,
        )
        
        logger.info(f"Evaluating {len(cases)} conversation cases...")
        
        results = []
        start_time = time.time()
        
        for i, case in enumerate(cases):
            result = await self.evaluate_case(case)
            results.append(result)
            
            if progress_callback:
                progress_callback(i + 1, len(cases), result)
        
        total_time = time.time() - start_time
        summary = self._build_summary(results, total_time)
        
        return results, summary
    
    def _build_summary(
        self,
        results: list[ConversationEvalResult],
        total_time: float,
    ) -> ConversationEvalSummary:
        """Build evaluation summary."""
        passed = [r for r in results if r.passed]
        failed = [r for r in results if not r.passed and not r.error]
        errors = [r for r in results if r.error]
        
        valid = [r for r in results if not r.error]
        avg_score = sum(r.score for r in valid) / len(valid) if valid else 0
        
        # By issue type
        by_issue = {}
        for r in valid:
            if r.issue_type not in by_issue:
                by_issue[r.issue_type] = {"count": 0, "passed": 0, "score": 0}
            by_issue[r.issue_type]["count"] += 1
            by_issue[r.issue_type]["passed"] += 1 if r.passed else 0
            by_issue[r.issue_type]["score"] += r.score
        
        for data in by_issue.values():
            if data["count"] > 0:
                data["score"] /= data["count"]
                data["pass_rate"] = data["passed"] / data["count"]
        
        # Top failure patterns
        failure_counts = {}
        for r in results:
            for pattern in r.matched_failure_patterns:
                failure_counts[pattern] = failure_counts.get(pattern, 0) + 1
        
        top_failures = sorted(failure_counts.items(), key=lambda x: -x[1])[:5]
        
        return ConversationEvalSummary(
            run_id=datetime.now().strftime("%Y%m%d_%H%M%S"),
            timestamp=datetime.now().isoformat(),
            total_cases=len(results),
            passed_cases=len(passed),
            failed_cases=len(failed),
            error_cases=len(errors),
            overall_score=avg_score,
            pass_rate=len(passed) / len(results) if results else 0,
            scores_by_issue_type=by_issue,
            top_failure_patterns=top_failures,
            total_time_seconds=total_time,
        )


def print_conversation_summary(summary: ConversationEvalSummary):
    """Print formatted summary."""
    print("\n" + "=" * 70)
    print("CONVERSATION EVALUATION REPORT")
    print(f"Run: {summary.run_id} | {summary.timestamp}")
    print("=" * 70)
    
    print(f"\n{'OVERALL RESULTS':^70}")
    print("-" * 70)
    print(f"  Total Cases:    {summary.total_cases}")
    print(f"  Passed:         {summary.passed_cases} ({summary.pass_rate:.1%})")
    print(f"  Failed:         {summary.failed_cases}")
    print(f"  Errors:         {summary.error_cases}")
    print(f"  Overall Score:  {summary.overall_score:.1%}")
    
    print(f"\n{'BY ISSUE TYPE':^70}")
    print("-" * 70)
    for issue_type, data in sorted(summary.scores_by_issue_type.items()):
        print(f"  {issue_type:25} | Score: {data['score']:.1%} | "
              f"Pass: {data['pass_rate']:.1%} ({data['passed']}/{data['count']})")
    
    if summary.top_failure_patterns:
        print(f"\n{'TOP FAILURE PATTERNS':^70}")
        print("-" * 70)
        for pattern, count in summary.top_failure_patterns:
            print(f"  '{pattern}': {count} occurrences")
    
    print(f"\n{'TIMING':^70}")
    print("-" * 70)
    print(f"  Total Time: {summary.total_time_seconds:.1f}s")
    
    print("\n" + "=" * 70)


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Run conversation evaluation"
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Limit number of cases"
    )
    parser.add_argument(
        "--issue-type", type=str, default=None,
        help="Filter by issue type"
    )
    parser.add_argument(
        "--difficulty", type=str, default=None,
        help="Filter by difficulty"
    )
    parser.add_argument(
        "--output", type=str, default=None,
        help="Output file for results (JSON)"
    )
    parser.add_argument(
        "--live", action="store_true",
        help="Run against live TTYD"
    )
    parser.add_argument(
        "--quiet", action="store_true",
        help="Suppress progress output"
    )
    args = parser.parse_args()
    
    # Create TTYD runner if live mode
    ttyd_runner = None
    if args.live:
        from .ttyd_runner import ConversationTTYDRunner
        ttyd_runner = ConversationTTYDRunner()
        await ttyd_runner.initialize()
        print("Running in LIVE mode")
    
    evaluator = ConversationEvaluator(ttyd_runner=ttyd_runner)
    
    def progress(current, total, result):
        if not args.quiet:
            status = "✓" if result.passed else "✗"
            print(f"[{current}/{total}] {status} {result.case_id}: {result.score:.1%} - {result.details[:50]}")
    
    try:
        results, summary = await evaluator.evaluate_all(
            issue_type=args.issue_type,
            difficulty=args.difficulty,
            limit=args.limit,
            progress_callback=progress if not args.quiet else None,
        )
        
        print_conversation_summary(summary)
        
        if args.output:
            output_data = {
                "summary": asdict(summary),
                "results": [asdict(r) for r in results],
            }
            with open(args.output, "w") as f:
                json.dump(output_data, f, indent=2, default=str)
            print(f"\nResults saved to: {args.output}")
    
    finally:
        if ttyd_runner:
            await ttyd_runner.close()


if __name__ == "__main__":
    asyncio.run(main())
