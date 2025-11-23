"""API Response Models"""
from typing import Optional, List, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field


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
