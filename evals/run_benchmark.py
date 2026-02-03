"""
Benchmark runner for TTYD evaluation tests.

Tracks pass rates over time and compares with previous runs.
Similar to v1-spike's run_benchmark.py.
"""
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BENCHMARK_DIR = Path(__file__).parent / "benchmark_results"
HISTORY_FILE = BENCHMARK_DIR / "history.json"

# Category mapping from test file to human-readable category
CATEGORY_MAP = {
    "test_intent_classifier_live": "intent_classifier",
    "test_schema_retriever_live": "schema_retriever",
    "test_sql_generation_live": "sql_generation",
    "test_sql_validation_live": "sql_validation",
    "test_capabilities_live": "capabilities",
    "test_integration_live": "integration",
    "test_context_live": "context",
    "test_conversation_live": "conversation",
    "test_orchestrator_live": "orchestrator",
    "test_streaming_live": "streaming",
    "test_context_aware_live": "context_aware",
}


def load_history() -> List[Dict]:
    """Load benchmark history."""
    if not HISTORY_FILE.exists():
        return []
    
    with open(HISTORY_FILE, "r") as f:
        return json.load(f)


def save_history(history: List[Dict]):
    """Save benchmark history."""
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)
    with open(HISTORY_FILE, "w") as f:
        json.dump(history, f, indent=2)


def parse_test_results(output: str) -> Dict[str, Any]:
    """Parse pytest output to extract test results by category."""
    by_category: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "passed": 0, "failed": 0})
    failures: List[Dict[str, str]] = []
    
    # Parse individual test results
    # Format: evals/test_file.py::TestClass::test_method PASSED/FAILED
    test_pattern = re.compile(r'evals/(test_\w+)\.py::(\w+)::(\w+)\s+(PASSED|FAILED|SKIPPED)')
    
    for match in test_pattern.finditer(output):
        test_file = match.group(1)
        test_class = match.group(2)
        test_method = match.group(3)
        status = match.group(4)
        
        # Get category from file name
        category = CATEGORY_MAP.get(test_file, test_file)
        
        by_category[category]["total"] += 1
        if status == "PASSED":
            by_category[category]["passed"] += 1
        elif status == "FAILED":
            by_category[category]["failed"] += 1
            failures.append({
                "test": f"{test_file}::{test_class}::{test_method}",
                "category": category,
            })
    
    # Calculate pass rates per category
    for category in by_category:
        total = by_category[category]["total"]
        passed = by_category[category]["passed"]
        by_category[category]["pass_rate"] = passed / total if total > 0 else 0.0
    
    # Parse summary line for totals (more reliable)
    total = 0
    passed = 0
    failed = 0
    skipped = 0
    
    # Look for pytest summary line like "245 passed, 3 failed, 10 skipped"
    summary_pattern = re.compile(r'(\d+)\s+(passed|failed|skipped)')
    for match in summary_pattern.finditer(output):
        count = int(match.group(1))
        status = match.group(2)
        if status == "passed":
            passed = count
        elif status == "failed":
            failed = count
        elif status == "skipped":
            skipped = count
    
    total = passed + failed + skipped
    
    # Extract error details for failures
    for failure in failures:
        # Try to find error message for this test
        test_name = failure["test"]
        error_pattern = re.compile(rf'{re.escape(test_name)}.*?(?:AssertionError|Error):\s*(.+?)(?:\n|$)', re.DOTALL)
        error_match = error_pattern.search(output)
        if error_match:
            failure["error"] = error_match.group(1).strip()[:200]
        else:
            failure["error"] = "Unknown error"
    
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": passed / (total - skipped) if (total - skipped) > 0 else 0.0,
        "by_category": dict(by_category),
        "failures": failures,
        "output": output,
    }


def run_pytest() -> Dict[str, Any]:
    """Run pytest and collect results."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "evals/", "-v", "--tb=short"],
        capture_output=True,
        text=True,
    )
    
    # Parse output with category breakdown
    output = result.stdout + result.stderr
    return parse_test_results(output)


def run_benchmark():
    """Run benchmark and save results."""
    print("Running TTYD evaluation benchmark...")
    print("=" * 60)
    
    results = run_pytest()
    
    run_id = datetime.utcnow().isoformat()
    run_data = {
        "run_id": run_id,
        "timestamp": run_id,
        **results,
    }
    
    # Save detailed output
    output_file = BENCHMARK_DIR / f"run_{run_id.replace(':', '-').split('.')[0]}.txt"
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w") as f:
        f.write(run_data["output"])
    
    # Load and update history
    history = load_history()
    # Don't save full output in history (too large)
    history_entry = {k: v for k, v in run_data.items() if k != "output"}
    history.append(history_entry)
    
    # Keep last 50 runs
    history = history[-50:]
    save_history(history)
    
    # Print summary
    print(f"\nBenchmark Results:")
    print(f"  Total Tests: {results['total']}")
    print(f"  Passed: {results['passed']}")
    print(f"  Failed: {results['failed']}")
    print(f"  Skipped: {results.get('skipped', 0)}")
    print(f"  Pass Rate: {results['pass_rate']:.1%}")
    
    # Print per-category breakdown
    if results.get('by_category'):
        print(f"\nBy Category:")
        for category, stats in sorted(results['by_category'].items()):
            status = "✅" if stats['pass_rate'] >= 0.9 else "⚠️" if stats['pass_rate'] >= 0.7 else "❌"
            print(f"  {status} {category}: {stats['passed']}/{stats['total']} ({stats['pass_rate']:.0%})")
    
    if results['failures']:
        print(f"\nFailures ({len(results['failures'])}):")
        for failure in results['failures'][:10]:  # Show first 10
            print(f"  - {failure['test']}: {failure.get('error', 'Unknown')[:80]}")
    
    print(f"\nDetailed output saved to: {output_file}")
    print(f"History saved to: {HISTORY_FILE}")
    
    return run_data


def compare_with_previous():
    """Compare current run with previous run."""
    history = load_history()
    
    if len(history) < 2:
        print("Need at least 2 runs to compare")
        return
    
    current = history[-1]
    previous = history[-2]
    
    print("Comparison with Previous Run:")
    print("=" * 60)
    print(f"Current Run:  {current['run_id']}")
    print(f"Previous Run: {previous['run_id']}")
    print()
    
    # Compare pass rates
    current_rate = current['pass_rate']
    previous_rate = previous['pass_rate']
    change = current_rate - previous_rate
    
    print(f"Pass Rate: {current_rate:.1%} (was {previous_rate:.1%}, change: {change:+.1%})")
    
    # Compare test counts
    current_total = current['total']
    previous_total = previous['total']
    total_change = current_total - previous_total
    
    print(f"Total Tests: {current_total} (was {previous_total}, change: {total_change:+d})")
    
    # New failures
    current_failures = {f['test'] for f in current.get('failures', [])}
    previous_failures = {f['test'] for f in previous.get('failures', [])}
    
    new_failures = current_failures - previous_failures
    fixed_tests = previous_failures - current_failures
    
    if new_failures:
        print(f"\nNew Failures ({len(new_failures)}):")
        for test in list(new_failures)[:10]:
            print(f"  - {test}")
    
    if fixed_tests:
        print(f"\nFixed Tests ({len(fixed_tests)}):")
        for test in list(fixed_tests)[:10]:
            print(f"  - {test}")


def show_history():
    """Show benchmark history."""
    history = load_history()
    
    if not history:
        print("No benchmark history found")
        return
    
    print("Benchmark History (Last 10 Runs):")
    print("=" * 60)
    
    for run in history[-10:]:
        run_id = run['run_id'].split('T')[0]  # Just date
        print(f"{run_id}: {run['passed']}/{run['total']} passed ({run['pass_rate']:.1%})")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Run TTYD evaluation benchmark")
    parser.add_argument("--compare", action="store_true", help="Compare with previous run")
    parser.add_argument("--history", action="store_true", help="Show history")
    
    args = parser.parse_args()
    
    if args.history:
        show_history()
    elif args.compare:
        run_benchmark()
        compare_with_previous()
    else:
        run_benchmark()
