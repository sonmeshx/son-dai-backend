"""
TTYD Evaluation Chainlit UI.

A conversational interface for running and debugging TTYD evaluations.

Usage:
    cd evals/ui && chainlit run app.py --port 8000
    
Or from project root:
    CHAINLIT_CONFIG_DIR=evals/ui/.chainlit chainlit run evals/ui/app.py --port 8000
"""
import asyncio
import json
import os
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import chainlit as cl

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Paths
EVALS_DIR = PROJECT_ROOT / "evals"
COMPONENT_EVALS_DIR = EVALS_DIR / "component_evals"
ANSWER_QUALITY_DIR = EVALS_DIR / "answer_quality"
MOCK_FOUNDATION_LOG = Path("/tmp/mock_foundation.log")
EVAL_RESULTS_FILE = Path("/tmp/eval_results.json")

# Infrastructure services
SERVICES = {
    "mock_foundation": {
        "name": "Mock Foundation",
        "url": "http://localhost:8222/healthz",
        "log": MOCK_FOUNDATION_LOG,
    },
    "nats": {
        "name": "NATS",
        "host": "localhost",
        "port": 4222,
    },
    "trino": {
        "name": "Trino",
        "url": "http://localhost:8080/v1/info",
    },
    "qdrant": {
        "name": "Qdrant",
        "url": "http://localhost:6333/collections",
    },
    "postgres": {
        "name": "PostgreSQL",
        "host": "localhost",
        "port": 5432,
    },
}


# =============================================================================
# Infrastructure Utilities
# =============================================================================


async def check_http_service(url: str, timeout: float = 2.0) -> bool:
    """Check if an HTTP service is responding."""
    try:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                return resp.status in (200, 204)
    except Exception:
        return False


def check_tcp_port(host: str, port: int, timeout: float = 1.0) -> bool:
    """Check if a TCP port is open."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        result = sock.connect_ex((host, port))
        sock.close()
        return result == 0
    except Exception:
        return False


async def check_all_services() -> dict[str, bool]:
    """Check status of all infrastructure services."""
    status = {}
    
    for key, info in SERVICES.items():
        if "url" in info:
            status[key] = await check_http_service(info["url"])
        elif "port" in info:
            status[key] = check_tcp_port(info.get("host", "localhost"), info["port"])
        else:
            status[key] = False
    
    return status


def format_infra_status(status: dict[str, bool]) -> str:
    """Format infrastructure status as markdown table."""
    up_count = sum(status.values())
    total_count = len(status)
    all_up = all(status.values())
    
    if all_up:
        header = "# 🔌 Infrastructure Status\n\n**🟢 All Systems Operational**"
    elif up_count > 0:
        header = f"# 🔌 Infrastructure Status\n\n**🟡 {up_count}/{total_count} Services Running**"
    else:
        header = "# 🔌 Infrastructure Status\n\n**🔴 All Services Offline**"
    
    lines = [header, "\n---\n"]
    lines.append("| Service | Status | Endpoint |")
    lines.append("|---------|--------|----------|")
    
    for key, info in SERVICES.items():
        is_up = status.get(key, False)
        status_text = "🟢 Online" if is_up else "🔴 Offline"
        name = info["name"]
        
        if "url" in info:
            endpoint = f"`{info['url']}`"
        elif "port" in info:
            endpoint = f"`{info.get('host', 'localhost')}:{info['port']}`"
        else:
            endpoint = "N/A"
        
        lines.append(f"| {name} | {status_text} | {endpoint} |")
    
    return "\n".join(lines)


async def update_status_panel(activity: str = None, running: str = None):
    """Update the right-side status panel with current activity."""
    status = cl.user_session.get("infra_status", {})
    activity_log = cl.user_session.get("activity_log", [])
    
    # Add new activity if provided
    if activity:
        timestamp = datetime.now().strftime("%H:%M:%S")
        activity_log.insert(0, f"{timestamp} {activity}")
        activity_log = activity_log[:10]  # Keep last 10
        cl.user_session.set("activity_log", activity_log)
    
    # Create updated task list
    task_list = cl.TaskList()
    task_list.name = "Status"
    
    # Infrastructure status
    for key, is_up in status.items():
        service_name = SERVICES[key]["name"]
        task_status = cl.TaskStatus.DONE if is_up else cl.TaskStatus.FAILED
        task_list.tasks.append(cl.Task(title=service_name, status=task_status))
    
    # Add running task if any
    if running:
        task_list.tasks.append(cl.Task(title=running, status=cl.TaskStatus.RUNNING))
    
    await task_list.send()


# =============================================================================
# Test Runners
# =============================================================================


async def run_command_with_streaming(
    cmd: list[str],
    step: cl.Step,
    cwd: Optional[Path] = None,
) -> tuple[int, list[str]]:
    """Run a command and stream output to a Chainlit step."""
    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=cwd or PROJECT_ROOT,
    )
    
    output_lines = []
    while True:
        line = await process.stdout.readline()
        if not line:
            break
        decoded = line.decode().rstrip()
        output_lines.append(decoded)
        
        # Color-code test results
        if "PASSED" in decoded:
            await step.stream_token(f"✅ {decoded}\n")
        elif "FAILED" in decoded:
            await step.stream_token(f"❌ {decoded}\n")
        elif "SKIPPED" in decoded:
            await step.stream_token(f"⏭️ {decoded}\n")
        elif "ERROR" in decoded:
            await step.stream_token(f"💥 {decoded}\n")
        elif decoded.startswith("===") or decoded.startswith("---"):
            await step.stream_token(f"\n**{decoded}**\n")
        else:
            await step.stream_token(decoded + "\n")
    
    await process.wait()
    return process.returncode, output_lines


def parse_pytest_summary(lines: list[str]) -> dict:
    """Parse pytest output to extract summary statistics."""
    stats = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0, "total": 0}
    
    for line in lines:
        # Look for summary line like "=== 10 passed, 2 failed in 5.23s ==="
        if "passed" in line or "failed" in line or "skipped" in line:
            import re
            
            passed = re.search(r"(\d+) passed", line)
            failed = re.search(r"(\d+) failed", line)
            skipped = re.search(r"(\d+) skipped", line)
            errors = re.search(r"(\d+) error", line)
            
            if passed:
                stats["passed"] = int(passed.group(1))
            if failed:
                stats["failed"] = int(failed.group(1))
            if skipped:
                stats["skipped"] = int(skipped.group(1))
            if errors:
                stats["errors"] = int(errors.group(1))
    
    stats["total"] = stats["passed"] + stats["failed"] + stats["skipped"] + stats["errors"]
    return stats


# =============================================================================
# Chainlit Handlers
# =============================================================================


@cl.on_chat_start
async def on_chat_start():
    """Welcome message with quick action buttons and status panel."""
    
    # Check infrastructure
    status = await check_all_services()
    all_up = all(status.values())
    up_count = sum(status.values())
    total_count = len(status)
    
    # Store status in session
    cl.user_session.set("infra_status", status)
    cl.user_session.set("activity_log", [])
    
    # Create TaskList for right-side status panel
    task_list = cl.TaskList()
    task_list.name = "Status"
    
    # Add infrastructure status tasks
    for key, is_up in status.items():
        service_name = SERVICES[key]["name"]
        task_status = cl.TaskStatus.DONE if is_up else cl.TaskStatus.FAILED
        task_list.tasks.append(cl.Task(title=service_name, status=task_status))
    
    await task_list.send()
    
    # Determine status text
    if all_up:
        status_text = "✓ Ready"
        status_class = "online"
    elif up_count > 0:
        status_text = f"⚠ {up_count}/{total_count} up"
        status_class = "warning"
    else:
        status_text = "✗ Offline"
        status_class = "offline"
    
    actions = [
        cl.Action(name="run_answer_quality", payload={"action": "aq"}, label="Answer Quality"),
        cl.Action(name="run_component_evals", payload={"action": "ce"}, label="Components"),
        cl.Action(name="run_checkers", payload={"action": "checkers"}, label="Checkers"),
        cl.Action(name="check_infra", payload={"action": "infra"}, label="Infrastructure"),
        cl.Action(name="show_logs", payload={"action": "logs"}, label="Logs"),
    ]
    
    await cl.Message(
        content=f"""### TTYD Evaluator

**Status:** {status_text}

| Suite | Tests |
|-------|------:|
| Component | 420 |
| Checker | 63 |
| Q&A | 228 |
| Conversation | 12 |
| Scope | 12 |

Select an action or type a command.""",
        actions=actions,
    ).send()


@cl.action_callback("check_infra")
async def check_infra_action(action: cl.Action):
    """Check infrastructure status."""
    await check_infrastructure()


async def check_infrastructure():
    """Check and display infrastructure status."""
    msg = cl.Message(content="Checking infrastructure status...")
    await msg.send()
    
    status = await check_all_services()
    cl.user_session.set("infra_status", status)
    
    all_up = all(status.values())
    
    content = format_infra_status(status)
    
    if not all_up:
        content += "\n\n⚠️ Some services are down. Start infrastructure to run live evaluations."
    
    actions = []
    if not all_up:
        actions.append(cl.Action(name="start_infra", payload={"action": "start"}, label="🚀 Start Infrastructure"))
    actions.append(cl.Action(name="stop_infra", payload={"action": "stop"}, label="🛑 Stop Infrastructure"))
    actions.append(cl.Action(name="check_infra", payload={"action": "refresh"}, label="🔄 Refresh"))
    
    await cl.Message(content=content, actions=actions).send()


@cl.action_callback("start_infra")
async def start_infra_action(action: cl.Action):
    """Start evaluation infrastructure."""
    await start_infrastructure()


async def start_infrastructure(with_foundation_data: bool = False):
    """Start the evaluation infrastructure."""
    
    script = EVALS_DIR / "start_eval_infra.sh"
    if not script.exists():
        await cl.Message(content=f"❌ Script not found: `{script}`").send()
        return
    
    cmd = ["bash", str(script)]
    if with_foundation_data:
        cmd.append("--foundation-data")
    
    await cl.Message(content=f"## 🚀 Starting Infrastructure\n\nRunning `{' '.join(cmd)}`...").send()
    
    async with cl.Step(name="Starting Docker services", type="run") as step:
        exit_code, output = await run_command_with_streaming(cmd, step)
        step.output = f"Exit code: {exit_code}"
    
    # Wait a moment for services to initialize
    await asyncio.sleep(3)
    
    # Check status
    await check_infrastructure()


@cl.action_callback("stop_infra")
async def stop_infra_action(action: cl.Action):
    """Stop evaluation infrastructure."""
    
    script = EVALS_DIR / "stop_eval_infra.sh"
    if not script.exists():
        await cl.Message(content=f"❌ Script not found: `{script}`").send()
        return
    
    await cl.Message(content="## 🛑 Stopping Infrastructure").send()
    
    async with cl.Step(name="Stopping Docker services", type="run") as step:
        exit_code, output = await run_command_with_streaming(["bash", str(script)], step)
        step.output = f"Exit code: {exit_code}"
    
    await cl.Message(content="✅ Infrastructure stopped.").send()


@cl.action_callback("show_logs")
async def show_logs_action(action: cl.Action):
    """Show Mock Foundation logs."""
    await show_mock_foundation_logs()


async def show_mock_foundation_logs(num_lines: int = 50):
    """Display Mock Foundation logs."""
    
    if not MOCK_FOUNDATION_LOG.exists():
        await cl.Message(
            content="""## 📋 Mock Foundation Logs

⚠️ Log file not found: `/tmp/mock_foundation.log`

The Mock Foundation service may not be running. Start the infrastructure first.""",
            actions=[
                cl.Action(name="start_infra", payload={"action": "start"}, label="🚀 Start Infrastructure"),
            ],
        ).send()
        return
    
    # Read last N lines
    with open(MOCK_FOUNDATION_LOG) as f:
        lines = f.readlines()
    
    recent_lines = lines[-num_lines:] if len(lines) > num_lines else lines
    log_content = "".join(recent_lines)
    
    # Truncate if too long for display
    if len(log_content) > 4000:
        log_content = "... (truncated)\n\n" + log_content[-4000:]
    
    await cl.Message(
        content=f"""## 📋 Mock Foundation Logs

Showing last {len(recent_lines)} lines from `{MOCK_FOUNDATION_LOG}`

```
{log_content}
```
""",
        actions=[
            cl.Action(name="show_logs", payload={"action": "refresh"}, label="🔄 Refresh"),
            cl.Action(name="show_more_logs", payload={"lines": "100"}, label="📜 Show More (100 lines)"),
            cl.Action(name="clear_logs", payload={"action": "clear"}, label="🗑️ Clear Logs"),
        ],
    ).send()


@cl.action_callback("show_more_logs")
async def show_more_logs_action(action: cl.Action):
    """Show more log lines."""
    lines_str = action.payload.get("lines", "100") if action.payload else "100"
    num_lines = int(lines_str) if lines_str.isdigit() else 100
    await show_mock_foundation_logs(num_lines)


@cl.action_callback("clear_logs")
async def clear_logs_action(action: cl.Action):
    """Clear Mock Foundation logs."""
    if MOCK_FOUNDATION_LOG.exists():
        with open(MOCK_FOUNDATION_LOG, "w") as f:
            f.write("")
        await cl.Message(content="✅ Logs cleared.").send()
    else:
        await cl.Message(content="⚠️ Log file does not exist.").send()


@cl.action_callback("run_answer_quality")
async def run_answer_quality_action(action: cl.Action):
    """Show answer quality evaluation options."""
    
    await cl.Message(
        content="""## 🎯 Answer Quality Evaluation

Choose an evaluation type:

| Type | Cases | Description |
|------|-------|-------------|
| **Q&A** | 228 | Single-turn questions across 11 intent types |
| **Conversation** | 12 | Multi-turn dialogue (context drift, hallucination) |
| **Scope** | 12 | Scope boundary tests (TILE, DASHBOARD, ORG) |
| **Checkers** | 63 | Unit tests for quality checkers (no LLM needed) |
""",
        actions=[
            cl.Action(name="run_qa_eval", payload={"action": "qa"}, label="📝 Run Q&A Eval"),
            cl.Action(name="run_conv_eval", payload={"action": "conv"}, label="💬 Run Conversation Eval"),
            cl.Action(name="run_scope_eval", payload={"action": "scope"}, label="🔒 Run Scope Eval"),
            cl.Action(name="run_checkers", payload={"action": "checkers"}, label="✅ Run Checker Tests"),
        ],
    ).send()


@cl.action_callback("run_qa_eval")
async def run_qa_eval_action(action: cl.Action):
    """Run Q&A evaluation."""
    
    await cl.Message(content="## 📝 Q&A Evaluation\n\nStarting evaluation of 228 groundtruth cases...").send()
    
    async with cl.Step(name="Running Q&A Evaluation", type="run") as step:
        step.input = "228 groundtruth cases"
        
        cmd = [
            "uv", "run", "python", "-m", "evals.answer_quality.eval_runner",
            "--output", str(EVAL_RESULTS_FILE),
        ]
        
        exit_code, output = await run_command_with_streaming(cmd, step)
        step.output = f"Exit code: {exit_code}"
    
    # Load and display results
    await display_eval_results("Q&A")


@cl.action_callback("run_conv_eval")
async def run_conv_eval_action(action: cl.Action):
    """Run conversation evaluation."""
    
    await cl.Message(content="## 💬 Conversation Evaluation\n\nStarting evaluation of 12 multi-turn cases...").send()
    
    async with cl.Step(name="Running Conversation Evaluation", type="run") as step:
        step.input = "12 conversation cases"
        
        cmd = ["uv", "run", "python", "-m", "evals.answer_quality.conversation_eval"]
        exit_code, output = await run_command_with_streaming(cmd, step)
        step.output = f"Exit code: {exit_code}"
    
    await cl.Message(content="✅ Conversation evaluation complete. See output above.").send()


@cl.action_callback("run_scope_eval")
async def run_scope_eval_action(action: cl.Action):
    """Run scope evaluation."""
    
    await cl.Message(content="## 🔒 Scope Evaluation\n\nStarting evaluation of 12 scope boundary cases...").send()
    
    async with cl.Step(name="Running Scope Evaluation", type="run") as step:
        step.input = "12 scope cases"
        
        cmd = ["uv", "run", "python", "-m", "evals.answer_quality.scope_eval"]
        exit_code, output = await run_command_with_streaming(cmd, step)
        step.output = f"Exit code: {exit_code}"
    
    await cl.Message(content="✅ Scope evaluation complete. See output above.").send()


@cl.action_callback("run_checkers")
async def run_checkers_action(action: cl.Action):
    """Run answer quality checker tests."""
    
    await update_status_panel(activity="Started checker tests", running="Checkers (63)")
    await cl.Message(content="### Checker Tests\nRunning 63 unit tests...").send()
    
    async with cl.Step(name="pytest", type="run") as step:
        step.input = "test_checkers.py"
        
        cmd = ["uv", "run", "pytest", str(ANSWER_QUALITY_DIR / "test_checkers.py"), "-v"]
        exit_code, output = await run_command_with_streaming(cmd, step)
        
        stats = parse_pytest_summary(output)
        step.output = f"✓{stats['passed']} ✗{stats['failed']} ○{stats['skipped']}"
    
    stats = parse_pytest_summary(output)
    await update_status_panel(activity=f"Checkers: {stats['passed']}✓ {stats['failed']}✗")
    await display_pytest_summary(stats, "Checker Tests")


@cl.action_callback("run_component_evals")
async def run_component_evals_action(action: cl.Action):
    """Show component evaluation options."""
    
    await cl.Message(
        content="""## 🧪 Component Evaluations

Choose which tests to run:

| Category | Tests | Description |
|----------|-------|-------------|
| **All** | 420 | Complete test suite |
| **Layer 1** | 242 | Component tests (Intent, SQL, Schema) |
| **Layer 2** | 60 | Integration tests (Flows, Context) |
| **Layer 3** | 59 | End-to-End tests (Orchestrator) |

Or run specific test files:
""",
        actions=[
            cl.Action(name="run_pytest", payload={"suite": "all"}, label="🔥 All Tests (420)"),
            cl.Action(name="run_pytest", payload={"suite": "layer1"}, label="📦 Layer 1 (242)"),
            cl.Action(name="run_pytest", payload={"suite": "layer2"}, label="🔗 Layer 2 (60)"),
            cl.Action(name="run_pytest", payload={"suite": "layer3"}, label="🎯 Layer 3 (59)"),
            cl.Action(name="run_pytest", payload={"suite": "intent"}, label="🧠 Intent Classifier (74)"),
            cl.Action(name="run_pytest", payload={"suite": "sql_gen"}, label="📝 SQL Generation (45)"),
            cl.Action(name="run_pytest", payload={"suite": "orchestrator"}, label="🎼 Orchestrator (39)"),
        ],
    ).send()


@cl.action_callback("run_pytest")
async def run_pytest_action(action: cl.Action):
    """Run pytest with specific test selection."""
    
    # Map action values to test paths
    test_map = {
        "all": [str(COMPONENT_EVALS_DIR)],
        "layer1": [
            str(COMPONENT_EVALS_DIR / "test_intent_classifier_live.py"),
            str(COMPONENT_EVALS_DIR / "test_schema_retriever_live.py"),
            str(COMPONENT_EVALS_DIR / "test_sql_generation_live.py"),
            str(COMPONENT_EVALS_DIR / "test_sql_validation_live.py"),
            str(COMPONENT_EVALS_DIR / "test_capabilities_live.py"),
            str(COMPONENT_EVALS_DIR / "test_answer_generator_live.py"),
            str(COMPONENT_EVALS_DIR / "test_result_summarizer_live.py"),
            str(COMPONENT_EVALS_DIR / "test_question_generator_live.py"),
        ],
        "layer2": [
            str(COMPONENT_EVALS_DIR / "test_integration_live.py"),
            str(COMPONENT_EVALS_DIR / "test_context_live.py"),
            str(COMPONENT_EVALS_DIR / "test_conversation_live.py"),
        ],
        "layer3": [
            str(COMPONENT_EVALS_DIR / "test_orchestrator_live.py"),
            str(COMPONENT_EVALS_DIR / "test_context_aware_live.py"),
        ],
        "intent": [str(COMPONENT_EVALS_DIR / "test_intent_classifier_live.py")],
        "sql_gen": [str(COMPONENT_EVALS_DIR / "test_sql_generation_live.py")],
        "orchestrator": [str(COMPONENT_EVALS_DIR / "test_orchestrator_live.py")],
        "checkers": [str(ANSWER_QUALITY_DIR / "test_checkers.py")],
    }
    
    suite = action.payload.get("suite", "all") if action.payload else "all"
    test_paths = test_map.get(suite, [suite])
    test_name = suite.replace("_", " ").title()
    
    await cl.Message(content=f"## 🧪 Running: {test_name}\n\nExecuting pytest...").send()
    
    async with cl.Step(name=f"pytest {test_name}", type="run") as step:
        step.input = f"Tests: {', '.join(Path(p).name for p in test_paths)}"
        
        cmd = ["uv", "run", "pytest"] + test_paths + ["-v", "--tb=short"]
        exit_code, output = await run_command_with_streaming(cmd, step)
        
        stats = parse_pytest_summary(output)
        step.output = f"Passed: {stats['passed']}, Failed: {stats['failed']}, Skipped: {stats['skipped']}"
    
    await display_pytest_summary(stats, test_name)


async def display_pytest_summary(stats: dict, name: str):
    """Display pytest summary with actions."""
    
    total = stats["total"]
    passed = stats["passed"]
    failed = stats["failed"]
    skipped = stats["skipped"]
    
    pass_rate = (passed / total * 100) if total > 0 else 0
    
    # Determine overall status
    if failed > 0:
        status = "❌ FAILED"
        status_indicator = "🔴"
    elif skipped == total:
        status = "⏭️ SKIPPED"
        status_indicator = "🟡"
    else:
        status = "✅ PASSED"
        status_indicator = "🟢"
    
    # Create visual progress bar
    if total > 0:
        bar_length = 20
        filled = int(bar_length * passed / total)
        bar = "█" * filled + "░" * (bar_length - filled)
    else:
        bar = "░" * 20
    
    content = f"""# {name}

**{status_indicator} {status}** | Pass Rate: **{pass_rate:.1f}%**

```
{bar} {passed}/{total}
```

---

## Results Breakdown

| Status | Count | Percentage |
|--------|-------|------------|
| ✅ Passed | {passed} | {(passed/total*100) if total else 0:.1f}% |
| ❌ Failed | {failed} | {(failed/total*100) if total else 0:.1f}% |
| ⏭️ Skipped | {skipped} | {(skipped/total*100) if total else 0:.1f}% |
| **Total** | **{total}** | 100% |
"""
    
    if skipped == total:
        content += """
---

## ⚠️ All Tests Skipped

This usually means one of the following:

1. **Missing API Key** - Set `MX_OPENAI_API_KEY` environment variable
2. **Infrastructure Down** - Start Docker services with `./evals/start_eval_infra.sh`

Click "Check Infrastructure" below to diagnose.
"""
    elif failed > 0:
        content += f"""
---

## ⚠️ {failed} Test(s) Failed

Review the output above for failure details, or click "Show Failures" for a summary.
"""
    
    actions = []
    if failed > 0:
        actions.append(cl.Action(name="run_pytest", payload={"suite": "failed"}, label="🔄 Re-run Failed"))
    if skipped > 0:
        actions.append(cl.Action(name="check_infra", payload={"action": "infra"}, label="🔌 Check Infrastructure"))
    actions.append(cl.Action(name="run_component_evals", payload={"action": "ce"}, label="📋 Run Other Tests"))
    
    await cl.Message(content=content, actions=actions).send()


async def display_eval_results(eval_type: str):
    """Display evaluation results from JSON file."""
    
    if not EVAL_RESULTS_FILE.exists():
        await cl.Message(content="⚠️ No results file found. The evaluation may have failed.").send()
        return
    
    try:
        with open(EVAL_RESULTS_FILE) as f:
            results = json.load(f)
        
        summary = results.get("summary", {})
        total = summary.get('total_cases', 0)
        passed = summary.get('passed_cases', 0)
        failed = summary.get('failed_cases', 0)
        pass_rate = summary.get('pass_rate', 0) * 100
        overall = summary.get('overall_score', 0) * 100
        sql_score = summary.get('sql_score', 0) * 100
        answer_score = summary.get('answer_score', 0) * 100
        
        # Status indicator
        if pass_rate >= 80:
            status = "🟢 Excellent"
        elif pass_rate >= 60:
            status = "🟡 Needs Improvement"
        else:
            status = "🔴 Poor"
        
        # Visual bars
        def make_bar(pct, length=15):
            filled = int(length * pct / 100)
            return "█" * filled + "░" * (length - filled)
        
        content = f"""# {eval_type} Evaluation Results

**{status}** | Overall Score: **{overall:.1f}%**

---

## Key Metrics

| Metric | Score | |
|--------|-------|-|
| **Pass Rate** | {pass_rate:.1f}% | `{make_bar(pass_rate)}` |
| **SQL Score** | {sql_score:.1f}% | `{make_bar(sql_score)}` |
| **Answer Score** | {answer_score:.1f}% | `{make_bar(answer_score)}` |

---

## Summary

| Status | Count |
|--------|-------|
| ✅ Passed | {passed} |
| ❌ Failed | {failed} |
| **Total** | **{total}** |
"""
        
        # Add category breakdown if available
        by_category = summary.get("scores_by_category", {})
        if by_category:
            content += "\n---\n\n## Breakdown by Category\n\n"
            content += "| Category | Pass Rate | Score |\n"
            content += "|----------|-----------|-------|\n"
            for cat, scores in by_category.items():
                pr = scores.get("pass_rate", 0) * 100
                sc = scores.get("overall", 0) * 100
                content += f"| {cat} | {pr:.1f}% | {sc:.1f}% |\n"
        
        await cl.Message(
            content=content,
            actions=[
                cl.Action(name="show_failures", payload={"action": "failures"}, label="❌ Show Failures"),
                cl.Action(name="export_results", payload={"action": "export"}, label="📤 Export JSON"),
                cl.Action(name="run_answer_quality", payload={"action": "aq"}, label="🔄 Run Again"),
            ],
        ).send()
        
    except Exception as e:
        await cl.Message(content=f"❌ Error loading results: {e}").send()


@cl.action_callback("show_failures")
async def show_failures_action(action: cl.Action):
    """Show failed test cases."""
    
    if not EVAL_RESULTS_FILE.exists():
        await cl.Message(content="⚠️ No results file found.").send()
        return
    
    try:
        with open(EVAL_RESULTS_FILE) as f:
            results = json.load(f)
        
        failures = [r for r in results.get("results", []) if not r.get("passed", True)]
        
        if not failures:
            await cl.Message(content="✅ No failures found!").send()
            return
        
        content = f"## ❌ Failed Cases ({len(failures)})\n\n"
        content += "| ID | Question | Score | Issues |\n"
        content += "|----|----------|-------|--------|\n"
        
        for f in failures[:20]:  # Show first 20
            qid = f.get("question_id", "?")
            question = f.get("question", "")[:40] + "..."
            score = f.get("overall_score", 0) * 100
            issues = "; ".join(f.get("sql_issues", [])[:2] + f.get("answer_issues", [])[:2])
            issues = issues[:50] + "..." if len(issues) > 50 else issues
            content += f"| {qid} | {question} | {score:.0f}% | {issues} |\n"
        
        if len(failures) > 20:
            content += f"\n... and {len(failures) - 20} more failures"
        
        await cl.Message(content=content).send()
        
    except Exception as e:
        await cl.Message(content=f"❌ Error loading failures: {e}").send()


@cl.action_callback("export_results")
async def export_results_action(action: cl.Action):
    """Export results JSON."""
    
    if EVAL_RESULTS_FILE.exists():
        elements = [
            cl.File(
                name="eval_results.json",
                path=str(EVAL_RESULTS_FILE),
                display="inline",
            ),
        ]
        await cl.Message(
            content="📤 **Results exported:**",
            elements=elements,
        ).send()
    else:
        await cl.Message(content="⚠️ No results file found.").send()


# =============================================================================
# Natural Language Handler
# =============================================================================


@cl.on_message
async def on_message(message: cl.Message):
    """Handle natural language messages."""
    
    content = message.content.lower().strip()
    
    # Infrastructure commands
    if any(x in content for x in ["check infra", "infrastructure status", "service status", "check status"]):
        await check_infrastructure()
    
    elif any(x in content for x in ["start infra", "start services", "boot up", "launch"]):
        await start_infrastructure()
    
    elif any(x in content for x in ["logs", "mock foundation", "foundation log", "show log"]):
        await show_mock_foundation_logs()
    
    # Answer quality commands
    elif any(x in content for x in ["run answer quality", "answer quality eval", "quality eval", "qa eval"]):
        await run_answer_quality_action(cl.Action(name="run_answer_quality", payload={"action": "aq"}, label=""))
    
    elif any(x in content for x in ["run qa", "run q&a", "qa evaluation"]):
        await run_qa_eval_action(cl.Action(name="run_qa_eval", payload={"action": "qa"}, label=""))
    
    elif any(x in content for x in ["run conversation", "conversation eval", "multi-turn"]):
        await run_conv_eval_action(cl.Action(name="run_conv_eval", payload={"action": "conv"}, label=""))
    
    elif any(x in content for x in ["run scope", "scope eval", "boundary"]):
        await run_scope_eval_action(cl.Action(name="run_scope_eval", payload={"action": "scope"}, label=""))
    
    elif any(x in content for x in ["run checker", "checker test", "quality checker"]):
        await run_checkers_action(cl.Action(name="run_checkers", payload={"action": "checkers"}, label=""))
    
    # Component eval commands
    elif any(x in content for x in ["run component", "component eval", "run pytest", "run tests"]):
        await run_component_evals_action(cl.Action(name="run_component_evals", payload={"action": "ce"}, label=""))
    
    elif any(x in content for x in ["run all", "all tests", "full suite"]):
        await run_pytest_action(cl.Action(name="run_pytest", payload={"suite": "all"}, label=""))
    
    elif any(x in content for x in ["run intent", "intent classifier", "intent test"]):
        await run_pytest_action(cl.Action(name="run_pytest", payload={"suite": "intent"}, label=""))
    
    elif any(x in content for x in ["run sql", "sql generation", "sql test"]):
        await run_pytest_action(cl.Action(name="run_pytest", payload={"suite": "sql_gen"}, label=""))
    
    elif any(x in content for x in ["run orchestrator", "orchestrator test", "e2e"]):
        await run_pytest_action(cl.Action(name="run_pytest", payload={"suite": "orchestrator"}, label=""))
    
    elif any(x in content for x in ["layer 1", "layer1", "component test"]):
        await run_pytest_action(cl.Action(name="run_pytest", payload={"suite": "layer1"}, label=""))
    
    elif any(x in content for x in ["layer 2", "layer2", "integration"]):
        await run_pytest_action(cl.Action(name="run_pytest", payload={"suite": "layer2"}, label=""))
    
    elif any(x in content for x in ["layer 3", "layer3", "end to end"]):
        await run_pytest_action(cl.Action(name="run_pytest", payload={"suite": "layer3"}, label=""))
    
    # Results commands
    elif any(x in content for x in ["show failure", "failed", "what failed"]):
        await show_failures_action(cl.Action(name="show_failures", payload={"action": "failures"}, label=""))
    
    elif any(x in content for x in ["export", "download", "save result"]):
        await export_results_action(cl.Action(name="export_results", payload={"action": "export"}, label=""))
    
    # Help
    elif any(x in content for x in ["help", "what can you", "commands", "?"]):
        await show_help()
    
    else:
        await show_help(unknown_command=content)


async def show_help(unknown_command: Optional[str] = None):
    """Show help message."""
    
    if unknown_command:
        intro = f"I didn't understand \"{unknown_command}\". Here's what I can help with:\n\n"
    else:
        intro = ""
    
    await cl.Message(
        content=f"""{intro}## 📖 Available Commands

### Answer Quality Evaluations
- "Run answer quality evals" - Show evaluation options
- "Run Q&A evaluation" - Run 228 groundtruth cases
- "Run conversation evaluation" - Run 12 multi-turn cases
- "Run scope evaluation" - Run 12 scope boundary cases
- "Run checker tests" - Run 63 unit tests (no LLM needed)

### Component Evaluations
- "Run component evals" - Show test options
- "Run all tests" - Run all 420 tests
- "Run layer 1/2/3" - Run specific test layers
- "Run intent classifier" - Run intent tests (74)
- "Run SQL generation" - Run SQL tests (45)
- "Run orchestrator" - Run E2E tests (39)

### Infrastructure & Debugging
- "Check infrastructure" - Show service status
- "Start infrastructure" - Start Docker services
- "Show logs" - View Mock Foundation logs

### Results
- "Show failures" - List failed test cases
- "Export results" - Download results JSON
""",
        actions=[
            cl.Action(name="run_answer_quality", payload={"action": "aq"}, label="🎯 Answer Quality"),
            cl.Action(name="run_component_evals", payload={"action": "ce"}, label="🧪 Components"),
            cl.Action(name="run_checkers", payload={"action": "checkers"}, label="✅ Checkers"),
            cl.Action(name="check_infra", payload={"action": "infra"}, label="🔌 Infrastructure"),
        ],
    ).send()


if __name__ == "__main__":
    from chainlit.cli import run_chainlit
    run_chainlit(__file__)
