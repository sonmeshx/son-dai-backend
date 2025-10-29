import logging
from datetime import datetime, UTC
from typing import List, Optional

from sqlalchemy import and_, desc, select, func
from sqlalchemy.orm import selectinload

from ..db.database import BaseRepository, DbSessionDep
from ..models.sql_conversations import (
    Conversation,
    ConversationCreate,
    ConversationUpdate,
    ConversationResponse,
    ConversationDetailResponse,
)
from ..models.sql_conversation_messages import (
    ConversationMessage,
    ConversationMessageCreate,
    ConversationMessageResponse,
    MessageRole,
)
from ..models.sql_conversation_artifacts import (
    ConversationArtifact,
    ConversationArtifactCreate,
    ConversationArtifactResponse,
)
from ..models.common import get_current_datetime
from ..utils.utils import serialize_datetime

logger = logging.getLogger(__name__)


class ConversationService(BaseRepository):
    """Service for conversation operations"""

    async def create_conversation(
        self,
        user_id: int,
        conversation_data: ConversationCreate,
    ) -> Conversation:
        """Create a new conversation"""
        conversation = Conversation(
            user_id=user_id,
            dashboard_id=conversation_data.dashboard_id,
            tile_id=conversation_data.tile_id,
            title=conversation_data.title,
            wren_thread_id=conversation_data.wren_thread_id,
        )

        self.session.add(conversation)
        await self.session.commit()
        await self.session.refresh(conversation)

        logger.info(
            f"Created conversation {conversation.id} for user {user_id} "
            f"on dashboard {conversation_data.dashboard_id}"
        )

        return conversation

    async def get_conversation_by_id(
        self, conversation_id: int, user_id: int
    ) -> Optional[Conversation]:
        """Get a conversation by ID (with user ownership check)"""
        stmt = (
            select(Conversation)
            .where(
                and_(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id,
                    Conversation.deleted_at.is_(None),
                )
            )
            .options(
                selectinload(Conversation.messages),
                selectinload(Conversation.artifacts),
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_conversations_by_user(
        self,
        user_id: int,
        dashboard_id: Optional[int] = None,
        tile_id: Optional[int] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Conversation]:
        """Get all conversations for a user with optional filtering"""
        stmt = select(Conversation).where(
            and_(
                Conversation.user_id == user_id,
                Conversation.deleted_at.is_(None),
            )
        )

        if dashboard_id:
            stmt = stmt.where(Conversation.dashboard_id == dashboard_id)

        if tile_id:
            stmt = stmt.where(Conversation.tile_id == tile_id)

        stmt = (
            stmt.options(
                selectinload(Conversation.messages),
                selectinload(Conversation.artifacts),
            )
            .order_by(desc(Conversation.updated_at))
            .limit(limit)
            .offset(offset)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_conversation(
        self, conversation_id: int, user_id: int, update_data: ConversationUpdate
    ) -> Optional[Conversation]:
        """Update a conversation"""
        conversation = await self.get_conversation_by_id(conversation_id, user_id)

        if not conversation:
            return None

        if update_data.title is not None:
            conversation.title = update_data.title

        if update_data.wren_thread_id is not None:
            conversation.wren_thread_id = update_data.wren_thread_id

        conversation.updated_at = get_current_datetime()

        await self.session.commit()
        await self.session.refresh(conversation)

        logger.info(f"Updated conversation {conversation_id}")

        return conversation

    async def delete_conversation(
        self, conversation_id: int, user_id: int
    ) -> bool:
        """Soft delete a conversation"""
        conversation = await self.get_conversation_by_id(conversation_id, user_id)

        if not conversation:
            return False

        # Soft delete
        conversation.deleted_at = serialize_datetime(get_current_datetime())
        conversation.updated_at = get_current_datetime()

        await self.session.commit()

        logger.info(f"Deleted conversation {conversation_id}")

        return True

    async def add_message(
        self, conversation_id: int, user_id: int, message_data: ConversationMessageCreate
    ) -> Optional[ConversationMessage]:
        """Add a message to a conversation"""
        # Verify conversation exists and belongs to user
        conversation = await self.get_conversation_by_id(conversation_id, user_id)

        if not conversation:
            return None

        message = ConversationMessage(
            conversation_id=conversation_id,
            role=message_data.role,
            content=message_data.content,
            meta=message_data.meta,
        )

        self.session.add(message)

        # Update conversation's updated_at
        conversation.updated_at = get_current_datetime()

        await self.session.commit()
        await self.session.refresh(message)

        logger.info(
            f"Added {message_data.role} message to conversation {conversation_id}"
        )

        return message

    async def add_artifact(
        self, conversation_id: int, user_id: int, artifact_data: ConversationArtifactCreate
    ) -> Optional[ConversationArtifact]:
        """Add an artifact to a conversation"""
        # Verify conversation exists and belongs to user
        conversation = await self.get_conversation_by_id(conversation_id, user_id)

        if not conversation:
            return None

        artifact = ConversationArtifact(
            conversation_id=conversation_id,
            message_id=artifact_data.message_id,
            artifact_type=artifact_data.artifact_type,
            title=artifact_data.title,
            content=artifact_data.content,
            data=artifact_data.data,
            meta=artifact_data.meta,
        )

        self.session.add(artifact)

        # Update conversation's updated_at
        conversation.updated_at = get_current_datetime()

        await self.session.commit()
        await self.session.refresh(artifact)

        logger.info(
            f"Added {artifact_data.artifact_type} artifact to conversation {conversation_id}"
        )

        return artifact

    async def get_conversation_messages(
        self, conversation_id: int, user_id: int
    ) -> List[ConversationMessage]:
        """Get all messages for a conversation"""
        # Verify conversation exists and belongs to user
        conversation = await self.get_conversation_by_id(conversation_id, user_id)

        if not conversation:
            return []

        stmt = (
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.created_at)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_conversation_artifacts(
        self, conversation_id: int, user_id: int
    ) -> List[ConversationArtifact]:
        """Get all artifacts for a conversation"""
        # Verify conversation exists and belongs to user
        conversation = await self.get_conversation_by_id(conversation_id, user_id)

        if not conversation:
            return []

        stmt = (
            select(ConversationArtifact)
            .where(ConversationArtifact.conversation_id == conversation_id)
            .order_by(ConversationArtifact.created_at)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def build_conversation_response(
        self, conversation: Conversation
    ) -> ConversationResponse:
        """Build a conversation response object"""
        # Count messages and artifacts
        message_count = len(conversation.messages) if conversation.messages else 0
        artifact_count = len(conversation.artifacts) if conversation.artifacts else 0

        return ConversationResponse(
            id=conversation.id,
            user_id=conversation.user_id,
            dashboard_id=conversation.dashboard_id,
            tile_id=conversation.tile_id,
            title=conversation.title,
            wren_thread_id=conversation.wren_thread_id,
            deleted_at=conversation.deleted_at,
            created_at=serialize_datetime(conversation.created_at),
            updated_at=serialize_datetime(conversation.updated_at),
            message_count=message_count,
            artifact_count=artifact_count,
        )

    async def build_conversation_detail_response(
        self, conversation: Conversation
    ) -> ConversationDetailResponse:
        """Build a detailed conversation response with messages and artifacts"""
        # Get base response
        base_response = await self.build_conversation_response(conversation)

        # Build message responses
        messages = [
            ConversationMessageResponse(
                id=msg.id,
                conversation_id=msg.conversation_id,
                role=msg.role,
                content=msg.content,
                meta=msg.meta,
                created_at=serialize_datetime(msg.created_at),
                updated_at=serialize_datetime(msg.updated_at),
            )
            for msg in (conversation.messages or [])
        ]

        # Build artifact responses
        artifacts = [
            ConversationArtifactResponse(
                id=art.id,
                conversation_id=art.conversation_id,
                message_id=art.message_id,
                artifact_type=art.artifact_type,
                title=art.title,
                content=art.content,
                data=art.data,
                meta=art.meta,
                created_at=serialize_datetime(art.created_at),
                updated_at=serialize_datetime(art.updated_at),
            )
            for art in (conversation.artifacts or [])
        ]

        return ConversationDetailResponse(
            **base_response.model_dump(),
            messages=messages,
            artifacts=artifacts,
        )
