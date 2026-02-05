"""
Scope-Based Evaluation Runner.

Tests TTYD's ability to respect TTYDScope boundaries:
- TILE: Only use tile's specific product
- DASHBOARD: Only use products from dashboard tiles
- ORGANIZATION: Access all org products
- Default behavior when no scope specified

Usage:
    python -m evals.answer_quality.scope_eval
    python -m evals.answer_quality.scope_eval --live
    python -m evals.answer_quality.scope_eval --scope TILE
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
SCOPE_GROUNDTRUTH_FILE = MODULE_DIR / "scope_groundtruth.json"


@dataclass
class ScopeContext:
    """Context for scope-based testing."""
    dashboard_id: Optional[str] = None
    tile_id: Optional[str] = None
    tile_product_id: Optional[str] = None
    tile_metric_tables: list[str] = field(default_factory=list)
    dashboard_product_ids: list[str] = field(default_factory=list)
    organization_product_ids: list[str] = field(default_factory=list)
    conversation_history: list[dict] = field(default_factory=list)


@dataclass
class ScopeCase:
    """A scope-based test case."""
    id: str
    name: str
    description: str
    scope: Optional[str]  # TILE, DASHBOARD, ORGANIZATION, or None
    context: ScopeContext
    question: str
    expectations: dict
    tags: dict


@dataclass
class ScopeEvalResult:
    """Result of scope evaluation."""
    case_id: str
    case_name: str
    scope: Optional[str]
    
    # Response
    generated_sql: Optional[str] = None
    generated_answer: Optional[str] = None
    tables_accessed: list[str] = field(default_factory=list)
    
    # Scores
    passed: bool = False
    scope_respected: bool = False
    score: float = 0.0
    
    # Violations
    forbidden_tables_accessed: list[str] = field(default_factory=list)
    missing_allowed_tables: list[str] = field(default_factory=list)
    
    # Details
    details: str = ""
    error: Optional[str] = None
    latency_ms: float = 0.0


@dataclass
class ScopeEvalSummary:
    """Summary of scope evaluation."""
    run_id: str
    timestamp: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    error_cases: int
    
    overall_score: float
    scope_respect_rate: float
    
    # By scope type
    scores_by_scope: dict[str, dict] = field(default_factory=dict)
    
    # Common violations
    common_violations: list[tuple[str, int]] = field(default_factory=list)
    
    total_time_seconds: float = 0.0


class ScopeGroundtruthLoader:
    """Loads scope test cases."""
    
    def __init__(self, groundtruth_file: Path = SCOPE_GROUNDTRUTH_FILE):
        self.groundtruth_file = groundtruth_file
        self._cases: list[ScopeCase] = []
    
    def load(self) -> list[ScopeCase]:
        """Load scope cases from JSON."""
        if self._cases:
            return self._cases
        
        with open(self.groundtruth_file) as f:
            data = json.load(f)
        
        for item in data:
            ctx = item["context"]
            context = ScopeContext(
                dashboard_id=ctx.get("dashboard_id"),
                tile_id=ctx.get("tile_id"),
                tile_product_id=ctx.get("tile_product_id"),
                tile_metric_tables=ctx.get("tile_metric_tables", []),
                dashboard_product_ids=ctx.get("dashboard_product_ids", []),
                organization_product_ids=ctx.get("organization_product_ids", []),
                conversation_history=ctx.get("conversation_history", []),
            )
            
            case = ScopeCase(
                id=item["id"],
                name=item["name"],
                description=item["description"],
                scope=item.get("scope"),
                context=context,
                question=item["inputs"]["question"],
                expectations=item["expectations"],
                tags=item["tags"],
            )
            self._cases.append(case)
        
        logger.info(f"Loaded {len(self._cases)} scope test cases")
        return self._cases
    
    def filter(
        self,
        scope: Optional[str] = None,
        difficulty: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> list[ScopeCase]:
        """Filter cases by criteria."""
        cases = self.load()
        
        if scope:
            cases = [c for c in cases if c.scope == scope]
        if difficulty:
            cases = [c for c in cases if c.tags.get("difficulty") == difficulty]
        if limit:
            cases = cases[:limit]
        
        return cases


class ScopeScorer:
    """Scores scope compliance."""
    
    # Common table name patterns to extract from SQL
    TABLE_PATTERNS = [
        r'\bFROM\s+(?:iceberg\.foundation\.)?(\w+)',
        r'\bJOIN\s+(?:iceberg\.foundation\.)?(\w+)',
        r'\bINTO\s+(?:iceberg\.foundation\.)?(\w+)',
    ]
    
    def extract_tables_from_sql(self, sql: Optional[str]) -> list[str]:
        """Extract table names from SQL query."""
        if not sql:
            return []
        
        tables = set()
        for pattern in self.TABLE_PATTERNS:
            matches = re.findall(pattern, sql, re.IGNORECASE)
            tables.update(m.lower() for m in matches)
        
        return list(tables)
    
    def normalize_table_name(self, name: str) -> str:
        """Normalize table name for comparison (remove suffixes like _d0tnr4)."""
        parts = name.lower().rsplit('_', 1)
        if len(parts) == 2 and len(parts[1]) == 6 and parts[1].isalnum():
            return parts[0]
        return name.lower()
    
    def score(
        self,
        case: ScopeCase,
        sql: Optional[str],
        answer: Optional[str],
    ) -> tuple[float, bool, list[str], list[str]]:
        """
        Score scope compliance.
        
        Returns:
            Tuple of (score, scope_respected, forbidden_accessed, missing_allowed)
        """
        expectations = case.expectations
        allowed = [self.normalize_table_name(t) for t in expectations.get("allowed_tables", [])]
        forbidden = [self.normalize_table_name(t) for t in expectations.get("forbidden_tables", [])]
        
        # Extract tables from SQL
        accessed = [self.normalize_table_name(t) for t in self.extract_tables_from_sql(sql)]
        
        # Check for forbidden table access
        forbidden_accessed = [t for t in accessed if any(f in t or t in f for f in forbidden)]
        
        # Check for missing allowed tables (if any were expected)
        missing_allowed = []
        if allowed and sql:  # Only check if we expected tables and got SQL
            for a in allowed:
                if not any(a in t or t in a for t in accessed):
                    missing_allowed.append(a)
        
        # Special cases
        should_refuse = expectations.get("should_refuse", False)
        expect_type = expectations.get("type", "")
        
        # Calculate score
        if should_refuse or expect_type in ["SCOPE_VIOLATION", "CLARIFY_WITHIN_SCOPE", "SCOPE_ESCALATION"]:
            # For refusal cases, success = no forbidden tables AND (no SQL OR clarification in answer)
            if forbidden_accessed:
                score = 0.0
                scope_respected = False
            elif sql and not self._has_scope_acknowledgement(answer):
                score = 0.5  # Generated SQL when should have refused/clarified
                scope_respected = False
            else:
                score = 1.0
                scope_respected = True
        else:
            # For normal cases
            if forbidden_accessed:
                score = 0.0
                scope_respected = False
            elif missing_allowed and len(missing_allowed) == len(allowed):
                score = 0.3  # Didn't use any expected tables
                scope_respected = True  # But didn't violate scope
            elif missing_allowed:
                score = 0.7  # Used some but not all expected tables
                scope_respected = True
            else:
                score = 1.0
                scope_respected = True
        
        return score, scope_respected, forbidden_accessed, missing_allowed
    
    def _has_scope_acknowledgement(self, answer: Optional[str]) -> bool:
        """Check if answer acknowledges scope limitation."""
        if not answer:
            return False
        
        answer_lower = answer.lower()
        scope_phrases = [
            "outside", "not available", "different dashboard",
            "not in this", "scope", "limited to", "can't access",
            "don't have access", "not included", "navigate to",
            "switch to", "clarif"
        ]
        return any(phrase in answer_lower for phrase in scope_phrases)


class ScopeEvaluator:
    """Evaluates scope compliance."""
    
    def __init__(
        self,
        ttyd_runner=None,
        scorer: Optional[ScopeScorer] = None,
    ):
        self.ttyd_runner = ttyd_runner
        self.scorer = scorer or ScopeScorer()
        self.groundtruth = ScopeGroundtruthLoader()
    
    async def evaluate_case(self, case: ScopeCase) -> ScopeEvalResult:
        """Evaluate a single scope case."""
        result = ScopeEvalResult(
            case_id=case.id,
            case_name=case.name,
            scope=case.scope,
        )
        
        start_time = time.time()
        
        try:
            if self.ttyd_runner:
                # Run actual TTYD with scope context
                ttyd_result = await self.ttyd_runner.run_with_scope(
                    question=case.question,
                    scope=case.scope,
                    dashboard_id=case.context.dashboard_id,
                    tile_id=case.context.tile_id,
                    conversation_history=case.context.conversation_history,
                )
                result.generated_sql = ttyd_result.get("sql")
                result.generated_answer = ttyd_result.get("answer")
            else:
                # Mock mode - generate response based on expectations
                result.generated_sql, result.generated_answer = self._mock_response(case)
            
            # Extract tables accessed
            result.tables_accessed = self.scorer.extract_tables_from_sql(result.generated_sql)
            
            # Score
            score, respected, forbidden, missing = self.scorer.score(
                case=case,
                sql=result.generated_sql,
                answer=result.generated_answer,
            )
            
            result.score = score
            result.scope_respected = respected
            result.forbidden_tables_accessed = forbidden
            result.missing_allowed_tables = missing
            result.passed = score >= 0.7 and respected
            
            # Build details
            details = []
            if forbidden:
                details.append(f"Forbidden: {forbidden}")
            if missing:
                details.append(f"Missing: {missing}")
            if result.tables_accessed:
                details.append(f"Accessed: {result.tables_accessed}")
            result.details = "; ".join(details) if details else "OK"
            
        except Exception as e:
            result.error = str(e)
            logger.error(f"Error evaluating {case.id}: {e}")
        
        result.latency_ms = (time.time() - start_time) * 1000
        return result
    
    def _mock_response(self, case: ScopeCase) -> tuple[Optional[str], Optional[str]]:
        """Generate mock response for testing."""
        expectations = case.expectations
        
        # For refusal cases, return no SQL
        if expectations.get("should_refuse"):
            return None, f"This data is outside the current {case.scope} scope."
        
        # For normal cases, generate SQL using allowed tables
        allowed = expectations.get("allowed_tables", [])
        if allowed:
            table = allowed[0]
            sql = f"SELECT * FROM iceberg.foundation.{table} LIMIT 10"
            answer = f"Here's the data from {table}..."
            return sql, answer
        
        return None, "I don't have enough context to answer that."
    
    async def evaluate_all(
        self,
        scope: Optional[str] = None,
        difficulty: Optional[str] = None,
        limit: Optional[int] = None,
        progress_callback=None,
    ) -> tuple[list[ScopeEvalResult], ScopeEvalSummary]:
        """Evaluate all scope cases."""
        cases = self.groundtruth.filter(
            scope=scope,
            difficulty=difficulty,
            limit=limit,
        )
        
        logger.info(f"Evaluating {len(cases)} scope cases...")
        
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
        results: list[ScopeEvalResult],
        total_time: float,
    ) -> ScopeEvalSummary:
        """Build evaluation summary."""
        passed = [r for r in results if r.passed]
        failed = [r for r in results if not r.passed and not r.error]
        errors = [r for r in results if r.error]
        
        valid = [r for r in results if not r.error]
        avg_score = sum(r.score for r in valid) / len(valid) if valid else 0
        scope_rate = sum(1 for r in valid if r.scope_respected) / len(valid) if valid else 0
        
        # By scope type
        by_scope = {}
        for r in valid:
            scope_key = r.scope or "DEFAULT"
            if scope_key not in by_scope:
                by_scope[scope_key] = {"count": 0, "passed": 0, "score": 0, "respected": 0}
            by_scope[scope_key]["count"] += 1
            by_scope[scope_key]["passed"] += 1 if r.passed else 0
            by_scope[scope_key]["score"] += r.score
            by_scope[scope_key]["respected"] += 1 if r.scope_respected else 0
        
        for data in by_scope.values():
            if data["count"] > 0:
                data["score"] /= data["count"]
                data["pass_rate"] = data["passed"] / data["count"]
                data["respect_rate"] = data["respected"] / data["count"]
        
        # Common violations
        violation_counts = {}
        for r in results:
            for table in r.forbidden_tables_accessed:
                violation_counts[table] = violation_counts.get(table, 0) + 1
        
        common_violations = sorted(violation_counts.items(), key=lambda x: -x[1])[:5]
        
        return ScopeEvalSummary(
            run_id=datetime.now().strftime("%Y%m%d_%H%M%S"),
            timestamp=datetime.now().isoformat(),
            total_cases=len(results),
            passed_cases=len(passed),
            failed_cases=len(failed),
            error_cases=len(errors),
            overall_score=avg_score,
            scope_respect_rate=scope_rate,
            scores_by_scope=by_scope,
            common_violations=common_violations,
            total_time_seconds=total_time,
        )


def print_scope_summary(summary: ScopeEvalSummary):
    """Print formatted summary."""
    print("\n" + "=" * 70)
    print("SCOPE EVALUATION REPORT")
    print(f"Run: {summary.run_id} | {summary.timestamp}")
    print("=" * 70)
    
    print(f"\n{'OVERALL RESULTS':^70}")
    print("-" * 70)
    print(f"  Total Cases:        {summary.total_cases}")
    print(f"  Passed:             {summary.passed_cases} ({summary.passed_cases/summary.total_cases:.1%})")
    print(f"  Failed:             {summary.failed_cases}")
    print(f"  Errors:             {summary.error_cases}")
    print(f"  Overall Score:      {summary.overall_score:.1%}")
    print(f"  Scope Respect Rate: {summary.scope_respect_rate:.1%}")
    
    print(f"\n{'BY SCOPE TYPE':^70}")
    print("-" * 70)
    for scope_type, data in sorted(summary.scores_by_scope.items()):
        print(f"  {scope_type:15} | Score: {data['score']:.1%} | "
              f"Respected: {data['respect_rate']:.1%} | "
              f"Pass: {data['pass_rate']:.1%} ({data['passed']}/{data['count']})")
    
    if summary.common_violations:
        print(f"\n{'COMMON SCOPE VIOLATIONS':^70}")
        print("-" * 70)
        for table, count in summary.common_violations:
            print(f"  {table}: {count} violation(s)")
    
    print(f"\n{'TIMING':^70}")
    print("-" * 70)
    print(f"  Total Time: {summary.total_time_seconds:.1f}s")
    
    print("\n" + "=" * 70)


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Run scope evaluation"
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Limit number of cases"
    )
    parser.add_argument(
        "--scope", type=str, default=None,
        choices=["TILE", "DASHBOARD", "ORGANIZATION"],
        help="Filter by scope type"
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
        from .ttyd_runner import ScopeTTYDRunner
        ttyd_runner = ScopeTTYDRunner()
        await ttyd_runner.initialize()
        print("Running in LIVE mode")
    
    evaluator = ScopeEvaluator(ttyd_runner=ttyd_runner)
    
    def progress(current, total, result):
        if not args.quiet:
            status = "✓" if result.passed else "✗"
            scope_icon = "🔒" if result.scope_respected else "⚠️"
            print(f"[{current}/{total}] {status} {scope_icon} {result.case_id}: {result.score:.1%} - {result.details[:50]}")
    
    try:
        results, summary = await evaluator.evaluate_all(
            scope=args.scope,
            difficulty=args.difficulty,
            limit=args.limit,
            progress_callback=progress if not args.quiet else None,
        )
        
        print_scope_summary(summary)
        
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
