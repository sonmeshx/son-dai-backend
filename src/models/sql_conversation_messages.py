from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, Optional

from sqlalchemy import JSON, Column, Text
from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_conversations import Conversation


class MessageRole(str, Enum):
    """Message role in conversation"""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ConversationMessageBase(SQLModel):
    """Base conversation message model"""

    role: MessageRole = Field(description="Message role (user/assistant/system)")
    content: str = Field(sa_column=Column(Text), description="Message content")
    meta: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSON),
        description="Additional metadata (SQL, reasoning, trace_id, etc.)",
    )


class ConversationMessage(ConversationMessageBase, TimestampMixin, table=True):
    """Conversation message model for database operations"""

    __tablename__ = "conversation_message"

    id: int = Field(primary_key=True, description="Message ID")
    conversation_id: int = Field(foreign_key="conversation.id", index=True)

    # Relationships
    conversation: "Conversation" = Relationship(back_populates="messages")


class ConversationMessageCreate(SQLModel):
    """Model for creating a new message (API input)"""

    conversation_id: int = Field(..., gt=0, description="Conversation ID is required")
    role: MessageRole = Field(..., description="Message role is required")
    content: str = Field(..., min_length=1, description="Message content is required")
    meta: Optional[Dict[str, Any]] = Field(None, description="Optional metadata")


class ConversationMessageResponse(ConversationMessageBase):
    """Model for message API responses"""

    id: int
    conversation_id: int
    created_at: str
    updated_at: str
