"""
Functional tests for TTYD streaming endpoints.

These tests verify the streaming endpoints work correctly with mocked dependencies,
including proper session management to prevent connection pool exhaustion.
"""
import asyncio
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from contextlib import asynccontextmanager
from datetime import datetime, timezone, UTC

from src.models.sql_metric_value import MetricValue
from src.utils.auth import get_current_user


# Fixtures
@pytest.fixture
def mock_user():
    """Create a mock authenticated user"""
    user = MagicMock()
    user.id = "test-user-123"
    user.email = "test@example.com"
    user.access_token = "mock-access-token"
    user.organization_id = "test-org"
    return user


@pytest.fixture
def mock_thread():
    """Create a mock TTYD thread"""
    thread = MagicMock()
    thread.id = 1
    thread.user_id = "test-user-123"
    thread.title = "Test Thread"
    thread.summary = "Test summary"
    thread.created_at = datetime.now(UTC)
    thread.updated_at = datetime.now(UTC)
    return thread


@pytest.fixture
def mock_message():
    """Create a mock TTYD message with SQL"""
    message = MagicMock()
    message.id = 1
    message.thread_id = 1
    message.sql = "SELECT * FROM test_table LIMIT 10"
    message.role = "assistant"
    return message


@pytest.fixture
def mock_task_response():
    """Create a mock task response"""
    task = MagicMock()
    task.task_id = "task-123"
    task.status = MagicMock()
    task.status.value = "PENDING"
    return task


@pytest.fixture
def mock_metric_value():
    """Create a mock metric value (query result)"""
    return MetricValue(
        value={
            "columns": ["id", "name", "value"],
            "rows": [
                {"id": 1, "name": "Item 1", "value": 100},
                {"id": 2, "name": "Item 2", "value": 200},
            ]
        }
    )


@pytest.fixture
def app_with_mock_auth(mock_user):
    """Create app with mocked authentication"""
    from src.main import app

    async def mock_get_current_user():
        return mock_user

    app.dependency_overrides[get_current_user] = mock_get_current_user
    yield app
    app.dependency_overrides.clear()


class TestPreviewMessageDataEndpoint:
    """Functional tests for preview_message_data endpoint"""

    @pytest.mark.asyncio
    async def test_preview_returns_query_results(
        self, app_with_mock_auth, mock_thread, mock_message, mock_task_response, mock_metric_value
    ):
        """Test that preview endpoint returns query results correctly"""
        from httpx import ASGITransport, AsyncClient

        # Setup mock repository
        mock_repo = MagicMock()
        mock_repo.get_thread = AsyncMock(return_value=mock_thread)
        mock_repo.get_message = AsyncMock(return_value=mock_message)

        # Setup mock NATS service
        mock_nats_service = MagicMock()
        mock_nats_service.execute_query_task = AsyncMock(return_value=mock_task_response)

        # Setup mock tasks service - return result on first poll
        mock_tasks_service = MagicMock()
        mock_tasks_service.get_task_result = AsyncMock(return_value=mock_metric_value)

        @asynccontextmanager
        async def mock_session_context():
            yield AsyncMock()

        with patch('src.ttyd.routes.api.get_async_session_context', mock_session_context), \
             patch('src.ttyd.routes.api.get_nats_client', new_callable=AsyncMock), \
             patch('src.ttyd.routes.api.NATSService', return_value=mock_nats_service), \
             patch('src.ttyd.routes.api.TasksService', return_value=mock_tasks_service), \
             patch('src.ttyd.routes.api.TTYDRepository', return_value=mock_repo), \
             patch('src.ttyd.routes.api.asyncio.sleep', new_callable=AsyncMock):

            async with AsyncClient(
                transport=ASGITransport(app=app_with_mock_auth),
                base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ttyd/threads/1/messages/1/preview",
                    headers={"Authorization": "Bearer mock-token"}
                )

        # Verify response
        assert response.status_code == 200
        data = response.json()
        assert "columns" in data
        assert "data" in data
        assert data["columns"] == ["id", "name", "value"]
        assert len(data["data"]) == 2

    @pytest.mark.asyncio
    async def test_preview_validates_thread_ownership(
        self, app_with_mock_auth, mock_thread, mock_message
    ):
        """Test that preview endpoint validates thread belongs to user"""
        from httpx import ASGITransport, AsyncClient

        # Make thread belong to different user
        mock_thread.user_id = "different-user-456"

        mock_repo = MagicMock()
        mock_repo.get_thread = AsyncMock(return_value=mock_thread)

        @asynccontextmanager
        async def mock_session_context():
            yield AsyncMock()

        with patch('src.ttyd.routes.api.get_async_session_context', mock_session_context), \
             patch('src.ttyd.routes.api.TTYDRepository', return_value=mock_repo):

            async with AsyncClient(
                transport=ASGITransport(app=app_with_mock_auth),
                base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ttyd/threads/1/messages/1/preview",
                    headers={"Authorization": "Bearer mock-token"}
                )

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_preview_handles_message_without_sql(
        self, app_with_mock_auth, mock_thread, mock_message
    ):
        """Test that preview endpoint returns error when message has no SQL"""
        from httpx import ASGITransport, AsyncClient

        # Remove SQL from message
        mock_message.sql = None

        mock_repo = MagicMock()
        mock_repo.get_thread = AsyncMock(return_value=mock_thread)
        mock_repo.get_message = AsyncMock(return_value=mock_message)

        @asynccontextmanager
        async def mock_session_context():
            yield AsyncMock()

        with patch('src.ttyd.routes.api.get_async_session_context', mock_session_context), \
             patch('src.ttyd.routes.api.TTYDRepository', return_value=mock_repo):

            async with AsyncClient(
                transport=ASGITransport(app=app_with_mock_auth),
                base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ttyd/threads/1/messages/1/preview",
                    headers={"Authorization": "Bearer mock-token"}
                )

        assert response.status_code == 400
        assert "no sql" in response.json()["detail"].lower()


class TestStreamAnswerEndpoint:
    """Functional tests for stream_answer_from_question endpoint"""

    @pytest.mark.asyncio
    async def test_stream_answer_returns_sse_events(self, app_with_mock_auth):
        """Test that stream endpoint returns proper SSE events"""
        from httpx import ASGITransport, AsyncClient
        from src.ttyd.routes.api import get_ttyd_orchestrator, get_openai_client

        # Mock orchestrator that yields events
        mock_orchestrator = MagicMock()

        async def mock_streaming(user, organization, request):
            yield {"type": "thinking", "step_id": "intent", "label": "Analyzing", "status": "in_progress"}
            yield {"type": "thinking", "step_id": "intent", "label": "Analyzing", "status": "completed"}
            yield {"type": "done"}

        mock_orchestrator.ask_question_streaming = mock_streaming

        # Override dependencies
        app_with_mock_auth.dependency_overrides[get_ttyd_orchestrator] = lambda: mock_orchestrator
        app_with_mock_auth.dependency_overrides[get_openai_client] = lambda: MagicMock()

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app_with_mock_auth),
                base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ttyd/answer/stream",
                    json={"question": "What is the total?"},
                    headers={"Authorization": "Bearer mock-token"}
                )

            assert response.status_code == 200
            assert "text/event-stream" in response.headers["content-type"]

            # Parse SSE events
            events = []
            for line in response.text.split("\n"):
                if line.startswith("data: "):
                    events.append(json.loads(line[6:]))

            # Verify we got events including done
            assert len(events) >= 1
            assert any(e.get("type") == "done" for e in events)
        finally:
            # Clean up overrides
            app_with_mock_auth.dependency_overrides.pop(get_ttyd_orchestrator, None)
            app_with_mock_auth.dependency_overrides.pop(get_openai_client, None)


class TestSessionManagement:
    """Tests verifying proper session management in streaming endpoints"""

    @pytest.mark.asyncio
    async def test_preview_uses_multiple_short_lived_sessions(
        self, app_with_mock_auth, mock_thread, mock_message, mock_task_response, mock_metric_value
    ):
        """Verify preview endpoint uses short-lived sessions and releases them"""
        from httpx import ASGITransport, AsyncClient

        session_entries = []
        session_exits = []

        @asynccontextmanager
        async def tracking_session_context():
            session_entries.append(datetime.now(timezone.utc))
            yield AsyncMock()
            session_exits.append(datetime.now(timezone.utc))

        mock_repo = MagicMock()
        mock_repo.get_thread = AsyncMock(return_value=mock_thread)
        mock_repo.get_message = AsyncMock(return_value=mock_message)

        mock_nats_service = MagicMock()
        mock_nats_service.execute_query_task = AsyncMock(return_value=mock_task_response)

        mock_tasks_service = MagicMock()
        mock_tasks_service.get_task_result = AsyncMock(return_value=mock_metric_value)

        with patch('src.ttyd.routes.api.get_async_session_context', tracking_session_context), \
             patch('src.ttyd.routes.api.get_nats_client', new_callable=AsyncMock), \
             patch('src.ttyd.routes.api.NATSService', return_value=mock_nats_service), \
             patch('src.ttyd.routes.api.TasksService', return_value=mock_tasks_service), \
             patch('src.ttyd.routes.api.TTYDRepository', return_value=mock_repo), \
             patch('src.ttyd.routes.api.asyncio.sleep', new_callable=AsyncMock):

            async with AsyncClient(
                transport=ASGITransport(app=app_with_mock_auth),
                base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ttyd/threads/1/messages/1/preview",
                    headers={"Authorization": "Bearer mock-token"}
                )

        assert response.status_code == 200

        # Verify sessions were properly entered AND exited
        # At minimum: 1 for validation + 1 for polling
        assert len(session_entries) >= 2, f"Expected at least 2 session entries, got {len(session_entries)}"
        assert len(session_exits) >= 2, f"Expected at least 2 session exits, got {len(session_exits)}"
        # All sessions should be properly closed
        assert len(session_entries) == len(session_exits), \
            f"Session leak: {len(session_entries)} entries but {len(session_exits)} exits"

    @pytest.mark.asyncio
    async def test_preview_releases_sessions_between_polls(
        self, app_with_mock_auth, mock_thread, mock_message, mock_task_response
    ):
        """Verify sessions are released between poll iterations (no accumulation)"""
        from httpx import ASGITransport, AsyncClient

        max_concurrent_sessions = 0
        current_sessions = 0

        @asynccontextmanager
        async def tracking_session_context():
            nonlocal current_sessions, max_concurrent_sessions
            current_sessions += 1
            max_concurrent_sessions = max(max_concurrent_sessions, current_sessions)
            yield AsyncMock()
            current_sessions -= 1

        mock_repo = MagicMock()
        mock_repo.get_thread = AsyncMock(return_value=mock_thread)
        mock_repo.get_message = AsyncMock(return_value=mock_message)

        mock_nats_service = MagicMock()
        mock_nats_service.execute_query_task = AsyncMock(return_value=mock_task_response)

        # Return None first 2 times, then return result
        call_count = 0
        mock_metric = MetricValue(value={"columns": ["id"], "rows": [{"id": 1}]})

        async def mock_get_result(user, task_id):
            nonlocal call_count
            call_count += 1
            if call_count >= 3:
                return mock_metric
            return None

        mock_tasks_service = MagicMock()
        mock_tasks_service.get_task_result = mock_get_result

        with patch('src.ttyd.routes.api.get_async_session_context', tracking_session_context), \
             patch('src.ttyd.routes.api.get_nats_client', new_callable=AsyncMock), \
             patch('src.ttyd.routes.api.NATSService', return_value=mock_nats_service), \
             patch('src.ttyd.routes.api.TasksService', return_value=mock_tasks_service), \
             patch('src.ttyd.routes.api.TTYDRepository', return_value=mock_repo), \
             patch('src.ttyd.routes.api.asyncio.sleep', new_callable=AsyncMock):

            async with AsyncClient(
                transport=ASGITransport(app=app_with_mock_auth),
                base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ttyd/threads/1/messages/1/preview",
                    headers={"Authorization": "Bearer mock-token"}
                )

        assert response.status_code == 200

        # Key assertion: max concurrent sessions should be 1
        # This proves sessions are released between polls (not accumulated)
        assert max_concurrent_sessions == 1, \
            f"Expected max 1 concurrent session, got {max_concurrent_sessions}. " \
            f"Sessions are being accumulated instead of released between polls!"

        # Should have polled multiple times (1 validation + 3 polls)
        assert call_count >= 3, f"Expected at least 3 poll calls, got {call_count}"

        # All sessions should be closed at the end
        assert current_sessions == 0, f"Session leak: {current_sessions} sessions still open"
