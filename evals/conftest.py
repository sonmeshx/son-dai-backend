"""
Pytest configuration for TTYD evaluation tests.

These tests hit real APIs and should be run separately from unit tests.
Run from the dai-backend directory: pytest evals/ -v
"""
import os
import sys
import pytest
import pytest_asyncio

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# Set required environment variables before importing any backend code
# These are required by src/config.py which loads at import time
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-evals-only")

# Required by Config class (pydantic settings)
os.environ.setdefault("MX_AUTH0_DOMAIN", "test.auth0.com")
os.environ.setdefault("MX_AUTH0_CLIENT_ID", "test-client-id")
os.environ.setdefault("MX_AUTH0_AUDIENCE", "test-audience")
os.environ.setdefault("MX_AUTH0_ISSUER", "https://test.auth0.com/")
os.environ.setdefault("MX_ENV", "test")
os.environ.setdefault("MX_RELEASE_TAG", "test")

# Configure pytest-asyncio
pytest_plugins = ('pytest_asyncio',)


def pytest_configure(config):
    """Configure pytest for eval tests."""
    config.addinivalue_line(
        "markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')"
    )


@pytest.fixture(scope="session")
def api_key():
    """Ensure API key is available."""
    key = os.getenv("OPENAI_API_KEY") or os.getenv("MX_OPENAI_API_KEY")
    if not key:
        pytest.skip("OPENAI_API_KEY or MX_OPENAI_API_KEY not set")
    return key


@pytest_asyncio.fixture
async def testable_orchestrator():
    """Create a TestableTTYDOrchestrator for testing."""
    from evals.compat import TestableTTYDOrchestrator
    orchestrator = TestableTTYDOrchestrator(use_real_openai=True)
    yield orchestrator
    await orchestrator.close()


@pytest_asyncio.fixture
async def intent_classifier(testable_orchestrator):
    """Get intent classifier from orchestrator."""
    return testable_orchestrator.orchestrator.intent_classifier


@pytest_asyncio.fixture
async def schema_retriever(testable_orchestrator):
    """Get schema retriever from orchestrator."""
    return testable_orchestrator.orchestrator.schema_retriever


@pytest_asyncio.fixture
async def sql_generator(testable_orchestrator):
    """Get SQL generator from orchestrator."""
    return testable_orchestrator.orchestrator.sql_generator


@pytest_asyncio.fixture
async def sql_validator(testable_orchestrator):
    """Get SQL validator from orchestrator."""
    return testable_orchestrator.orchestrator.sql_validator


@pytest.fixture
def test_user():
    """Test user fixture."""
    from evals.fixtures import get_test_user
    return get_test_user()


@pytest.fixture
def test_organization():
    """Test organization fixture."""
    from evals.fixtures import get_test_organization
    return get_test_organization()


@pytest.fixture
def sample_mdl():
    """Sample MDL fixture."""
    from evals.fixtures import get_sample_mdl
    return get_sample_mdl()


@pytest.fixture
def tile_context():
    """Tile context fixture."""
    from evals.fixtures import get_tile_context
    return get_tile_context()


@pytest.fixture
def dashboard_context():
    """Dashboard context fixture."""
    from evals.fixtures import get_dashboard_context
    return get_dashboard_context()


@pytest.fixture
def conversation_history():
    """Conversation history fixture."""
    from evals.fixtures import get_conversation_history
    return get_conversation_history()


@pytest.fixture
def schema_context():
    """Schema context fixture (what SchemaRetriever returns)."""
    from evals.fixtures import get_schema_context
    return get_schema_context()


@pytest_asyncio.fixture
async def setup_mdl_and_qdrant(testable_orchestrator, sample_mdl, test_organization):
    """Set up MDL and Qdrant for testing.
    
    This fixture manually sets up mock data in the InMemorySession and MockQdrantClient.
    It does NOT call ensure_mdl_indexed because that would try to connect to a real DB.
    """
    from evals.fixtures import get_mock_table_points, get_mock_column_points
    
    # Set up MDL in mock storage (InMemorySession)
    testable_orchestrator.setup_mdl(test_organization, sample_mdl)
    
    # Set up Qdrant collections (MockQdrantClient)
    from src.config import config
    collection_name = config.qdrant_collection
    
    # Add table description points
    table_points = get_mock_table_points(test_organization)
    testable_orchestrator.setup_qdrant_collection(collection_name, table_points)
    
    # Add column points
    column_points = get_mock_column_points(test_organization)
    testable_orchestrator.setup_qdrant_collection(collection_name, column_points)
    
    # Return the testable orchestrator for use in tests
    return testable_orchestrator


# =============================================================================
# Capability Fixtures (reduce duplication in capability tests)
# =============================================================================

@pytest.fixture
def ttyd_context(test_user, test_organization):
    """Create a basic TTYDContext for testing."""
    from src.ttyd.context.models import TTYDContext, TTYDScope
    return TTYDContext(
        user_id=test_user.id,
        user=test_user,
        organization=test_organization,
        scope=TTYDScope.ORGANIZATION,
    )


@pytest.fixture
def ttyd_context_with_tile(test_user, test_organization, tile_context):
    """Create TTYDContext with tile context."""
    from src.ttyd.context.models import TTYDContext, TTYDScope, TileContext
    return TTYDContext(
        user_id=test_user.id,
        user=test_user,
        organization=test_organization,
        scope=TTYDScope.TILE,
        tile=TileContext(
            tile_id=int(tile_context["tile_id"]),
            tile_name=tile_context["tile_name"],
            product_id=tile_context["product_id"],
            product_name=tile_context["product_name"],
        ),
    )


@pytest.fixture
def ttyd_context_with_dashboard(test_user, test_organization, dashboard_context):
    """Create TTYDContext with dashboard context."""
    from src.ttyd.context.models import TTYDContext, TTYDScope, DashboardContext
    return TTYDContext(
        user_id=test_user.id,
        user=test_user,
        organization=test_organization,
        scope=TTYDScope.DASHBOARD,
        dashboard=DashboardContext(
            dashboard_id=int(dashboard_context["dashboard_id"]),
            dashboard_name=dashboard_context["dashboard_name"],
        ),
    )


@pytest_asyncio.fixture
async def sql_capability(testable_orchestrator):
    """Get SQLCapability instance."""
    from src.ttyd.capabilities.sql_capability import SQLCapability
    from src.ttyd.database.repository import TTYDRepository
    
    repository = TTYDRepository(testable_orchestrator.session)
    return SQLCapability(
        schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
        sql_reasoning_generator=testable_orchestrator.orchestrator.sql_reasoning_generator,
        sql_generator=testable_orchestrator.orchestrator.sql_generator,
        sql_validator=testable_orchestrator.orchestrator.sql_validator,
        repository=repository,
    )


@pytest_asyncio.fixture
async def tile_data_capability(testable_orchestrator):
    """Get TileDataCapability instance."""
    from src.ttyd.capabilities.tile_data_capability import TileDataCapability
    
    return TileDataCapability(
        session=testable_orchestrator.session,
        nats_service=testable_orchestrator.nats,
        openai_client=testable_orchestrator.openai,
        dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
    )


@pytest_asyncio.fixture
async def dashboard_data_capability(testable_orchestrator):
    """Get DashboardDataCapability instance."""
    from src.ttyd.capabilities.dashboard_data_capability import DashboardDataCapability
    
    return DashboardDataCapability(
        session=testable_orchestrator.session,
        nats_service=testable_orchestrator.nats,
        openai_client=testable_orchestrator.openai,
        dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
    )


@pytest_asyncio.fixture
async def rag_capability(testable_orchestrator):
    """Get RAGCapability instance."""
    from src.ttyd.capabilities.rag_capability import RAGCapability
    
    return RAGCapability(
        dashboard_tile_retriever=testable_orchestrator.orchestrator.dashboard_tile_retriever,
        schema_retriever=testable_orchestrator.orchestrator.schema_retriever,
        openai_client=testable_orchestrator.openai,
    )


@pytest_asyncio.fixture
async def simple_capability():
    """Get SimpleCapability instance."""
    from src.ttyd.capabilities.simple_capability import SimpleCapability
    return SimpleCapability()


# =============================================================================
# Intent Type Helper (avoids circular import in tests)
# =============================================================================

@pytest.fixture
def intent_type():
    """Get IntentType enum (avoids circular import issues)."""
    from src.ttyd.capabilities.base import IntentType
    return IntentType


# =============================================================================
# Artifact Collection
# =============================================================================

@pytest.fixture
def artifact_collector(request):
    """Fixture to collect and save artifacts for manual inspection."""
    from evals.artifacts import get_collector
    
    collector = get_collector()
    test_name = request.node.nodeid
    
    class TestArtifacts:
        def save_sql(self, sql: str, metadata: dict = None):
            """Save generated SQL as artifact."""
            collector.add_artifact(test_name, "sql", sql, metadata)
        
        def save_answer(self, answer: str, question: str = None, metadata: dict = None):
            """Save generated answer as artifact."""
            meta = metadata or {}
            if question:
                meta["question"] = question
            collector.add_artifact(test_name, "answer", answer, meta)
        
        def save_reasoning(self, reasoning: str, question: str, sql: str = None):
            """Save reasoning chain as artifact."""
            collector.add_artifact(test_name, "reasoning", reasoning, {"question": question, "sql": sql})
        
        def save_log(self, log: str):
            """Save execution log as artifact."""
            collector.add_artifact(test_name, "log", log)
    
    return TestArtifacts()


@pytest.fixture(autouse=True)
def auto_save_artifacts(request):
    """Automatically save artifacts after each test if results are available.
    
    This fixture captures SQL, answers, and reasoning from test results
    and saves them for manual inspection.
    """
    yield
    
    # After test completes, check if there are artifacts to save
    try:
        from evals.artifacts import get_collector
        collector = get_collector()
        test_name = request.node.nodeid
        
        # Check if test has any artifacts to save
        # (tests can set these via the artifact_collector fixture or directly)
        if hasattr(request.node, 'user_properties'):
            for key, value in request.node.user_properties:
                if key == 'sql':
                    collector.add_artifact(test_name, "sql", value, {})
                elif key == 'answer':
                    collector.add_artifact(test_name, "answer", value, {})
                elif key == 'reasoning':
                    collector.add_artifact(test_name, "reasoning", value, {})
    except Exception:
        pass  # Don't fail tests if artifact saving fails


# =============================================================================
# Performance Tracking Fixtures
# =============================================================================

@pytest.fixture(scope="session")
def perf_tracker():
    """Performance tracker for monitoring latency and cost."""
    from evals.perf_tracker import PerformanceTracker
    tracker = PerformanceTracker()
    yield tracker
    # Print summary at end of session
    if tracker.session_metrics.total_tests > 0:
        tracker.print_summary()
        tracker.save_report()


@pytest.fixture
def track_performance(perf_tracker, request):
    """Fixture to track individual test performance.
    
    Usage:
        def test_something(track_performance):
            with track_performance:
                result = await some_api_call()
    """
    test_name = request.node.name
    return perf_tracker.track(test_name)


def pytest_sessionfinish(session, exitstatus):
    """Save all artifacts after test session completes."""
    try:
        from evals.artifacts import get_collector, ARTIFACTS_DIR
        collector = get_collector()
        if collector.artifacts:
            collector.save_all()
            print(f"\nArtifacts saved to: {ARTIFACTS_DIR}")
    except ImportError:
        pass  # artifacts module not available
    
    # Save performance report
    try:
        from evals.perf_tracker import get_tracker
        tracker = get_tracker()
        if tracker.session_metrics.total_tests > 0:
            tracker.print_summary()
            report_path = tracker.save_report()
            print(f"Performance report saved to: {report_path}")
    except ImportError:
        pass  # perf_tracker module not available