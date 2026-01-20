"""
Tests for ConversationService
"""

from datetime import datetime, UTC
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_conversations import Conversation, ConversationUpdate
from src.models.sql_conversation_messages import MessageRole
from src.models.sql_conversation_artifacts import ArtifactType
from src.services.service_conversation import ConversationService
from test.fixtures.conversation_fixtures import (
    authenticated_user,
    second_user,
    conversation_create_data,
    conversation_create_data_minimal,
    sample_conversation,
    user_message_create,
    assistant_message_create,
    sample_user_message,
    sample_assistant_message,
    sql_artifact_create,
    chart_artifact_create,
    sample_sql_artifact,
    sample_chart_artifact,
)


class TestConversationService:
    """Test suite for ConversationService"""

    @pytest.fixture
    def mock_session(self):
        """Mock database session"""
        session = AsyncMock(spec=AsyncSession)
        session.add = MagicMock()
        session.commit = AsyncMock()
        session.refresh = AsyncMock()
        session.execute = AsyncMock()
        return session

    @pytest.fixture
    def conversation_service(self, mock_session):
        """ConversationService instance with mocked session"""
        return ConversationService(mock_session)

    @pytest.mark.asyncio
    async def test_create_conversation(
        self, conversation_service, mock_session, authenticated_user, conversation_create_data
    ):
        """Test creating a new conversation"""
        # Act
        result = await conversation_service.create_conversation(
            user_id=authenticated_user.id,
            conversation_data=conversation_create_data,
        )

        # Assert
        assert result.user_id == authenticated_user.id
        assert result.dashboard_id == conversation_create_data.dashboard_id
        assert result.tile_id == conversation_create_data.tile_id
        assert result.title == conversation_create_data.title
        assert result.wren_thread_id == conversation_create_data.wren_thread_id

        # Verify session methods were called
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_conversation_minimal(
        self, conversation_service, mock_session, authenticated_user, conversation_create_data_minimal
    ):
        """Test creating a conversation with minimal data"""
        # Act
        result = await conversation_service.create_conversation(
            user_id=authenticated_user.id,
            conversation_data=conversation_create_data_minimal,
        )

        # Assert
        assert result.user_id == authenticated_user.id
        assert result.dashboard_id == conversation_create_data_minimal.dashboard_id
        assert result.tile_id is None
        assert result.title is None
        assert result.wren_thread_id is None

    @pytest.mark.asyncio
    async def test_get_conversation_by_id(
        self, conversation_service, mock_session, authenticated_user, sample_conversation
    ):
        """Test getting a conversation by ID"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_conversation
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.get_conversation_by_id(
            conversation_id=sample_conversation.id,
            user_id=authenticated_user.id,
        )

        # Assert
        assert result == sample_conversation
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_conversation_by_id_not_found(
        self, conversation_service, mock_session, authenticated_user
    ):
        """Test getting a non-existent conversation"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.get_conversation_by_id(
            conversation_id=999,
            user_id=authenticated_user.id,
        )

        # Assert
        assert result is None

    @pytest.mark.asyncio
    async def test_get_conversation_by_id_wrong_user(
        self, conversation_service, mock_session, second_user, sample_conversation
    ):
        """Test getting a conversation with wrong user (access control)"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None  # Should not return for different user
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.get_conversation_by_id(
            conversation_id=sample_conversation.id,
            user_id=second_user.id,
        )

        # Assert
        assert result is None

    @pytest.mark.asyncio
    async def test_get_conversations_by_user(
        self, conversation_service, mock_session, authenticated_user, sample_conversation
    ):
        """Test getting all conversations for a user"""
        # Arrange
        conversations = [sample_conversation]
        mock_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = conversations
        mock_result.scalars.return_value = mock_scalars
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.get_conversations_by_user(
            user_id=authenticated_user.id,
        )

        # Assert
        assert len(result) == 1
        assert result[0] == sample_conversation

    @pytest.mark.asyncio
    async def test_get_conversations_by_user_with_filters(
        self, conversation_service, mock_session, authenticated_user, sample_conversation
    ):
        """Test getting conversations with dashboard and tile filters"""
        # Arrange
        conversations = [sample_conversation]
        mock_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = conversations
        mock_result.scalars.return_value = mock_scalars
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.get_conversations_by_user(
            user_id=authenticated_user.id,
            dashboard_id=1,
            tile_id=1,
            limit=10,
            offset=0,
        )

        # Assert
        assert len(result) == 1
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_conversation(
        self, conversation_service, mock_session, authenticated_user, sample_conversation
    ):
        """Test updating a conversation"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_conversation
        mock_session.execute.return_value = mock_result

        update_data = ConversationUpdate(
            title="Updated Title",
            wren_thread_id="new-thread-id",
        )

        # Act
        result = await conversation_service.update_conversation(
            conversation_id=sample_conversation.id,
            user_id=authenticated_user.id,
            update_data=update_data,
        )

        # Assert
        assert result is not None
        assert result.title == "Updated Title"
        assert result.wren_thread_id == "new-thread-id"
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_conversation_not_found(
        self, conversation_service, mock_session, authenticated_user
    ):
        """Test updating a non-existent conversation"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        update_data = ConversationUpdate(title="Updated Title")

        # Act
        result = await conversation_service.update_conversation(
            conversation_id=999,
            user_id=authenticated_user.id,
            update_data=update_data,
        )

        # Assert
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_conversation(
        self, conversation_service, mock_session, authenticated_user, sample_conversation
    ):
        """Test soft deleting a conversation"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_conversation
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.delete_conversation(
            conversation_id=sample_conversation.id,
            user_id=authenticated_user.id,
        )

        # Assert
        assert result is True
        assert sample_conversation.deleted_at is not None
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_conversation_not_found(
        self, conversation_service, mock_session, authenticated_user
    ):
        """Test deleting a non-existent conversation"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.delete_conversation(
            conversation_id=999,
            user_id=authenticated_user.id,
        )

        # Assert
        assert result is False

    @pytest.mark.asyncio
    async def test_add_message(
        self, conversation_service, mock_session, authenticated_user,
        sample_conversation, user_message_create
    ):
        """Test adding a message to a conversation"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_conversation
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.add_message(
            conversation_id=sample_conversation.id,
            user_id=authenticated_user.id,
            message_data=user_message_create,
        )

        # Assert
        assert result is not None
        assert result.conversation_id == sample_conversation.id
        assert result.role == MessageRole.USER
        assert result.content == user_message_create.content
        mock_session.add.assert_called()
        mock_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_add_message_to_nonexistent_conversation(
        self, conversation_service, mock_session, authenticated_user, user_message_create
    ):
        """Test adding a message to non-existent conversation"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.add_message(
            conversation_id=999,
            user_id=authenticated_user.id,
            message_data=user_message_create,
        )

        # Assert
        assert result is None

    @pytest.mark.asyncio
    async def test_add_artifact(
        self, conversation_service, mock_session, authenticated_user,
        sample_conversation, sql_artifact_create
    ):
        """Test adding an artifact to a conversation"""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_conversation
        mock_session.execute.return_value = mock_result

        # Act
        result = await conversation_service.add_artifact(
            conversation_id=sample_conversation.id,
            user_id=authenticated_user.id,
            artifact_data=sql_artifact_create,
        )

        # Assert
        assert result is not None
        assert result.conversation_id == sample_conversation.id
        assert result.artifact_type == ArtifactType.SQL_QUERY
        assert result.title == sql_artifact_create.title
        mock_session.add.assert_called()
        mock_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_get_conversation_messages(
        self, conversation_service, mock_session, authenticated_user,
        sample_conversation, sample_user_message, sample_assistant_message
    ):
        """Test getting all messages for a conversation"""
        # Arrange
        mock_get_result = MagicMock()
        mock_get_result.scalar_one_or_none.return_value = sample_conversation

        messages = [sample_user_message, sample_assistant_message]
        mock_messages_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = messages
        mock_messages_result.scalars.return_value = mock_scalars

        mock_session.execute.side_effect = [mock_get_result, mock_messages_result]

        # Act
        result = await conversation_service.get_conversation_messages(
            conversation_id=sample_conversation.id,
            user_id=authenticated_user.id,
        )

        # Assert
        assert len(result) == 2
        assert result[0] == sample_user_message
        assert result[1] == sample_assistant_message

    @pytest.mark.asyncio
    async def test_get_conversation_artifacts(
        self, conversation_service, mock_session, authenticated_user,
        sample_conversation, sample_sql_artifact, sample_chart_artifact
    ):
        """Test getting all artifacts for a conversation"""
        # Arrange
        mock_get_result = MagicMock()
        mock_get_result.scalar_one_or_none.return_value = sample_conversation

        artifacts = [sample_sql_artifact, sample_chart_artifact]
        mock_artifacts_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = artifacts
        mock_artifacts_result.scalars.return_value = mock_scalars

        mock_session.execute.side_effect = [mock_get_result, mock_artifacts_result]

        # Act
        result = await conversation_service.get_conversation_artifacts(
            conversation_id=sample_conversation.id,
            user_id=authenticated_user.id,
        )

        # Assert
        assert len(result) == 2
        assert result[0] == sample_sql_artifact
        assert result[1] == sample_chart_artifact

    @pytest.mark.asyncio
    async def test_build_conversation_response(
        self, conversation_service, sample_conversation,
        sample_user_message, sample_assistant_message,
        sample_sql_artifact
    ):
        """Test building a conversation response"""
        # Arrange
        sample_conversation.messages = [sample_user_message, sample_assistant_message]
        sample_conversation.artifacts = [sample_sql_artifact]

        # Act
        result = await conversation_service.build_conversation_response(sample_conversation)

        # Assert
        assert result.id == sample_conversation.id
        assert result.user_id == sample_conversation.user_id
        assert result.dashboard_id == sample_conversation.dashboard_id
        assert result.message_count == 2
        assert result.artifact_count == 1

    @pytest.mark.asyncio
    async def test_build_conversation_detail_response(
        self, conversation_service, sample_conversation,
        sample_user_message, sample_assistant_message,
        sample_sql_artifact, sample_chart_artifact
    ):
        """Test building a detailed conversation response"""
        # Arrange
        sample_conversation.messages = [sample_user_message, sample_assistant_message]
        sample_conversation.artifacts = [sample_sql_artifact, sample_chart_artifact]

        # Act
        result = await conversation_service.build_conversation_detail_response(sample_conversation)

        # Assert
        assert result.id == sample_conversation.id
        assert result.message_count == 2
        assert result.artifact_count == 2
        assert len(result.messages) == 2
        assert len(result.artifacts) == 2
        assert result.messages[0].role == MessageRole.USER
        assert result.messages[1].role == MessageRole.ASSISTANT
        assert result.artifacts[0].artifact_type == ArtifactType.SQL_QUERY
        assert result.artifacts[1].artifact_type == ArtifactType.CHART
