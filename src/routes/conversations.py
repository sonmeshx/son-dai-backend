import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from ..db.database import DbSessionDep
from ..models.sql_conversations import (
    ConversationCreate,
    ConversationUpdate,
    ConversationResponse,
    ConversationDetailResponse,
)
from ..models.sql_conversation_messages import (
    ConversationMessageCreate,
    ConversationMessageResponse,
)
from ..models.sql_conversation_artifacts import (
    ConversationArtifactCreate,
    ConversationArtifactResponse,
)
from ..models.sql_users import AuthenticatedUser
from ..services.service_conversation import ConversationService
from ..utils.auth import CurrentUser
from ..utils.utils import serialize_datetime

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])

logger = logging.getLogger(__name__)


@router.post("", response_model=ConversationResponse, status_code=201)
async def create_conversation(
    conversation_data: ConversationCreate,
    session: DbSessionDep,
    current_user: AuthenticatedUser = CurrentUser,
):
    """Create a new conversation for the authenticated user"""
    service = ConversationService(session)

    conversation = await service.create_conversation(
        user_id=current_user.id,
        conversation_data=conversation_data,
    )

    return await service.build_conversation_response(conversation)


@router.get("", response_model=List[ConversationResponse])
async def get_conversations(
    session: DbSessionDep,
    current_user: AuthenticatedUser = CurrentUser,
    dashboard_id: Optional[int] = Query(None, description="Filter by dashboard ID"),
    tile_id: Optional[int] = Query(None, description="Filter by tile ID"),
    limit: int = Query(50, ge=1, le=100, description="Number of conversations to return"),
    offset: int = Query(0, ge=0, description="Number of conversations to skip"),
):
    """Get all conversations for the authenticated user"""
    service = ConversationService(session)

    conversations = await service.get_conversations_by_user(
        user_id=current_user.id,
        dashboard_id=dashboard_id,
        tile_id=tile_id,
        limit=limit,
        offset=offset,
    )

    return [
        await service.build_conversation_response(conv)
        for conv in conversations
    ]


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: int,
    session: DbSessionDep,
    current_user: AuthenticatedUser = CurrentUser,
):
    """Get a specific conversation with all messages and artifacts"""
    service = ConversationService(session)

    conversation = await service.get_conversation_by_id(
        conversation_id=conversation_id,
        user_id=current_user.id,
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail=f"Conversation {conversation_id} not found or you don't have access to it",
        )

    return await service.build_conversation_detail_response(conversation)


@router.put("/{conversation_id}", response_model=ConversationResponse)
async def update_conversation(
    conversation_id: int,
    update_data: ConversationUpdate,
    session: DbSessionDep,
    current_user: AuthenticatedUser = CurrentUser,
):
    """Update a conversation"""
    service = ConversationService(session)

    conversation = await service.update_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id,
        update_data=update_data,
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail=f"Conversation {conversation_id} not found or you don't have access to it",
        )

    return await service.build_conversation_response(conversation)


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: int,
    session: DbSessionDep,
    current_user: AuthenticatedUser = CurrentUser,
):
    """Delete a conversation (soft delete)"""
    service = ConversationService(session)

    success = await service.delete_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id,
    )

    if not success:
        raise HTTPException(
            status_code=404,
            detail=f"Conversation {conversation_id} not found or you don't have access to it",
        )

    return None


@router.post(
    "/{conversation_id}/messages",
    response_model=ConversationMessageResponse,
    status_code=201,
)
async def add_message_to_conversation(
    conversation_id: int,
    message_data: ConversationMessageCreate,
    session: DbSessionDep,
    current_user: AuthenticatedUser = CurrentUser,
):
    """Add a message to a conversation"""
    service = ConversationService(session)

    # Override conversation_id from path
    message_data.conversation_id = conversation_id

    message = await service.add_message(
        conversation_id=conversation_id,
        user_id=current_user.id,
        message_data=message_data,
    )

    if not message:
        raise HTTPException(
            status_code=404,
            detail=f"Conversation {conversation_id} not found or you don't have access to it",
        )

    return ConversationMessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        role=message.role,
        content=message.content,
        meta=message.meta,
        created_at=serialize_datetime(message.created_at),
        updated_at=serialize_datetime(message.updated_at),
    )


@router.get(
    "/{conversation_id}/messages",
    response_model=List[ConversationMessageResponse],
)
async def get_conversation_messages(
    conversation_id: int,
    session: DbSessionDep,
    current_user: AuthenticatedUser = CurrentUser,
):
    """Get all messages for a conversation"""
    service = ConversationService(session)

    messages = await service.get_conversation_messages(
        conversation_id=conversation_id,
        user_id=current_user.id,
    )

    return [
        ConversationMessageResponse(
            id=msg.id,
            conversation_id=msg.conversation_id,
            role=msg.role,
            content=msg.content,
            meta=msg.meta,
            created_at=serialize_datetime(msg.created_at),
            updated_at=serialize_datetime(msg.updated_at),
        )
        for msg in messages
    ]


@router.post(
    "/{conversation_id}/artifacts",
    response_model=ConversationArtifactResponse,
    status_code=201,
)
async def add_artifact_to_conversation(
    conversation_id: int,
    artifact_data: ConversationArtifactCreate,
    session: DbSessionDep,
    current_user: AuthenticatedUser = CurrentUser,
):
    """Add an artifact to a conversation"""
    service = ConversationService(session)

    # Override conversation_id from path
    artifact_data.conversation_id = conversation_id

    artifact = await service.add_artifact(
        conversation_id=conversation_id,
        user_id=current_user.id,
        artifact_data=artifact_data,
    )

    if not artifact:
        raise HTTPException(
            status_code=404,
            detail=f"Conversation {conversation_id} not found or you don't have access to it",
        )

    return ConversationArtifactResponse(
        id=artifact.id,
        conversation_id=artifact.conversation_id,
        message_id=artifact.message_id,
        artifact_type=artifact.artifact_type,
        title=artifact.title,
        content=artifact.content,
        data=artifact.data,
        meta=artifact.meta,
        created_at=serialize_datetime(artifact.created_at),
        updated_at=serialize_datetime(artifact.updated_at),
    )


@router.get(
    "/{conversation_id}/artifacts",
    response_model=List[ConversationArtifactResponse],
)
async def get_conversation_artifacts(
    conversation_id: int,
    session: DbSessionDep,
    current_user: AuthenticatedUser = CurrentUser,
):
    """Get all artifacts for a conversation"""
    service = ConversationService(session)

    artifacts = await service.get_conversation_artifacts(
        conversation_id=conversation_id,
        user_id=current_user.id,
    )

    return [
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
        for art in artifacts
    ]
