"""API Response Models"""
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class TaskStatus(str, Enum):
    """Task execution status"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class SQLCandidate(BaseModel):
    """SQL candidate option"""
    sql: str
    confidence: Optional[float] = None
    reasoning: Optional[str] = None


class AskResponse(BaseModel):
    """Response from natural language to SQL conversion"""
    task_id: str = Field(..., description="Task identifier for polling")
    sql: Optional[str] = Field(None, description="Generated SQL query")
    candidates: Optional[List[SQLCandidate]] = Field(
        None,
        description="Alternative SQL candidates"
    )
    reasoning: Optional[str] = Field(None, description="Step-by-step reasoning")
    retrieved_tables: Optional[List[str]] = Field(
        None,
        description="Tables used in generation"
    )
    status: TaskStatus = Field(..., description="Task status")
    error: Optional[str] = Field(None, description="Error message if failed")
    # Answer generation fields
    answer_content: Optional[str] = Field(
        None,
        description="Natural language answer generated from SQL results"
    )
    num_rows_used_in_answer: Optional[int] = Field(
        None,
        description="Number of rows used for answer generation (may be limited)"
    )
    answer_was_limited: Optional[bool] = Field(
        None,
        description="Whether answer data was limited due to size"
    )


class ExecuteResponse(BaseModel):
    """Response from SQL execution"""
    task_id: str = Field(..., description="Task identifier for polling")
    status: TaskStatus = Field(..., description="Execution status")


class TaskStatusResponse(BaseModel):
    """Task status polling response"""
    task_id: str
    status: TaskStatus
    data: Optional[Dict[str, Any]] = Field(None, description="Result data if completed")
    error: Optional[str] = Field(None, description="Error message if failed")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")


# =============================================================================
# Thread Response Models
# =============================================================================


class ThreadResponse(BaseModel):
    """Response model for a conversation thread"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    organization: str
    title: Optional[str] = None
    summary: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ThreadListResponse(BaseModel):
    """Response model for listing threads"""
    threads: List[ThreadResponse]


# =============================================================================
# Message Response Models
# =============================================================================


class MessageResponse(BaseModel):
    """Response model for a conversation message"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    thread_id: int
    role: str
    question: Optional[str] = None
    sql: Optional[str] = None
    reasoning: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    retrieved_tables: Optional[List[str]] = None
    error: Optional[str] = None
    answer_content: Optional[str] = None
    answer_status: Optional[str] = None
    result_summary: Optional[str] = None
    intent: Optional[str] = None
    dashboard_id: Optional[int] = None
    tile_id: Optional[int] = None
    scope: Optional[str] = None
    created_at: datetime


class MessageListResponse(BaseModel):
    """Response model for listing messages"""
    messages: List[MessageResponse]


class CreateMessageResponse(BaseModel):
    """Response model for creating a message (may include assistant response)"""
    user_message: MessageResponse
    assistant_message: Optional[MessageResponse] = None


class ThreadDetailResponse(BaseModel):
    """Response model for thread with messages"""
    id: int
    title: Optional[str] = None
    summary: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    messages: List[MessageResponse]


# =============================================================================
# Preview and SQL Response Models
# =============================================================================


class PreviewDataResponse(BaseModel):
    """Response model for data preview"""
    columns: List[str] = Field(default_factory=list)
    data: List[Dict[str, Any]] = Field(default_factory=list)


class NativeSqlResponse(BaseModel):
    """Response model for native SQL"""
    sql: str


# =============================================================================
# Questions and Recommendations Response Models
# =============================================================================


class SuggestedQuestionsResponse(BaseModel):
    """Response model for suggested questions"""
    questions: List[str]


class RecommendationsResponse(BaseModel):
    """Response model for thread recommendations"""
    status: str
    questions: List[str]


# =============================================================================
# Feedback Response Models (DAI-736)
# =============================================================================


class FeedbackResponse(BaseModel):
    """Response model for user feedback on AI response"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: int
    user_id: int
    rating: str
    remarks: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class FeedbackSummaryItem(BaseModel):
    """Individual feedback item in admin summary"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: int
    user_id: int
    organization: str
    rating: str
    remarks: Optional[str] = None
    question_snapshot: str
    response_snapshot: Optional[str] = None
    sql_snapshot: Optional[str] = None
    created_at: datetime


class FeedbackStats(BaseModel):
    """Aggregated feedback statistics"""
    thumbs_up: int = 0
    thumbs_down: int = 0
    total: int = 0


class FeedbackSummaryResponse(BaseModel):
    """Admin feedback summary response"""
    items: List[FeedbackSummaryItem]
    total: int
    page: int
    page_size: int
    stats: FeedbackStats


# =============================================================================
# Conversation Export Response Models (DAI-741)
# =============================================================================


class ConversationExportItem(BaseModel):
    """Single item in conversation export"""
    timestamp: Optional[str] = None
    user_id: int
    organization: str
    conversation_id: int
    message_id: int
    user_prompt: Optional[str] = None
    ai_response: Optional[str] = None
    context: Optional[str] = None
    dashboard_id: Optional[int] = None
    tile_id: Optional[int] = None
    sql_generated: Optional[str] = None
    error_status: Optional[str] = None
    intent: Optional[str] = None
    feedback_rating: Optional[str] = None
    feedback_remarks: Optional[str] = None


class WeeklyReportResponse(BaseModel):
    """Weekly report summary metrics"""
    period_start: datetime
    period_end: datetime
    total_prompts: int
    unique_users: int
    error_count: int
    error_rate: float
    feedback: FeedbackStats


class ConversationExportResponse(BaseModel):
    """Response for conversation data export"""
    items: List[ConversationExportItem]
    total: int
    metrics: Optional[WeeklyReportResponse] = None
