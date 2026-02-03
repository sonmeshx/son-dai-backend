"""
Performance and cost tracking for TTYD evaluations.

Tracks:
- Latency per test
- Token usage (when available)
- API costs (estimated)
- Test execution time

Usage:
    @pytest.mark.asyncio
    async def test_something(perf_tracker):
        with perf_tracker.track("test_name"):
            result = await some_api_call()
"""
import time
import json
import os
from datetime import datetime
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any
from contextlib import contextmanager
from pathlib import Path


@dataclass
class TestMetrics:
    """Metrics for a single test."""
    test_name: str
    latency_ms: float
    tokens_input: int = 0
    tokens_output: int = 0
    estimated_cost_usd: float = 0.0
    success: bool = True
    error: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class SessionMetrics:
    """Aggregate metrics for a test session."""
    total_tests: int = 0
    passed_tests: int = 0
    failed_tests: int = 0
    total_latency_ms: float = 0.0
    avg_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    min_latency_ms: float = float('inf')
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    tests: List[TestMetrics] = field(default_factory=list)
    
    # Thresholds for warnings
    latency_threshold_ms: float = 5000  # 5 seconds
    cost_threshold_usd: float = 0.10  # $0.10 per test


class PerformanceTracker:
    """
    Track performance metrics across tests.
    
    Example:
        tracker = PerformanceTracker()
        
        with tracker.track("my_test"):
            result = await api_call()
        
        tracker.record_tokens(input=100, output=50)
        tracker.save_report()
    """
    
    # GPT-4 pricing (approximate)
    PRICING = {
        "gpt-4-turbo": {"input": 0.01 / 1000, "output": 0.03 / 1000},
        "gpt-4o": {"input": 0.005 / 1000, "output": 0.015 / 1000},
        "gpt-3.5-turbo": {"input": 0.0005 / 1000, "output": 0.0015 / 1000},
        "text-embedding-3-large": {"input": 0.00013 / 1000, "output": 0},
    }
    
    def __init__(self, model: str = "gpt-4o"):
        self.model = model
        self.session_metrics = SessionMetrics()
        self._current_test: Optional[str] = None
        self._start_time: float = 0.0
        self._reports_dir = Path(__file__).parent / "benchmark_results"
        self._reports_dir.mkdir(exist_ok=True)
    
    @contextmanager
    def track(self, test_name: str):
        """Context manager to track a single test's performance."""
        self._current_test = test_name
        self._start_time = time.time()
        error = None
        success = True
        
        try:
            yield self
        except Exception as e:
            error = str(e)
            success = False
            raise
        finally:
            latency_ms = (time.time() - self._start_time) * 1000
            
            metrics = TestMetrics(
                test_name=test_name,
                latency_ms=latency_ms,
                success=success,
                error=error,
            )
            
            self._record_metrics(metrics)
            self._current_test = None
    
    def record_tokens(self, input_tokens: int = 0, output_tokens: int = 0):
        """Record token usage for the current test."""
        if self.session_metrics.tests:
            current = self.session_metrics.tests[-1]
            current.tokens_input = input_tokens
            current.tokens_output = output_tokens
            current.estimated_cost_usd = self._estimate_cost(input_tokens, output_tokens)
            
            self.session_metrics.total_tokens += input_tokens + output_tokens
            self.session_metrics.total_cost_usd += current.estimated_cost_usd
    
    def _record_metrics(self, metrics: TestMetrics):
        """Record metrics for a test."""
        self.session_metrics.tests.append(metrics)
        self.session_metrics.total_tests += 1
        
        if metrics.success:
            self.session_metrics.passed_tests += 1
        else:
            self.session_metrics.failed_tests += 1
        
        self.session_metrics.total_latency_ms += metrics.latency_ms
        self.session_metrics.max_latency_ms = max(
            self.session_metrics.max_latency_ms, 
            metrics.latency_ms
        )
        self.session_metrics.min_latency_ms = min(
            self.session_metrics.min_latency_ms, 
            metrics.latency_ms
        )
        
        if self.session_metrics.total_tests > 0:
            self.session_metrics.avg_latency_ms = (
                self.session_metrics.total_latency_ms / 
                self.session_metrics.total_tests
            )
    
    def _estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost based on token usage."""
        pricing = self.PRICING.get(self.model, self.PRICING["gpt-4o"])
        return (
            input_tokens * pricing["input"] + 
            output_tokens * pricing["output"]
        )
    
    def get_warnings(self) -> List[str]:
        """Get warnings for tests that exceed thresholds."""
        warnings = []
        
        for test in self.session_metrics.tests:
            if test.latency_ms > self.session_metrics.latency_threshold_ms:
                warnings.append(
                    f"⚠️ {test.test_name}: Latency {test.latency_ms:.0f}ms "
                    f"exceeds {self.session_metrics.latency_threshold_ms}ms threshold"
                )
            
            if test.estimated_cost_usd > self.session_metrics.cost_threshold_usd:
                warnings.append(
                    f"⚠️ {test.test_name}: Cost ${test.estimated_cost_usd:.4f} "
                    f"exceeds ${self.session_metrics.cost_threshold_usd} threshold"
                )
        
        return warnings
    
    def get_summary(self) -> Dict[str, Any]:
        """Get summary of session metrics."""
        return {
            "total_tests": self.session_metrics.total_tests,
            "passed": self.session_metrics.passed_tests,
            "failed": self.session_metrics.failed_tests,
            "pass_rate": (
                self.session_metrics.passed_tests / self.session_metrics.total_tests * 100
                if self.session_metrics.total_tests > 0 else 0
            ),
            "avg_latency_ms": round(self.session_metrics.avg_latency_ms, 2),
            "max_latency_ms": round(self.session_metrics.max_latency_ms, 2),
            "min_latency_ms": round(
                self.session_metrics.min_latency_ms 
                if self.session_metrics.min_latency_ms != float('inf') else 0, 
                2
            ),
            "total_tokens": self.session_metrics.total_tokens,
            "total_cost_usd": round(self.session_metrics.total_cost_usd, 4),
            "warnings": self.get_warnings(),
        }
    
    def save_report(self, filename: Optional[str] = None):
        """Save performance report to file."""
        if filename is None:
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"perf_report_{timestamp}.json"
        
        report_path = self._reports_dir / filename
        
        report = {
            "timestamp": datetime.utcnow().isoformat(),
            "model": self.model,
            "summary": self.get_summary(),
            "tests": [asdict(t) for t in self.session_metrics.tests],
        }
        
        with open(report_path, "w") as f:
            json.dump(report, f, indent=2)
        
        return report_path
    
    def print_summary(self):
        """Print a human-readable summary."""
        summary = self.get_summary()
        
        print("\n" + "=" * 60)
        print("PERFORMANCE SUMMARY")
        print("=" * 60)
        print(f"Tests: {summary['passed']}/{summary['total_tests']} passed ({summary['pass_rate']:.1f}%)")
        print(f"Latency: avg={summary['avg_latency_ms']}ms, max={summary['max_latency_ms']}ms")
        print(f"Tokens: {summary['total_tokens']:,}")
        print(f"Cost: ${summary['total_cost_usd']:.4f}")
        
        if summary['warnings']:
            print("\nWarnings:")
            for warning in summary['warnings']:
                print(f"  {warning}")
        
        print("=" * 60 + "\n")


# Global tracker instance
_tracker: Optional[PerformanceTracker] = None


def get_tracker() -> PerformanceTracker:
    """Get or create the global performance tracker."""
    global _tracker
    if _tracker is None:
        _tracker = PerformanceTracker()
    return _tracker


def reset_tracker():
    """Reset the global tracker."""
    global _tracker
    _tracker = None
