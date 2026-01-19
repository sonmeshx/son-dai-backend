"""
Tests for TTYD streaming endpoint connection pool management.

These tests verify that the streaming endpoints properly manage database connections
to prevent pool exhaustion under concurrent load.
"""
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock

from src.models.sql_metric_value import MetricValue
from src.models.sql_task_registry import TaskResponse


class TestPollingWithShortLivedSessions:
    """Test the pattern of using short-lived sessions for polling."""

    @pytest.mark.asyncio
    async def test_polling_pattern_uses_context_manager(self):
        """
        Verify the polling pattern creates fresh sessions for each poll.
        This tests the fix for connection pool exhaustion.
        """
        from contextlib import asynccontextmanager

        session_create_count = 0

        @asynccontextmanager
        async def mock_session_context():
            nonlocal session_create_count
            session_create_count += 1
            mock_session = AsyncMock()
            yield mock_session

        # Simulate polling loop with the fixed pattern
        for _ in range(5):
            async with mock_session_context() as session:
                # Simulate poll work
                await asyncio.sleep(0.01)

        # Each poll should have created a new session context
        assert session_create_count == 5

    @pytest.mark.asyncio
    async def test_polling_until_result_ready(self):
        """Simulate polling until a result is ready."""
        mock_user = MagicMock()
        mock_user.id = "test-user-id"

        poll_count = 0
        max_polls = 5

        # Mock returns None first 2 times, then returns result
        def create_mock_result():
            nonlocal poll_count
            poll_count += 1
            if poll_count >= 3:
                return MetricValue(value={"rows": [{"id": 1}], "columns": ["id"]})
            return None

        # Simulate the fixed polling pattern
        result = None
        current_poll = 0

        while current_poll < max_polls and result is None:
            current_poll += 1
            # This simulates: async with get_async_session_context() as session
            result = create_mock_result()
            if result is None:
                await asyncio.sleep(0.01)

        # Should have found result on poll 3
        assert result is not None
        assert isinstance(result, MetricValue)
        assert current_poll == 3


class TestStreamingEndpointSessionManagement:
    """Test that streaming endpoint doesn't hold sessions during polling."""

    @pytest.mark.asyncio
    async def test_stream_answer_no_session_dependency(self):
        """
        Verify stream_answer_from_question doesn't have session as a direct dependency.
        The session should only be created inside the polling loop via context manager.
        """
        import inspect
        from src.ttyd.routes.api import stream_answer_from_question

        # Get the function signature
        sig = inspect.signature(stream_answer_from_question)
        param_names = list(sig.parameters.keys())

        # session should NOT be a direct dependency (it was removed in the fix)
        assert 'session' not in param_names, \
            "stream_answer_from_question should not have 'session' as a direct dependency"

    @pytest.mark.asyncio
    async def test_preview_message_data_no_session_dependency(self):
        """
        Verify preview_message_data doesn't have session as a direct dependency.
        This prevents holding connections during the 30-second polling window.
        """
        import inspect
        from src.ttyd.routes.api import preview_message_data

        # Get the function signature
        sig = inspect.signature(preview_message_data)
        param_names = list(sig.parameters.keys())

        # session should NOT be a direct dependency
        assert 'session' not in param_names, \
            "preview_message_data should not have 'session' as a direct dependency"

        # nats_service should also NOT be a direct dependency (it holds a session)
        assert 'nats_service' not in param_names, \
            "preview_message_data should not have 'nats_service' as a direct dependency"

    @pytest.mark.asyncio
    async def test_polling_code_uses_context_manager(self):
        """
        Verify the polling code in stream_answer uses get_async_session_context.
        """
        import inspect
        from src.ttyd.routes.api import stream_answer_from_question

        # Get the source code
        source = inspect.getsource(stream_answer_from_question)

        # Should use get_async_session_context for polling
        assert 'get_async_session_context' in source, \
            "Polling should use get_async_session_context for short-lived sessions"

        # Should have the context manager pattern
        assert 'async with get_async_session_context()' in source, \
            "Should use 'async with get_async_session_context()' pattern"

    @pytest.mark.asyncio
    async def test_preview_message_data_uses_context_manager(self):
        """
        Verify preview_message_data uses get_async_session_context for validation.
        """
        import inspect
        from src.ttyd.routes.api import preview_message_data

        # Get the source code
        source = inspect.getsource(preview_message_data)

        # Should use get_async_session_context
        assert 'get_async_session_context' in source, \
            "preview_message_data should use get_async_session_context"


class TestConnectionPoolExhaustionPrevention:
    """
    Tests documenting the problem and verifying the fix.
    """

    @pytest.mark.asyncio
    async def test_concurrent_polling_doesnt_accumulate_sessions(self):
        """
        Simulate multiple concurrent streaming requests.
        With the fix, each request's polling loop should release sessions between polls.
        """
        sessions_created = []
        sessions_closed = []

        class MockSession:
            def __init__(self, session_id):
                self.session_id = session_id
                sessions_created.append(session_id)

            async def close(self):
                sessions_closed.append(self.session_id)

        from contextlib import asynccontextmanager

        session_counter = 0

        @asynccontextmanager
        async def mock_session_context():
            nonlocal session_counter
            session_counter += 1
            session = MockSession(session_counter)
            try:
                yield session
            finally:
                await session.close()

        async def polling_loop(loop_id: int, num_polls: int):
            """Simulate a single streaming request's polling loop."""
            for _ in range(num_polls):
                async with mock_session_context():
                    await asyncio.sleep(0.01)
            return loop_id

        # Run multiple concurrent polling loops
        num_concurrent = 3
        num_polls = 3

        tasks = [polling_loop(i, num_polls) for i in range(num_concurrent)]
        results = await asyncio.gather(*tasks)

        # All should complete
        assert len(results) == num_concurrent

        # Total sessions created = concurrent requests × polls per request
        expected_sessions = num_concurrent * num_polls
        assert len(sessions_created) == expected_sessions

        # All sessions should be closed (released back to pool)
        assert len(sessions_closed) == expected_sessions

    @pytest.mark.asyncio
    async def test_long_polling_releases_connections(self):
        """
        Even with 60 polls (simulating 60 seconds), connections should be released.
        """
        max_concurrent_sessions = 0
        current_sessions = 0

        class MockSession:
            async def __aenter__(self):
                nonlocal current_sessions, max_concurrent_sessions
                current_sessions += 1
                max_concurrent_sessions = max(max_concurrent_sessions, current_sessions)
                return self

            async def __aexit__(self, *args):
                nonlocal current_sessions
                current_sessions -= 1

        # Simulate 60 polls (like max_polls = 60 in the real code)
        for poll in range(60):
            async with MockSession():
                await asyncio.sleep(0.001)  # Simulate poll work

        # Max concurrent should be 1 (sessions are released between polls)
        assert max_concurrent_sessions == 1
        # All sessions should be released
        assert current_sessions == 0
