"""
Minimal conftest for unit tests that don't require the full app.

This allows unit tests to run independently without importing the main app
and its dependencies (like colorlog).
"""
import sys
import pytest

sys.path.insert(0, "src")


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"
