"""
Simplified API tests for conversation endpoints using direct imports
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from src.routes.conversations import (
    create_conversation,
    get_conversations,
    get_conversation,
    update_conversation,
    delete_conversation,
    add_message_to_conversation,
    get_conversation_messages,
    add_artifact_to_conversation,
    get_conversation_artifacts,
)
from src.models.sql_conversations import ConversationCreate, ConversationUpdate
from src.models.sql_conversation_messages import ConversationMessageCreate, MessageRole
from src.models.sql_conversation_artifacts import ConversationArtifactCreate, ArtifactType
from test.fixtures.conversation_fixtures import (
    authenticated_user,
    sample_conversation,
    sample_user_message,
    sample_assistant_message,
    sample_sql_artifact,
)


@pytest.mark.asyncio
class TestConversationEndpoints:
    """Test suite for conversation API endpoint functions"""

    @pytest.fixture
    def mock_session(self):
        """Mock database session"""
        return AsyncMock()

    @pytest.mark.asyncio
    async def test_create_conversation_endpoint(
        self, mock_session, authenticated_user
    ):
        """Test create_conversation endpoint function"""
        # Arrange
        conversation_data = ConversationCreate(
            dashboard_id=1,
            tile_id=1,
            title="Test Conversation",
            wren_thread_id="thread-123",
        )

        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_conv = MagicMock()
            mock_conv.id = 1
            mock_conv.user_id = authenticated_user.id

            mock_service.create_conversation = AsyncMock(return_value=mock_conv)
            mock_response = MagicMock(
                id=1,
                user_id=authenticated_user.id,
                dashboard_id=1,
                tile_id=1,
                title="Test Conversation",
            )
            mock_service.build_conversation_response = AsyncMock(return_value=mock_response)

            # Act
            result = await create_conversation(
                conversation_data, mock_session, authenticated_user
            )

            # Assert
            assert result.id == 1
            assert result.user_id == authenticated_user.id
            assert result.dashboard_id == 1
            mock_service.create_conversation.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_conversations_endpoint(
        self, mock_session, authenticated_user
    ):
        """Test get_conversations endpoint function"""
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.get_conversations_by_user = AsyncMock(return_value=[])
            mock_service.build_conversation_response = AsyncMock()

            # Act
            result = await get_conversations(
                mock_session, authenticated_user
            )

            # Assert
            assert isinstance(result, list)
            mock_service.get_conversations_by_user.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_conversation_endpoint(
        self, mock_session, authenticated_user, sample_conversation
    ):
        """Test get_conversation endpoint function"""
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.get_conversation_by_id = AsyncMock(return_value=sample_conversation)

            mock_detail = MagicMock(
                id=1,
                messages=[],
                artifacts=[],
            )
            mock_service.build_conversation_detail_response = AsyncMock(
                return_value=mock_detail
            )

            # Act
            result = await get_conversation(1, mock_session, authenticated_user)

            # Assert
            assert result.id == 1
            mock_service.get_conversation_by_id.assert_called_once_with(
                conversation_id=1, user_id=authenticated_user.id
            )

    @pytest.mark.asyncio
    async def test_get_conversation_not_found(
        self, mock_session, authenticated_user
    ):
        """Test get_conversation with non-existent ID"""
        from fastapi import HTTPException

        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.get_conversation_by_id = AsyncMock(return_value=None)

            # Act & Assert
            with pytest.raises(HTTPException) as exc_info:
                await get_conversation(999, mock_session, authenticated_user)

            assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_update_conversation_endpoint(
        self, mock_session, authenticated_user, sample_conversation
    ):
        """Test update_conversation endpoint function"""
        update_data = ConversationUpdate(
            title="Updated Title",
            wren_thread_id="new-thread",
        )

        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            sample_conversation.title = "Updated Title"
            mock_service.update_conversation = AsyncMock(return_value=sample_conversation)

            mock_response = MagicMock(
                id=1,
                title="Updated Title",
                wren_thread_id="new-thread",
            )
            mock_service.build_conversation_response = AsyncMock(return_value=mock_response)

            # Act
            result = await update_conversation(
                1, update_data, mock_session, authenticated_user
            )

            # Assert
            assert result.title == "Updated Title"

    @pytest.mark.asyncio
    async def test_delete_conversation_endpoint(
        self, mock_session, authenticated_user
    ):
        """Test delete_conversation endpoint function"""
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.delete_conversation = AsyncMock(return_value=True)

            # Act
            result = await delete_conversation(1, mock_session, authenticated_user)

            # Assert
            assert result is None  # Returns None for 204 status
            mock_service.delete_conversation.assert_called_once()

    @pytest.mark.asyncio
    async def test_add_message_endpoint(
        self, mock_session, authenticated_user, sample_user_message
    ):
        """Test add_message_to_conversation endpoint function"""
        message_data = ConversationMessageCreate(
            conversation_id=1,
            role=MessageRole.USER,
            content="Test question",
            meta={},
        )

        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.add_message = AsyncMock(return_value=sample_user_message)

            # Act
            result = await add_message_to_conversation(
                1, message_data, mock_session, authenticated_user
            )

            # Assert
            assert result.conversation_id == 1
            assert result.role == MessageRole.USER

    @pytest.mark.asyncio
    async def test_get_messages_endpoint(
        self, mock_session, authenticated_user, sample_user_message, sample_assistant_message
    ):
        """Test get_conversation_messages endpoint function"""
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            messages = [sample_user_message, sample_assistant_message]
            mock_service.get_conversation_messages = AsyncMock(return_value=messages)

            # Act
            result = await get_conversation_messages(1, mock_session, authenticated_user)

            # Assert
            assert len(result) == 2
            assert result[0].role == MessageRole.USER
            assert result[1].role == MessageRole.ASSISTANT

    @pytest.mark.asyncio
    async def test_add_artifact_endpoint(
        self, mock_session, authenticated_user, sample_sql_artifact
    ):
        """Test add_artifact_to_conversation endpoint function"""
        artifact_data = ConversationArtifactCreate(
            conversation_id=1,
            message_id=2,
            artifact_type=ArtifactType.SQL_QUERY,
            title="Test Query",
            content="SELECT * FROM test",
        )

        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            mock_service.add_artifact = AsyncMock(return_value=sample_sql_artifact)

            # Act
            result = await add_artifact_to_conversation(
                1, artifact_data, mock_session, authenticated_user
            )

            # Assert
            assert result.conversation_id == 1
            assert result.artifact_type == ArtifactType.SQL_QUERY

    @pytest.mark.asyncio
    async def test_get_artifacts_endpoint(
        self, mock_session, authenticated_user, sample_sql_artifact
    ):
        """Test get_conversation_artifacts endpoint function"""
        with patch("src.routes.conversations.ConversationService") as MockService:
            mock_service = MockService.return_value
            artifacts = [sample_sql_artifact]
            mock_service.get_conversation_artifacts = AsyncMock(return_value=artifacts)

            # Act
            result = await get_conversation_artifacts(1, mock_session, authenticated_user)

            # Assert
            assert len(result) == 1
            assert result[0].artifact_type == ArtifactType.SQL_QUERY
