from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import Field
from sqlmodel import SQLModel

from .sql_task_registry import TaskStatus


class DateRange(SQLModel):
    """Date range for metric queries"""

    start_date: datetime = Field(description="Start date for the query")
    end_date: datetime = Field(description="End date for the query")


class MetricQueryParams(SQLModel):
    """Parameters for metric data queries"""

    cached: bool = Field(default=True, description="Whether to use cached results")
    date_range: Optional[DateRange] = Field(
        default=None, description="Date range for the query"
    )
    filters: Optional[Dict[str, Any]] = Field(
        default=None, description="Additional filters for the query"
    )
    aggregation: Optional[str] = Field(
        default=None, description="Aggregation method to apply"
    )


class MetricQueryRequest(SQLModel):
    """Request for querying metric data"""

    metric_id: int = Field(description="ID of the metric to query")
    params: MetricQueryParams = Field(description="Query parameters")


class TaskResponse(SQLModel):
    """Response containing task ID"""

    task_id: str = Field(description="Unique task identifier")
    status: TaskStatus = Field(description="Current task status")
    estimated_completion: Optional[datetime] = Field(
        default=None, description="Estimated completion time"
    )
    message: Optional[str] = Field(
        default=None, description="Additional information about the task"
    )


class MetricValueUpdate(SQLModel):
    """Model for updating task with metric values"""

    metric_value: Dict[str, Any] = Field(description="The metric value data")
    status: TaskStatus = Field(description="Updated task status")
    error_message: Optional[str] = Field(
        default=None, description="Error message if task failed"
    )


class MetricValueResponse(SQLModel):
    """Response containing metric value data"""

    task_id: str = Field(description="Task identifier")
    metric_id: int = Field(description="Metric identifier")
    status: TaskStatus = Field(description="Task status")
    metric_value: Optional[Dict[str, Any]] = Field(
        default=None, description="The metric value data"
    )
    error_message: Optional[str] = Field(
        default=None, description="Error message if task failed"
    )
    created_at: datetime = Field(description="When the task was created")
    completed_at: Optional[datetime] = Field(
        default=None, description="When the task was completed"
    )


class UpdateResponse(SQLModel):
    """Response for update operations"""

    success: bool = Field(description="Whether the update was successful")
    message: str = Field(description="Update result message")
    task_id: str = Field(description="Task identifier")


class CacheCleanupResponse(SQLModel):
    """Response for cache cleanup operations"""

    message: str = Field(description="Cleanup result message")
    cleaned_count: int = Field(description="Number of expired cache entries cleaned up")


class CacheStats(SQLModel):
    """Response containing cache statistics"""

    total_entries: int = Field(description="Total number of cache entries")
    valid_entries: int = Field(
        description="Number of valid (non-expired) cache entries"
    )
    expired_entries: int = Field(description="Number of expired cache entries")
    cleanup_needed: bool = Field(description="Whether cleanup is needed")
