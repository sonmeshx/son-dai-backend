"""Database models for TTYD"""
from datetime import datetime
from typing import Optional
from sqlmodel import SQLModel, Field, JSON, Column
from sqlalchemy import Text


class MDLStorage(SQLModel, table=True):
    """Store MDL definitions"""
    __tablename__ = "ttyd_mdl_storage"

    id: Optional[int] = Field(default=None, primary_key=True)
    organization: str = Field(index=True, description="Organization identifier")
    mdl_json: dict = Field(sa_column=Column(JSON), description="MDL as JSON")
    version: int = Field(default=1, description="MDL version number")
    indexed_at: Optional[datetime] = Field(default=None, description="When indexed to vector DB")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class TTYDConversationThread(SQLModel, table=True):
    """Conversation thread for TTYD"""
    __tablename__ = "ttyd_conversation_threads"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, description="User who owns this thread")
    organization: str = Field(index=True, description="Organization context")
    title: Optional[str] = Field(default=None, description="Thread title")
    summary: Optional[str] = Field(default=None, description="Thread summary (first question or auto-generated)")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class TTYDConversationMessage(SQLModel, table=True):
    """Individual message in a conversation"""
    __tablename__ = "ttyd_conversation_messages"

    id: Optional[int] = Field(default=None, primary_key=True)
    thread_id: int = Field(foreign_key="ttyd_conversation_threads.id", index=True)
    role: str = Field(description="'user' or 'assistant'")
    question: Optional[str] = Field(default=None, description="User's question")
    sql: Optional[str] = Field(sa_column=Column(Text), default=None, description="Generated SQL")
    reasoning: Optional[str] = Field(sa_column=Column(Text), default=None, description="SQL reasoning")
    data: Optional[dict] = Field(sa_column=Column(JSON), default=None, description="Query results")
    retrieved_tables: Optional[list] = Field(
        sa_column=Column(JSON),
        default=None,
        description="Tables used"
    )
    error: Optional[str] = Field(sa_column=Column(Text), default=None, description="Error message")
    answer_content: Optional[str] = Field(sa_column=Column(Text), default=None, description="Natural language answer")
    answer_status: Optional[str] = Field(default=None, description="Answer status: FINISHED, STREAMING, etc.")
    result_summary: Optional[str] = Field(
        sa_column=Column(Text),
        default=None,
        description="Summary of query results for follow-up context"
    )
    intent: Optional[str] = Field(default=None, description="Classified intent: TEXT_TO_SQL, TILE_DATA, etc.")
    created_at: datetime = Field(default_factory=datetime.utcnow)
