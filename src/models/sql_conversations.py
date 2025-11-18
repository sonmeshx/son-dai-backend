from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_users import User
    from src.models.sql_dashboards import Dashboard
    from src.models.sql_dashboards_tiles import DashboardTile
    from src.models.sql_conversation_messages import ConversationMessage
    from src.models.sql_conversation_artifacts import ConversationArtifact


class ConversationBase(SQLModel):
    """Base conversation model with common fields"""

    title: Optional[str] = Field(default=None, description="Conversation title (optional)")
    wren_thread_id: Optional[str] = Field(
        default=None, index=True, description="WrenAI thread ID for resume"
    )
    deleted_at: Optional[datetime] = Field(
        default=None, description="Soft delete timestamp"
    )


class Conversation(ConversationBase, TimestampMixin, table=True):
    """Conversation model for database operations"""

    __tablename__ = "conversation"

    id: int = Field(primary_key=True, description="Conversation ID")
    user_id: int = Field(foreign_key="user.id", index=True)
    dashboard_id: int = Field(foreign_key="dashboard.id", index=True)
    tile_id: Optional[int] = Field(
        default=None, index=True, description="Dashboard tile ID (stored as integer, no FK due to composite key)"
    )

    # Relationships
    user: "User" = Relationship(back_populates="conversations")
    dashboard: "Dashboard" = Relationship(back_populates="conversations")
    # Note: tile relationship removed due to composite key complexity in dashboard_tile
    # Access tile via dashboard.tiles if needed
    messages: List["ConversationMessage"] = Relationship(
        back_populates="conversation",
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "order_by": "ConversationMessage.created_at"},
    )
    artifacts: List["ConversationArtifact"] = Relationship(
        back_populates="conversation",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class ConversationCreate(SQLModel):
    """Model for creating a new conversation (API input)"""

    dashboard_id: int = Field(..., gt=0, description="Dashboard ID is required")
    tile_id: Optional[int] = Field(None, gt=0, description="Optional tile ID")
    title: Optional[str] = Field(None, description="Optional conversation title")
    wren_thread_id: Optional[str] = Field(None, description="WrenAI thread ID")


class ConversationUpdate(SQLModel):
    """Model for updating conversation information"""

    title: Optional[str] = None
    wren_thread_id: Optional[str] = None


class ConversationResponse(ConversationBase):
    """Model for conversation API responses"""

    id: int
    user_id: int
    dashboard_id: int
    tile_id: Optional[int]
    created_at: str
    updated_at: str
    message_count: int = Field(default=0, description="Total number of messages")
    artifact_count: int = Field(default=0, description="Total number of artifacts")


class ConversationDetailResponse(ConversationResponse):
    """Detailed conversation response including messages and artifacts"""

    messages: List = Field(
        default_factory=list, description="All messages in this conversation"
    )
    artifacts: List = Field(
        default_factory=list, description="All artifacts generated in this conversation"
    )
