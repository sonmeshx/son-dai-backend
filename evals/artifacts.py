"""
Artifact generation for TTYD evaluation tests.

Saves generated SQL queries, answers, and logs for manual inspection.
"""
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

ARTIFACTS_DIR = Path(__file__).parent / "generated_artifacts"


def get_artifact_path(category: str, test_name: str, extension: str = "txt") -> Path:
    """Get path for an artifact file."""
    # Create directory structure
    artifact_dir = ARTIFACTS_DIR / category
    artifact_dir.mkdir(parents=True, exist_ok=True)
    
    # Sanitize test name for file system
    safe_name = test_name.replace("::", "_").replace("/", "_").replace("\\", "_")
    
    return artifact_dir / f"{safe_name}.{extension}"


def save_sql_artifact(test_name: str, sql: str, metadata: Optional[Dict[str, Any]] = None):
    """Save generated SQL query as artifact."""
    path = get_artifact_path("sql_queries", test_name, "sql")
    
    content = f"-- Test: {test_name}\n"
    content += f"-- Generated: {datetime.utcnow().isoformat()}\n"
    if metadata:
        content += f"-- Metadata: {json.dumps(metadata)}\n"
    content += "\n"
    content += sql
    
    with open(path, "w") as f:
        f.write(content)


def save_answer_artifact(test_name: str, answer: str, question: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None):
    """Save generated answer as artifact."""
    path = get_artifact_path("answers", test_name, "txt")
    
    content = f"Test: {test_name}\n"
    content += f"Generated: {datetime.utcnow().isoformat()}\n"
    if question:
        content += f"Question: {question}\n"
    if metadata:
        content += f"Metadata: {json.dumps(metadata)}\n"
    content += "\n"
    content += "=" * 60 + "\n"
    content += "ANSWER:\n"
    content += "=" * 60 + "\n"
    content += answer
    
    with open(path, "w") as f:
        f.write(content)


def save_log_artifact(test_name: str, log_content: str, log_type: str = "execution"):
    """Save execution log as artifact."""
    path = get_artifact_path("logs", test_name, "log")
    
    content = f"# Test: {test_name}\n"
    content += f"# Log Type: {log_type}\n"
    content += f"# Timestamp: {datetime.utcnow().isoformat()}\n"
    content += "\n"
    content += log_content
    
    with open(path, "w") as f:
        f.write(content)


def save_reasoning_artifact(test_name: str, reasoning: str, question: str, sql: Optional[str] = None):
    """Save reasoning chain as artifact."""
    path = get_artifact_path("reasoning", test_name, "md")
    
    content = f"# Test: {test_name}\n"
    content += f"Generated: {datetime.utcnow().isoformat()}\n\n"
    content += f"## Question\n{question}\n\n"
    content += f"## Reasoning\n{reasoning}\n\n"
    if sql:
        content += f"## Generated SQL\n```sql\n{sql}\n```\n"
    
    with open(path, "w") as f:
        f.write(content)


class ArtifactCollector:
    """Pytest plugin to collect and save artifacts."""
    
    def __init__(self):
        self.artifacts: Dict[str, Dict[str, Any]] = {}
    
    def add_artifact(self, test_name: str, artifact_type: str, content: Any, metadata: Optional[Dict] = None):
        """Add an artifact for a test."""
        if test_name not in self.artifacts:
            self.artifacts[test_name] = {}
        
        self.artifacts[test_name][artifact_type] = {
            "content": content,
            "metadata": metadata or {},
            "timestamp": datetime.utcnow().isoformat(),
        }
    
    def save_all(self):
        """Save all collected artifacts."""
        for test_name, artifacts in self.artifacts.items():
            if "sql" in artifacts:
                save_sql_artifact(
                    test_name,
                    artifacts["sql"]["content"],
                    artifacts["sql"]["metadata"],
                )
            
            if "answer" in artifacts:
                save_answer_artifact(
                    test_name,
                    artifacts["answer"]["content"],
                    artifacts["answer"].get("metadata", {}).get("question"),
                    artifacts["answer"]["metadata"],
                )
            
            if "reasoning" in artifacts:
                save_reasoning_artifact(
                    test_name,
                    artifacts["reasoning"]["content"],
                    artifacts["reasoning"].get("metadata", {}).get("question", ""),
                    artifacts["reasoning"].get("metadata", {}).get("sql"),
                )
            
            if "log" in artifacts:
                save_log_artifact(
                    test_name,
                    artifacts["log"]["content"],
                )


# Global collector instance
_collector = ArtifactCollector()


def get_collector() -> ArtifactCollector:
    """Get the global artifact collector."""
    return _collector


# Pytest fixtures for artifact collection
@pytest.fixture
def artifact_collector(request):
    """Fixture to collect artifacts for a test."""
    collector = get_collector()
    test_name = request.node.nodeid
    
    class TestArtifacts:
        def save_sql(self, sql: str, metadata: Optional[Dict] = None):
            collector.add_artifact(test_name, "sql", sql, metadata)
        
        def save_answer(self, answer: str, question: Optional[str] = None, metadata: Optional[Dict] = None):
            meta = metadata or {}
            if question:
                meta["question"] = question
            collector.add_artifact(test_name, "answer", answer, meta)
        
        def save_reasoning(self, reasoning: str, question: str, sql: Optional[str] = None):
            collector.add_artifact(test_name, "reasoning", reasoning, {"question": question, "sql": sql})
        
        def save_log(self, log: str):
            collector.add_artifact(test_name, "log", log)
    
    return TestArtifacts()


def pytest_sessionfinish(session, exitstatus):
    """Save all artifacts after test session."""
    collector = get_collector()
    if collector.artifacts:
        collector.save_all()
        print(f"\nArtifacts saved to: {ARTIFACTS_DIR}")
