"""Database models for TTYD"""
from datetime import datetime, UTC
from enum import Enum
from typing import Optional
from sqlmodel import SQLModel, Field, JSON, Column
from sqlalchemy import Text


def utc_now() -> datetime:
    """Return current UTC datetime (timezone-naive for database compatibility).

    Uses datetime.now(UTC) to avoid deprecated utcnow(), then strips timezone
    for compatibility with TIMESTAMP WITHOUT TIME ZONE columns.
    """
    return datetime.now(UTC).replace(tzinfo=None)


class FeedbackRating(str, Enum):
    """Feedback rating options for AI responses"""
    THUMBS_UP = "thumbs_up"
    THUMBS_DOWN = "thumbs_down"


class MDLStorage(SQLModel, table=True):
    """Store MDL definitions"""
    __tablename__ = "ttyd_mdl_storage"

    id: Optional[int] = Field(default=None, primary_key=True)
    organization: str = Field(index=True, description="Organization identifier")
    mdl_json: dict = Field(sa_column=Column(JSON), description="MDL as JSON")
    version: int = Field(default=1, description="MDL version number")
    indexed_at: Optional[datetime] = Field(default=None, description="When indexed to vector DB")
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class TTYDConversationThread(SQLModel, table=True):
    """Conversation thread for TTYD"""
    __tablename__ = "ttyd_conversation_threads"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, description="User who owns this thread")
    organization: str = Field(index=True, description="Organization context")
    title: Optional[str] = Field(default=None, description="Thread title")
    summary: Optional[str] = Field(default=None, description="Thread summary (first question or auto-generated)")
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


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
    dashboard_id: Optional[int] = Field(default=None, description="Dashboard context when message was created")
    tile_id: Optional[int] = Field(default=None, description="Tile context when message was created")
    scope: Optional[str] = Field(default=None, description="Query scope: tile, dashboard, organization")
    created_at: datetime = Field(default_factory=utc_now)


class TTYDAuditLog(SQLModel, table=True):
    """Audit log for TTYD requests - tracks SQL generation, errors, and performance"""
    __tablename__ = "ttyd_audit_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    request_id: str = Field(index=True, description="Unique request identifier (UUID)")
    user_id: int = Field(index=True, description="User who made the request")
    organization: str = Field(index=True, description="Organization context")
    thread_id: Optional[int] = Field(default=None, index=True, description="Conversation thread ID")

    # Request details
    question: str = Field(sa_column=Column(Text), description="User's question")
    intent: Optional[str] = Field(default=None, index=True, description="Classified intent")
    rephrased_question: Optional[str] = Field(sa_column=Column(Text), default=None, description="Rephrased question after intent classification")

    # Context
    dashboard_id: Optional[int] = Field(default=None, description="Dashboard context")
    tile_id: Optional[int] = Field(default=None, description="Tile context")
    scope: Optional[str] = Field(default=None, description="Query scope: tile, dashboard, organization")

    # Schema retrieval
    retrieved_tables: Optional[list] = Field(sa_column=Column(JSON), default=None, description="Tables retrieved for context")
    required_tables: Optional[list] = Field(sa_column=Column(JSON), default=None, description="Tables required from context")

    # SQL generation
    reasoning: Optional[str] = Field(sa_column=Column(Text), default=None, description="SQL reasoning/plan")
    generated_sql: Optional[str] = Field(sa_column=Column(Text), default=None, description="Generated SQL query")
    corrected_sql: Optional[str] = Field(sa_column=Column(Text), default=None, description="Corrected SQL after validation failure")

    # Validation
    validation_status: Optional[str] = Field(default=None, description="valid, invalid, corrected, skipped")
    validation_error: Optional[str] = Field(sa_column=Column(Text), default=None, description="Validation error message")

    # Execution
    execution_task_id: Optional[str] = Field(default=None, description="Task ID for SQL execution")
    execution_status: Optional[str] = Field(default=None, description="pending, completed, failed, timeout")
    execution_error: Optional[str] = Field(sa_column=Column(Text), default=None, description="Execution error message")
    row_count: Optional[int] = Field(default=None, description="Number of rows returned")

    # Response
    answer_generated: bool = Field(default=False, description="Whether natural language answer was generated")
    final_status: str = Field(default="pending", index=True, description="success, error, timeout, cancelled")
    error_message: Optional[str] = Field(sa_column=Column(Text), default=None, description="Final error message if failed")

    # Performance metrics (milliseconds)
    duration_intent_ms: Optional[int] = Field(default=None, description="Time for intent classification")
    duration_schema_ms: Optional[int] = Field(default=None, description="Time for schema retrieval")
    duration_reasoning_ms: Optional[int] = Field(default=None, description="Time for reasoning generation")
    duration_sql_gen_ms: Optional[int] = Field(default=None, description="Time for SQL generation")
    duration_validation_ms: Optional[int] = Field(default=None, description="Time for SQL validation")
    duration_execution_ms: Optional[int] = Field(default=None, description="Time for SQL execution")
    duration_answer_ms: Optional[int] = Field(default=None, description="Time for answer generation")
    duration_total_ms: Optional[int] = Field(default=None, description="Total request duration")

    created_at: datetime = Field(default_factory=utc_now, index=True)


class TTYDMessageFeedback(SQLModel, table=True):
    """User feedback on AI responses (thumbs up/down with optional remarks)"""
    __tablename__ = "ttyd_message_feedback"

    id: Optional[int] = Field(default=None, primary_key=True)
    message_id: int = Field(foreign_key="ttyd_conversation_messages.id", index=True)
    user_id: int = Field(index=True, description="User who provided feedback")
    organization: str = Field(index=True, description="Organization context")

    rating: str = Field(description="thumbs_up or thumbs_down")
    remarks: Optional[str] = Field(
        sa_column=Column(Text),
        default=None,
        description="Optional user remarks (max 500 chars)"
    )

    # Snapshots for training context (denormalized for data science use)
    question_snapshot: str = Field(
        sa_column=Column(Text),
        description="User question at time of feedback"
    )
    response_snapshot: Optional[str] = Field(
        sa_column=Column(Text),
        default=None,
        description="AI response at time of feedback"
    )
    sql_snapshot: Optional[str] = Field(
        sa_column=Column(Text),
        default=None,
        description="Generated SQL at time of feedback"
    )

    created_at: datetime = Field(default_factory=utc_now, index=True)
    updated_at: datetime = Field(default_factory=utc_now)
