"""
API tests for conversation endpoints
"""

import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, patch, MagicMock

from src.models.sql_conversation_messages import MessageRole
from src.models.sql_conversation_artifacts import ArtifactType
from test.fixtures.conversation_fixtures import (
    authenticated_user,
    conversation_create_data,
    sample_conversation,
    user_message_create,
    assistant_message_create,
    sql_artifact_create,
    chart_artifact_create,
    sample_user_message,
    sample_assistant_message,
    sample_sql_artifact,
)


@pytest.mark.asyncio
class TestConversationAPI:
    """Test suite for conversation API endpoints"""

    @pytest.fixture
    def mock_auth(self, authenticated_user):
        """Mock authentication"""
        with patch("src.routes.conversations.CurrentUser", authenticated_user):
            yield

    @pytest.mark.asyncio
    async def test_create_conversation(self, client: AsyncClient, mock_auth, authenticated_user):
        """Test POST /api/v1/conversations - Create conversation"""
        # Arrange
        payload = {
            "dashboard_id": 1,
            "tile_id": 1,
            "title": "Test Conversation",
            "wren_thread_id": "wren-thread-123",
        }

        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_conversation = MagicMock()
            mock_conversation.id = 1
            mock_conversation.user_id = authenticated_user.id
            mock_conversation.dashboard_id = 1
            mock_conversation.tile_id = 1
            mock_conversation.title = "Test Conversation"
            mock_conversation.wren_thread_id = "wren-thread-123"
            mock_conversation.deleted_at = None

            mock_service.create_conversation = AsyncMock(return_value=mock_conversation)
            mock_service.build_conversation_response = AsyncMock(return_value=MagicMock(
                id=1,
                user_id=authenticated_user.id,
                dashboard_id=1,
                tile_id=1,
                title="Test Conversation",
                wren_thread_id="wren-thread-123",
                deleted_at=None,
                created_at="2024-01-01T00:00:00",
                updated_at="2024-01-01T00:00:00",
                message_count=0,
                artifact_count=0,
            ))

            # Act
            response = await client.post("/api/v1/conversations", json=payload)

            # Assert
            assert response.status_code == 201
            data = response.json()
            assert data["dashboard_id"] == 1
            assert data["title"] == "Test Conversation"

    @pytest.mark.asyncio
    async def test_get_conversations(self, client: AsyncClient, mock_auth, authenticated_user):
        """Test GET /api/v1/conversations - List conversations"""
        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_conversations = [MagicMock()]

            mock_response = MagicMock(
                id=1,
                user_id=authenticated_user.id,
                dashboard_id=1,
                tile_id=1,
                title="Test Conversation",
                created_at="2024-01-01T00:00:00",
                updated_at="2024-01-01T00:00:00",
                message_count=2,
                artifact_count=1,
            )

            mock_service.get_conversations_by_user = AsyncMock(return_value=mock_conversations)
            mock_service.build_conversation_response = AsyncMock(return_value=mock_response)

            # Act
            response = await client.get("/api/v1/conversations")

            # Assert
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
            assert len(data) == 1
            assert data[0]["id"] == 1

    @pytest.mark.asyncio
    async def test_get_conversations_with_filters(
        self, client: AsyncClient, mock_auth, authenticated_user
    ):
        """Test GET /api/v1/conversations with filters"""
        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.get_conversations_by_user = AsyncMock(return_value=[])
            mock_service.build_conversation_response = AsyncMock(return_value=None)

            # Act
            response = await client.get(
                "/api/v1/conversations",
                params={"dashboard_id": 1, "tile_id": 1, "limit": 10, "offset": 0}
            )

            # Assert
            assert response.status_code == 200
            mock_service.get_conversations_by_user.assert_called_once()
            call_kwargs = mock_service.get_conversations_by_user.call_args.kwargs
            assert call_kwargs["dashboard_id"] == 1
            assert call_kwargs["tile_id"] == 1
            assert call_kwargs["limit"] == 10
            assert call_kwargs["offset"] == 0

    @pytest.mark.asyncio
    async def test_get_conversation_by_id(
        self, client: AsyncClient, mock_auth, authenticated_user, sample_conversation
    ):
        """Test GET /api/v1/conversations/{id} - Get conversation detail"""
        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.get_conversation_by_id = AsyncMock(return_value=sample_conversation)

            mock_detail_response = MagicMock(
                id=1,
                user_id=authenticated_user.id,
                dashboard_id=1,
                title="Test Conversation",
                messages=[],
                artifacts=[],
                message_count=0,
                artifact_count=0,
            )
            mock_service.build_conversation_detail_response = AsyncMock(
                return_value=mock_detail_response
            )

            # Act
            response = await client.get("/api/v1/conversations/1")

            # Assert
            assert response.status_code == 200
            data = response.json()
            assert data["id"] == 1

    @pytest.mark.asyncio
    async def test_get_conversation_not_found(
        self, client: AsyncClient, mock_auth, authenticated_user
    ):
        """Test GET /api/v1/conversations/{id} - Not found"""
        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.get_conversation_by_id = AsyncMock(return_value=None)

            # Act
            response = await client.get("/api/v1/conversations/999")

            # Assert
            assert response.status_code == 404
            data = response.json()
            assert "not found" in data["detail"].lower()

    @pytest.mark.asyncio
    async def test_update_conversation(
        self, client: AsyncClient, mock_auth, authenticated_user, sample_conversation
    ):
        """Test PUT /api/v1/conversations/{id} - Update conversation"""
        # Arrange
        payload = {"title": "Updated Title", "wren_thread_id": "new-thread-id"}

        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            sample_conversation.title = "Updated Title"
            sample_conversation.wren_thread_id = "new-thread-id"

            mock_service.update_conversation = AsyncMock(return_value=sample_conversation)
            mock_service.build_conversation_response = AsyncMock(return_value=MagicMock(
                id=1,
                title="Updated Title",
                wren_thread_id="new-thread-id",
            ))

            # Act
            response = await client.put("/api/v1/conversations/1", json=payload)

            # Assert
            assert response.status_code == 200
            data = response.json()
            assert data["title"] == "Updated Title"
            assert data["wren_thread_id"] == "new-thread-id"

    @pytest.mark.asyncio
    async def test_delete_conversation(self, client: AsyncClient, mock_auth, authenticated_user):
        """Test DELETE /api/v1/conversations/{id} - Delete conversation"""
        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.delete_conversation = AsyncMock(return_value=True)

            # Act
            response = await client.delete("/api/v1/conversations/1")

            # Assert
            assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_delete_conversation_not_found(
        self, client: AsyncClient, mock_auth, authenticated_user
    ):
        """Test DELETE /api/v1/conversations/{id} - Not found"""
        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.delete_conversation = AsyncMock(return_value=False)

            # Act
            response = await client.delete("/api/v1/conversations/999")

            # Assert
            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_add_message_to_conversation(
        self, client: AsyncClient, mock_auth, authenticated_user, sample_user_message
    ):
        """Test POST /api/v1/conversations/{id}/messages - Add message"""
        # Arrange
        payload = {
            "conversation_id": 1,  # Will be overridden by path param
            "role": "user",
            "content": "What is the total revenue?",
            "meta": {"context": "dashboard"},
        }

        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.add_message = AsyncMock(return_value=sample_user_message)

            # Act
            response = await client.post("/api/v1/conversations/1/messages", json=payload)

            # Assert
            assert response.status_code == 201
            data = response.json()
            assert data["conversation_id"] == 1
            assert data["role"] == "user"
            assert data["content"] == sample_user_message.content

    @pytest.mark.asyncio
    async def test_get_conversation_messages(
        self, client: AsyncClient, mock_auth, authenticated_user,
        sample_user_message, sample_assistant_message
    ):
        """Test GET /api/v1/conversations/{id}/messages - Get messages"""
        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            messages = [sample_user_message, sample_assistant_message]
            mock_service.get_conversation_messages = AsyncMock(return_value=messages)

            # Act
            response = await client.get("/api/v1/conversations/1/messages")

            # Assert
            assert response.status_code == 200
            data = response.json()
            assert len(data) == 2
            assert data[0]["role"] == "user"
            assert data[1]["role"] == "assistant"

    @pytest.mark.asyncio
    async def test_add_artifact_to_conversation(
        self, client: AsyncClient, mock_auth, authenticated_user, sample_sql_artifact
    ):
        """Test POST /api/v1/conversations/{id}/artifacts - Add artifact"""
        # Arrange
        payload = {
            "conversation_id": 1,
            "message_id": 2,
            "artifact_type": "sql_query",
            "title": "Revenue Query",
            "content": "SELECT SUM(revenue) FROM sales",
            "data": {"execution_time_ms": 45},
            "meta": {"database": "analytics"},
        }

        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.add_artifact = AsyncMock(return_value=sample_sql_artifact)

            # Act
            response = await client.post("/api/v1/conversations/1/artifacts", json=payload)

            # Assert
            assert response.status_code == 201
            data = response.json()
            assert data["conversation_id"] == 1
            assert data["artifact_type"] == "sql_query"

    @pytest.mark.asyncio
    async def test_get_conversation_artifacts(
        self, client: AsyncClient, mock_auth, authenticated_user, sample_sql_artifact
    ):
        """Test GET /api/v1/conversations/{id}/artifacts - Get artifacts"""
        # Mock the service layer
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            artifacts = [sample_sql_artifact]
            mock_service.get_conversation_artifacts = AsyncMock(return_value=artifacts)

            # Act
            response = await client.get("/api/v1/conversations/1/artifacts")

            # Assert
            assert response.status_code == 200
            data = response.json()
            assert len(data) == 1
            assert data[0]["artifact_type"] == "sql_query"

    @pytest.mark.asyncio
    async def test_create_conversation_validation_error(
        self, client: AsyncClient, mock_auth
    ):
        """Test POST /api/v1/conversations - Validation error"""
        # Arrange - missing required dashboard_id
        payload = {
            "title": "Test",
        }

        # Act
        response = await client.post("/api/v1/conversations", json=payload)

        # Assert
        assert response.status_code == 422  # Validation error

    @pytest.mark.asyncio
    async def test_add_message_validation_error(self, client: AsyncClient, mock_auth):
        """Test POST /api/v1/conversations/{id}/messages - Validation error"""
        # Arrange - missing required fields
        payload = {
            "role": "user",
            # Missing content
        }

        # Act
        response = await client.post("/api/v1/conversations/1/messages", json=payload)

        # Assert
        assert response.status_code == 422  # Validation error
