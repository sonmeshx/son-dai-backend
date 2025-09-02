from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

from .common import TimestampMixin

if TYPE_CHECKING:
    from .sql_metrics import Metric
    from .sql_users import User

# Type aliases
TaskId = str


class TaskStatus(str, Enum):
    """Status of a data query task"""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class TaskRegistry(SQLModel, TimestampMixin, table=True):
    """Registry for tracking async data query tasks"""

    __tablename__ = "task_registry"

    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: str = Field(
        unique=True, index=True, description="UUID for task identification"
    )
    metric_id: Optional[int] = Field(
        default=None,
        foreign_key="metric.id",
        description="ID of the metric being queried",
    )
    user_id: int = Field(
        foreign_key="user.id", description="ID of the user who initiated the query"
    )
    status: TaskStatus = Field(
        default=TaskStatus.PENDING, description="Current status of the task"
    )
    completed_at: Optional[datetime] = Field(
        default=None, description="When the task was completed"
    )
    error_message: Optional[str] = Field(
        default=None, description="Error message if task failed"
    )
    sql_query: Optional[str] = Field(
        default=None, description="The generated SQL query"
    )
    foundation_task_id: Optional[str] = Field(
        default=None, description="Foundation service task ID"
    )
    cache_key: str = Field(index=True, description="Cache key for invalidation")
    expires_at: datetime = Field(description="Cache expiration time")

    # Relationships - using string references for forward declarations
    metric: Optional["Metric"] = Relationship(back_populates="tasks")
    user: Optional["User"] = Relationship(back_populates="tasks")


class TaskRegistryCreate(SQLModel):
    """Model for creating a new task registry entry"""

    user_id: int
    cache_key: str
    expires_at: datetime


class TaskRegistryUpdate(SQLModel):
    """Model for updating a task registry entry"""

    status: Optional[TaskStatus] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    foundation_task_id: Optional[str] = None


class TaskRegistryResponse(SQLModel):
    """Model for task registry API responses"""

    id: int
    task_id: str
    metric_id: Optional[int]
    user_id: int
    status: TaskStatus
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime]
    error_message: Optional[str]
    expires_at: datetime
