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

# =============================================================================
# Datetime patching for database compatibility
# =============================================================================
# The application uses timezone-aware datetimes (datetime.now(timezone.utc)) but
# the SQLAlchemy models define naive datetime columns. This causes asyncpg to fail.
# This fixture patches datetime.now to return naive datetimes for DB compatibility.

from datetime import datetime as _original_datetime, timedelta, timezone
from unittest.mock import patch

class NaiveDatetime(_original_datetime):
    """A datetime class that returns naive datetimes for UTC timezone."""
    
    @classmethod
    def now(cls, tz=None):
        result = _original_datetime.now(tz)
        # If timezone-aware, convert to naive UTC
        if result.tzinfo is not None:
            # Convert to UTC and strip timezone
            result = result.replace(tzinfo=None)
        return result


@pytest.fixture(autouse=True)
def patch_datetime_for_db_compatibility():
    """Patch datetime.now to return naive datetimes for database compatibility."""
    with patch('src.services.service_tasks.datetime', NaiveDatetime), \
         patch('src.services.service_cache.datetime', NaiveDatetime):
        yield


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
    """Create a TestableTTYDOrchestrator for testing with MockNATSService."""
    from evals.component_evals.compat import TestableTTYDOrchestrator
    orchestrator = TestableTTYDOrchestrator(use_real_openai=True, use_real_nats=False)
    yield orchestrator
    await orchestrator.close()


@pytest_asyncio.fixture
async def testable_orchestrator_real_nats():
    """Create a TestableTTYDOrchestrator with real NATS for execution validation tests.
    
    This fixture requires:
    - NATS server running (NATS_URL env var)
    - PostgreSQL running (DATABASE_URL env var)
    - Mock Foundation running
    """
    from evals.component_evals.compat import TestableTTYDOrchestrator
    orchestrator = TestableTTYDOrchestrator(use_real_openai=True, use_real_nats=True)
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
    """Get SQL validator from orchestrator (uses MockNATSService)."""
    return testable_orchestrator.orchestrator.sql_validator


@pytest_asyncio.fixture
async def sql_validator_real_nats(testable_orchestrator_real_nats):
    """Get SQL validator with real NATS for execution validation tests."""
    return testable_orchestrator_real_nats.orchestrator.sql_validator


@pytest_asyncio.fixture
async def openai_client(testable_orchestrator):
    """Get OpenAI client from orchestrator."""
    return testable_orchestrator.openai


@pytest.fixture
def test_user():
    """Test user fixture."""
    from evals.component_evals.fixtures import get_test_user
    return get_test_user()


@pytest.fixture
def test_organization():
    """Test organization fixture."""
    from evals.component_evals.fixtures import get_test_organization
    return get_test_organization()


@pytest.fixture
def sample_mdl():
    """Sample MDL fixture."""
    from evals.component_evals.fixtures import get_sample_mdl
    return get_sample_mdl()


@pytest.fixture
def tile_context():
    """Tile context fixture."""
    from evals.component_evals.fixtures import get_tile_context
    return get_tile_context()


@pytest.fixture
def dashboard_context():
    """Dashboard context fixture."""
    from evals.component_evals.fixtures import get_dashboard_context
    return get_dashboard_context()


@pytest.fixture
def conversation_history():
    """Conversation history fixture."""
    from evals.component_evals.fixtures import get_conversation_history
    return get_conversation_history()


@pytest.fixture
def schema_context():
    """Schema context fixture (what SchemaRetriever returns)."""
    from evals.component_evals.fixtures import get_schema_context
    return get_schema_context()


@pytest_asyncio.fixture
async def setup_mdl_and_qdrant(testable_orchestrator, sample_mdl, test_organization):
    """Set up MDL and Qdrant for testing.
    
    This fixture manually sets up mock data in the InMemorySession and MockQdrantClient.
    It does NOT call ensure_mdl_indexed because that would try to connect to a real DB.
    """
    from evals.component_evals.fixtures import get_mock_table_points, get_mock_column_points
    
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
# Repository Fixtures
# =============================================================================

@pytest.fixture
def ttyd_repository():
    """Create TTYDRepository with mock session."""
    from evals.component_evals.compat import InMemorySession
    from src.ttyd.database.repository import TTYDRepository
    
    session = InMemorySession()
    return TTYDRepository(session)

