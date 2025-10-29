from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, Optional

from sqlalchemy import JSON, Column, Text
from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_conversations import Conversation


class ArtifactType(str, Enum):
    """Type of artifact generated"""

    SQL_QUERY = "sql_query"
    CHART = "chart"
    TABLE = "table"
    INSIGHT = "insight"
    VISUALIZATION = "visualization"
    OTHER = "other"


class ConversationArtifactBase(SQLModel):
    """Base conversation artifact model"""

    artifact_type: ArtifactType = Field(description="Type of artifact")
    title: Optional[str] = Field(default=None, description="Artifact title")
    content: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="Artifact content (SQL, etc.)"
    )
    data: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSON),
        description="Artifact data (chart config, query results, etc.)",
    )
    meta: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSON),
        description="Additional metadata",
    )


class ConversationArtifact(ConversationArtifactBase, TimestampMixin, table=True):
    """Conversation artifact model for database operations"""

    __tablename__ = "conversation_artifact"

    id: int = Field(primary_key=True, description="Artifact ID")
    conversation_id: int = Field(foreign_key="conversation.id", index=True)
    message_id: Optional[int] = Field(
        default=None,
        foreign_key="conversation_message.id",
        description="Associated message ID",
    )

    # Relationships
    conversation: "Conversation" = Relationship(back_populates="artifacts")


class ConversationArtifactCreate(SQLModel):
    """Model for creating a new artifact (API input)"""

    conversation_id: int = Field(..., gt=0, description="Conversation ID is required")
    message_id: Optional[int] = Field(None, gt=0, description="Optional message ID")
    artifact_type: ArtifactType = Field(..., description="Artifact type is required")
    title: Optional[str] = None
    content: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    meta: Optional[Dict[str, Any]] = None


class ConversationArtifactResponse(ConversationArtifactBase):
    """Model for artifact API responses"""

    id: int
    conversation_id: int
    message_id: Optional[int]
    created_at: str
    updated_at: str
