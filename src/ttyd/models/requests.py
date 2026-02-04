"""API Request Models"""
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class TTYDScopeType(str, Enum):
    """Scope of the TTYD query."""
    TILE = "tile"
    DASHBOARD = "dashboard"
    ORGANIZATION = "organization"


class AskRequest(BaseModel):
    """Request to convert natural language to SQL"""
    question: str = Field(..., description="Natural language question")
    thread_id: Optional[int] = Field(default=None, description="Conversation thread ID")
    user_message_id: Optional[int] = Field(
        default=None,
        description="Existing user message ID to update with intent (if not provided, creates new user message)"
    )
    conversation_history: Optional[List[Dict[str, str]]] = Field(
        default=None,
        description="Previous questions and SQL for context"
    )
    max_tables: Optional[int] = Field(
        default=10,
        description="Maximum number of tables to retrieve"
    )

    # Context fields for dashboard/tile awareness
    dashboard_id: Optional[int] = Field(
        default=None,
        description="Dashboard ID for context (prioritizes dashboard's products)"
    )
    tile_id: Optional[int] = Field(
        default=None,
        description="Tile ID for context (prioritizes tile's product)"
    )
    scope: Optional[TTYDScopeType] = Field(
        default=None,
        description="Query scope: tile, dashboard, or organization"
    )


class ExecuteRequest(BaseModel):
    """Request to execute SQL query"""
    sql: str = Field(..., description="SQL query to execute")
    limit: Optional[int] = Field(
        default=100,
        description="Maximum number of rows to return"
    )
    response_id: Optional[int] = Field(
        default=None,
        description="Thread response ID for tracking"
    )


class IndexMDLRequest(BaseModel):
    """Request to index MDL into vector database"""
    organization: str = Field(..., description="Organization identifier")
    force_rebuild: bool = Field(
        default=False,
        description="Force rebuild even if MDL exists"
    )


class UploadMDLRequest(BaseModel):
    """Request to upload and index MDL from JSON"""
    organization: str = Field(..., description="Organization identifier")
    mdl_json: Dict[str, Any] = Field(..., description="MDL JSON data")


class CreateThreadRequest(BaseModel):
    """Request to create a new conversation thread"""
    title: Optional[str] = Field(default=None, description="Thread title")


class CreateMessageRequest(BaseModel):
    """Request to add a message to a thread"""
    question: str = Field(..., description="User's question")
    sql: Optional[str] = Field(default=None, description="Generated SQL")
    reasoning: Optional[str] = Field(default=None, description="AI reasoning")
    data: Optional[Dict[str, Any]] = Field(default=None, description="Query result data")
    retrieved_tables: Optional[List[str]] = Field(default=None, description="Retrieved table names")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    answer_content: Optional[str] = Field(default=None, description="Natural language answer")
    dashboard_id: Optional[int] = Field(default=None, description="Dashboard ID for context")
    tile_id: Optional[int] = Field(default=None, description="Tile ID for context")
    scope: Optional[TTYDScopeType] = Field(default=None, description="Query scope: tile, dashboard, organization")


class InstantRecommendationsRequest(BaseModel):
    """Request to generate instant question recommendations"""
    previous_questions: List[str] = Field(..., description="List of previously asked questions")


class FeedbackRating(str, Enum):
    """Feedback rating options"""
    THUMBS_UP = "thumbs_up"
    THUMBS_DOWN = "thumbs_down"


class SubmitFeedbackRequest(BaseModel):
    """Request to submit feedback on an AI response"""
    rating: FeedbackRating = Field(..., description="thumbs_up or thumbs_down")
    remarks: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional remarks (max 500 characters)"
    )
