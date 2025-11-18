#!/usr/bin/env python3
"""
Stress Test for /data/query API Endpoint

This script performs concurrent load testing on the DAI backend query API
to measure performance, identify bottlenecks, and verify system stability
under high load.

Usage:
    # Basic stress test with 100 concurrent requests
    python scripts/stress_test_query_api.py --concurrent 100 --duration 60

    # High load test with metrics
    python scripts/stress_test_query_api.py --concurrent 500 --duration 300 --rps 50

    # Test specific query pattern
    python scripts/stress_test_query_api.py --concurrent 200 --queries-per-worker 50
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List

import httpx

# Configuration
DEFAULT_API_URL = "https://api-uat.dashboards.ai"
ACCESS_TOKEN = "Bearer eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCIsImtpZCI6InJqemNHdWIxODY0cVNFbnhUSnRpTyJ9.eyJpc3MiOiJodHRwczovL21lc2h4LmV1LmF1dGgwLmNvbS8iLCJzdWIiOiJnb29nbGUtb2F1dGgyfDEwNjI4MjU2MDcxOTkwNjM0NjAyMSIsImF1ZCI6WyJodHRwczovL2FwaS11YXQuZGFzaGJvYXJkcy5haSIsImh0dHBzOi8vbWVzaHguZXUuYXV0aDAuY29tL3VzZXJpbmZvIl0sImlhdCI6MTc2MzM4ODA1NSwiZXhwIjoxNzYzNDc0NDU1LCJzY29wZSI6Im9wZW5pZCBwcm9maWxlIGVtYWlsIG9mZmxpbmVfYWNjZXNzIiwiYXpwIjoiVHZRZElxN0dyVGxTTTB1cnBwNkdIc0RkMzhZR09pNUgifQ.usj5ULT1fXu1ZW1yxOwQ3NRgJF-Ggdqs1D39AHiD9HnfcxsZPGxMll-sZsaQHdPmWq5F_QNK6-d97AuGNUqa89V64XhpR6EYpzrFltM_2ztKauHcMv9D318GTBsIfVXH1ATj1zzz9Lg4uQqGUs7djK96gZpBp0YRXrxVlA8G92KB6qVPJgGj6v3mCGQofVh_GYL8GdZKGmJuG0cH9wAywGEw49WWOCamMt-YhpFt7_vFDlRW7EkKDoR3co41z8kZ1B-KQqN1rt21T9p4CZ7OO6tsmujyBreyKBjEw4A5uFx4oxS-puBct4c7OuwheLsQfy31Abyy2TMoCEVWFaw5cA"


class Colors:
    RED = '\033[0;31m'
    GREEN = '\033[0;32m'
    YELLOW = '\033[1;33m'
    BLUE = '\033[0;34m'
    MAGENTA = '\033[0;35m'
    CYAN = '\033[0;36m'
    NC = '\033[0m'


@dataclass
class QueryResult:
    """Result of a single query execution"""
    success: bool
    duration_ms: float
    status_code: int
    error: str = None
    task_id: str = None


@dataclass
class StressTestMetrics:
    """Aggregate metrics from stress test"""
    total_requests: int
    successful_requests: int
    failed_requests: int
    total_duration_seconds: float
    requests_per_second: float

    # Latency metrics (ms)
    min_latency: float
    max_latency: float
    mean_latency: float
    median_latency: float
    p95_latency: float
    p99_latency: float

    # Error breakdown
    errors_by_type: Dict[str, int]


# Sample queries for testing
SAMPLE_QUERIES = [
    "SELECT CAST(SUM(rcs_on_target_count) AS DOUBLE) as value FROM iceberg.foundation.sla_metrics_1c0nai WHERE DATE(flight_date) = DATE '2025-11-17'",
    "SELECT COUNT(*) as value FROM iceberg.foundation.cargo_tonnages_per_process_d0tnr4 WHERE CAST(flight_date AS DATE) >= DATE '2025-11-01'",
    "SELECT AVG(qrt_sum_weight) as value FROM iceberg.foundation.cargo_tonnages_per_process_d0tnr4 WHERE CAST(flight_date AS DATE) BETWEEN DATE '2025-11-01' AND DATE '2025-11-16'",
    "SELECT SUM(total_revenue) as value FROM iceberg.foundation.invoice_revenue_analytics_kaa22u WHERE DATE(date) = DATE '2025-11-16'",
    "SELECT COUNT(DISTINCT product_group) as value FROM iceberg.foundation.cargo_tonnages_per_product_group_sy2y6j",
    "SELECT MAX(qrt_sum_weight) as value FROM iceberg.foundation.cargo_tonnages_per_process_d0tnr4 WHERE CAST(flight_date AS DATE) >= DATE '2025-11-10'",
]


async def execute_single_query(
    client: httpx.AsyncClient,
    query: str,
    api_url: str,
    timeout: float = 30.0
) -> QueryResult:
    """Execute a single query and return result with timing"""

    auth_header = ACCESS_TOKEN if ACCESS_TOKEN.startswith("Bearer ") else f"Bearer {ACCESS_TOKEN}"
    headers = {
        "Authorization": auth_header,
        "Content-Type": "application/json"
    }

    payload = {
        "metric_id": 1,
        "sql_query": query,
        "cached": False
    }

    start_time = time.time()

    try:
        response = await client.post(
            f"{api_url}/data/query",
            json=payload,
            headers=headers,
            timeout=timeout
        )

        duration_ms = (time.time() - start_time) * 1000

        if response.status_code == 200:
            result = response.json()
            return QueryResult(
                success=True,
                duration_ms=duration_ms,
                status_code=200,
                task_id=result.get("task_id")
            )
        else:
            return QueryResult(
                success=False,
                duration_ms=duration_ms,
                status_code=response.status_code,
                error=f"HTTP {response.status_code}"
            )

    except httpx.TimeoutException:
        duration_ms = (time.time() - start_time) * 1000
        return QueryResult(
            success=False,
            duration_ms=duration_ms,
            status_code=0,
            error="Timeout"
        )
    except Exception as e:
        duration_ms = (time.time() - start_time) * 1000
        return QueryResult(
            success=False,
            duration_ms=duration_ms,
            status_code=0,
            error=str(e)
        )


async def worker(
    worker_id: int,
    queries_per_worker: int,
    api_url: str,
    rate_limit: float = None,
    progress_callback=None
) -> List[QueryResult]:
    """Worker that executes multiple queries"""

    results = []

    async with httpx.AsyncClient() as client:
        for i in range(queries_per_worker):
            # Select query in round-robin fashion
            query = SAMPLE_QUERIES[i % len(SAMPLE_QUERIES)]

            # Execute query
            result = await execute_single_query(client, query, api_url)
            results.append(result)

            # Report progress
            if progress_callback:
                progress_callback(worker_id, i + 1, queries_per_worker, result)

            # Rate limiting
            if rate_limit:
                await asyncio.sleep(rate_limit)

    return results


async def run_duration_based_test(
    concurrent_workers: int,
    duration_seconds: int,
    api_url: str,
    target_rps: float = None
) -> List[QueryResult]:
    """Run test for a specific duration with continuous query execution"""

    print(f"\n{Colors.CYAN}Starting duration-based stress test...{Colors.NC}")
    print(f"Duration: {duration_seconds}s, Workers: {concurrent_workers}")
    if target_rps:
        print(f"Target RPS: {target_rps}")

    all_results = []
    start_time = time.time()
    end_time = start_time + duration_seconds

    query_counter = [0]  # Mutable counter

    async def continuous_worker(worker_id: int):
        """Worker that runs continuously until time expires"""
        results = []

        async with httpx.AsyncClient() as client:
            while time.time() < end_time:
                query_idx = query_counter[0] % len(SAMPLE_QUERIES)
                query_counter[0] += 1

                query = SAMPLE_QUERIES[query_idx]
                result = await execute_single_query(client, query, api_url)
                results.append(result)

                # Rate limiting per worker
                if target_rps:
                    delay = concurrent_workers / target_rps
                    await asyncio.sleep(delay)

        return results

    # Start all workers
    tasks = [continuous_worker(i) for i in range(concurrent_workers)]
    worker_results = await asyncio.gather(*tasks)

    # Flatten results
    for results in worker_results:
        all_results.extend(results)

    return all_results


async def run_fixed_query_test(
    concurrent_workers: int,
    queries_per_worker: int,
    api_url: str
) -> List[QueryResult]:
    """Run test with fixed number of queries per worker"""

    total_queries = concurrent_workers * queries_per_worker

    print(f"\n{Colors.CYAN}Starting fixed-query stress test...{Colors.NC}")
    print(f"Workers: {concurrent_workers}, Queries per worker: {queries_per_worker}")
    print(f"Total queries: {total_queries}")

    completed = [0]

    def progress_callback(worker_id, completed_in_worker, total_in_worker, result):
        completed[0] += 1
        if completed[0] % 10 == 0 or completed[0] == total_queries:
            pct = (completed[0] / total_queries) * 100
            status = "✓" if result.success else "✗"
            print(f"  Progress: {completed[0]}/{total_queries} ({pct:.1f}%) {status}", end='\r')

    # Start all workers concurrently
    tasks = [
        worker(i, queries_per_worker, api_url, progress_callback=progress_callback)
        for i in range(concurrent_workers)
    ]

    worker_results = await asyncio.gather(*tasks)

    print()  # New line after progress

    # Flatten results
    all_results = []
    for results in worker_results:
        all_results.extend(results)

    return all_results


def calculate_metrics(results: List[QueryResult], duration_seconds: float) -> StressTestMetrics:
    """Calculate aggregate metrics from test results"""

    total = len(results)
    successful = sum(1 for r in results if r.success)
    failed = total - successful

    latencies = [r.duration_ms for r in results]

    # Error breakdown
    errors = {}
    for r in results:
        if not r.success:
            error_key = r.error or f"HTTP_{r.status_code}"
            errors[error_key] = errors.get(error_key, 0) + 1

    return StressTestMetrics(
        total_requests=total,
        successful_requests=successful,
        failed_requests=failed,
        total_duration_seconds=duration_seconds,
        requests_per_second=total / duration_seconds if duration_seconds > 0 else 0,
        min_latency=min(latencies) if latencies else 0,
        max_latency=max(latencies) if latencies else 0,
        mean_latency=statistics.mean(latencies) if latencies else 0,
        median_latency=statistics.median(latencies) if latencies else 0,
        p95_latency=statistics.quantiles(latencies, n=20)[18] if len(latencies) > 1 else 0,
        p99_latency=statistics.quantiles(latencies, n=100)[98] if len(latencies) > 1 else 0,
        errors_by_type=errors
    )


def print_metrics(metrics: StressTestMetrics):
    """Print formatted metrics report"""

    success_rate = (metrics.successful_requests / metrics.total_requests * 100) if metrics.total_requests > 0 else 0

    print(f"\n{'=' * 80}")
    print(f"{Colors.GREEN}STRESS TEST RESULTS{Colors.NC}")
    print('=' * 80)

    print(f"\n{Colors.CYAN}📊 Request Statistics:{Colors.NC}")
    print(f"   Total Requests:      {metrics.total_requests:,}")
    print(f"   Successful:          {metrics.successful_requests:,} ({Colors.GREEN}{success_rate:.1f}%{Colors.NC})")
    print(f"   Failed:              {metrics.failed_requests:,} ({Colors.RED}{100-success_rate:.1f}%{Colors.NC})")
    print(f"   Duration:            {metrics.total_duration_seconds:.2f}s")
    print(f"   Throughput:          {Colors.YELLOW}{metrics.requests_per_second:.2f} req/s{Colors.NC}")

    print(f"\n{Colors.CYAN}⏱️  Latency (ms):{Colors.NC}")
    print(f"   Min:                 {metrics.min_latency:.2f}ms")
    print(f"   Max:                 {metrics.max_latency:.2f}ms")
    print(f"   Mean:                {metrics.mean_latency:.2f}ms")
    print(f"   Median:              {metrics.median_latency:.2f}ms")
    print(f"   P95:                 {Colors.YELLOW}{metrics.p95_latency:.2f}ms{Colors.NC}")
    print(f"   P99:                 {Colors.YELLOW}{metrics.p99_latency:.2f}ms{Colors.NC}")

    if metrics.errors_by_type:
        print(f"\n{Colors.CYAN}❌ Errors:{Colors.NC}")
        for error_type, count in sorted(metrics.errors_by_type.items(), key=lambda x: x[1], reverse=True):
            print(f"   {error_type}: {count}")

    print(f"\n{'=' * 80}\n")


async def main():
    parser = argparse.ArgumentParser(
        description="Stress test for /data/query API endpoint"
    )

    # Test mode
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--duration",
        type=int,
        help="Run test for specified duration in seconds"
    )
    mode_group.add_argument(
        "--queries-per-worker",
        type=int,
        help="Run fixed number of queries per worker"
    )

    # Common parameters
    parser.add_argument(
        "--concurrent",
        type=int,
        default=10,
        help="Number of concurrent workers (default: 10)"
    )
    parser.add_argument(
        "--rps",
        type=float,
        help="Target requests per second (only for duration mode)"
    )
    parser.add_argument(
        "--api-url",
        default=DEFAULT_API_URL,
        help=f"API URL (default: {DEFAULT_API_URL})"
    )

    args = parser.parse_args()

    if not ACCESS_TOKEN:
        print(f"{Colors.RED}ERROR: ACCESS_TOKEN not set{Colors.NC}")
        sys.exit(1)

    print(f"\n{Colors.MAGENTA}{'=' * 80}{Colors.NC}")
    print(f"{Colors.MAGENTA}DAI Backend /data/query Stress Test{Colors.NC}")
    print(f"{Colors.MAGENTA}{'=' * 80}{Colors.NC}")
    print(f"\nAPI URL: {args.api_url}")
    print(f"Concurrent Workers: {args.concurrent}")

    # Run test
    start_time = time.time()

    if args.duration:
        results = await run_duration_based_test(
            args.concurrent,
            args.duration,
            args.api_url,
            args.rps
        )
    else:
        results = await run_fixed_query_test(
            args.concurrent,
            args.queries_per_worker,
            args.api_url
        )

    duration = time.time() - start_time

    # Calculate and print metrics
    metrics = calculate_metrics(results, duration)
    print_metrics(metrics)

    # Exit with error code if too many failures
    if metrics.successful_requests / metrics.total_requests < 0.95:
        print(f"{Colors.RED}⚠️  Warning: Success rate below 95%{Colors.NC}")
        sys.exit(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(f"\n{Colors.YELLOW}Test interrupted by user{Colors.NC}")
        sys.exit(1)
