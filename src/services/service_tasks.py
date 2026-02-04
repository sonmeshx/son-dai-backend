import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Union

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.sql_metric_value import MetricValue
from ..models.sql_task_registry import (
    TaskId,
    TaskRegistry,
    TaskRegistryCreate,
    TaskRegistryUpdate,
    TaskResponse,
    TaskStatus,
)
from ..models.sql_users import AuthenticatedUser
from .service_cache import CacheService

logger = logging.getLogger(__name__)


class TasksService:
    """Service for handling tasks with cache integration"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.cache_service = CacheService(session)

    async def create_task(
        self, task_id: TaskId, user: AuthenticatedUser, request_id: str, cache_key: Optional[str] = None
    ) -> TaskResponse:
        """Create a new task registry entry"""
        try:
            # Set expiration time (1 hour from now) - using naive datetime to match DB
            expires_at = datetime.now(timezone.utc) + timedelta(hours=1)

            # Create task registry entry
            task_data = TaskRegistryCreate(
                user_id=user.id,
                cache_key=cache_key,
                expires_at=expires_at,
                request_id=request_id,
            )

            task = TaskRegistry(task_id=task_id, **task_data.model_dump())

            self.session.add(task)
            await self.session.commit()
            await self.session.refresh(task)

            logger.info(
                f"Created task {task_id} for user {user.id} with cache key {cache_key}"
            )
            return TaskResponse(
                task_id=task.task_id,
                user_id=task.user_id,
                status=task.status,
                created_at=task.created_at,
                updated_at=task.updated_at,
                completed_at=task.completed_at,
                error_message=task.error_message,
                expires_at=task.expires_at,
            )

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error creating task {task_id}: {e}")
            raise

    async def get_cache_key(
        self, task_id: TaskId, user: AuthenticatedUser
    ) -> Optional[str]:
        """Get cache key for a specific task"""
        try:
            statement = select(TaskRegistry).where(
                TaskRegistry.task_id == task_id,  # type: ignore
                TaskRegistry.user_id == user.id,  # type: ignore
            )
            result = await self.session.execute(statement)
            task = result.scalar_one_or_none()

            if not task:
                logger.warning(f"Task {task_id} not found")
                return None

            return task.cache_key

        except Exception as e:
            logger.error(f"Error getting cache key for task {task_id}: {e}")
            return None

    async def write_task_result(
        self, task_id: TaskId, user: AuthenticatedUser, data: Any
    ) -> bool:
        """Write task result to cache and update task status to completed"""
        user_id = user.id
        try:
            # Get task to retrieve cache key
            statement = select(TaskRegistry).where(
                TaskRegistry.task_id == task_id,  # type: ignore
                TaskRegistry.user_id == user.id,  # type: ignore
            )
            result = await self.session.execute(statement)
            task = result.scalar_one_or_none()

            if not task:
                logger.warning(f"Task {task_id} not found")
                return False

            # Verify user owns the task
            if task.user_id != user.id:
                logger.warning(f"User {user_id} does not own task {task_id}")
                return False

            # Data can be either string or dict - pass it through as is
            # The cache service will handle the serialization

            # Write to cache using the task's cache key
            cache_success = await self.cache_service.set_cached_data(
                user_id=user.id, key=task.cache_key, data=data
            )

            if not cache_success:
                logger.error(f"Failed to cache data for task {task_id}")
                return False

            # Update task status to completed
            update_data = TaskRegistryUpdate(
                status=TaskStatus.COMPLETED, completed_at=datetime.now(timezone.utc)
            )

            for field, value in update_data.model_dump(exclude_unset=True).items():
                setattr(task, field, value)

            await self.session.commit()

            logger.info(
                f"Successfully wrote result for task {task_id} and updated status"
            )
            return True

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error writing task result for task {task_id}: {e}")
            return False

    async def store_task_result(
        self, task_id: TaskId, user: AuthenticatedUser, data: Any
    ) -> bool:
        """Store task result in cache without updating task status"""
        user_id = user.id
        try:
            # Get task to retrieve cache key
            statement = select(TaskRegistry).where(
                TaskRegistry.task_id == task_id,  # type: ignore
                TaskRegistry.user_id == user.id,  # type: ignore
            )
            result = await self.session.execute(statement)
            task = result.scalar_one_or_none()

            if not task:
                logger.warning(f"Task {task_id} not found")
                return False

            # Verify user owns the task
            if task.user_id != user.id:
                logger.warning(f"User {user_id} does not own task {task_id}")
                return False

            # Write to cache using the task's cache key
            cache_success = await self.cache_service.set_cached_data(
                user_id=user.id, key=task.cache_key, data=data
            )

            if not cache_success:
                logger.error(f"Failed to cache data for task {task_id}")
                return False

            await self.session.commit()

            logger.info(f"Successfully stored result for task {task_id}")
            return True

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error storing task result for task {task_id}: {e}")
            return False

    async def get_task_result(
        self, user: AuthenticatedUser, task_id: TaskId
    ) -> Optional[Union[TaskResponse, MetricValue]]:
        """Get task result including cached data"""
        try:
            statement = select(TaskRegistry).where(
                TaskRegistry.task_id == task_id,  # type: ignore
                TaskRegistry.user_id == user.id,  # type: ignore
            )
            result = await self.session.execute(statement)
            task = result.scalar_one_or_none()

            if not task:
                logger.warning(f"Task {task_id} not found")
                return None

            # If task is completed, return the cached data (MetricValue)
            if task.status == TaskStatus.COMPLETED:
                cached_data = await self.cache_service.get_cached_data(
                    user_id=task.user_id, key=task.cache_key
                )
                return MetricValue(value=cached_data)

            # For non-completed tasks, return TaskResponse
            return TaskResponse(
                task_id=task.task_id,
                user_id=task.user_id,
                status=task.status,
                created_at=task.created_at,
                updated_at=task.updated_at,
                completed_at=task.completed_at,
                error_message=task.error_message,
                expires_at=task.expires_at,
            )

        except Exception as e:
            logger.error(f"Error getting task result for task {task_id}: {e}")
            return None

    async def update_task_status(
        self,
        task_id: TaskId,
        user: AuthenticatedUser,
        status: TaskStatus,
        error_message: Optional[str] = None,
    ) -> bool:
        """Update task status"""
        try:
            statement = select(TaskRegistry).where(
                TaskRegistry.task_id == task_id,  # type: ignore
                TaskRegistry.user_id == user.id,  # type: ignore
            )
            result = await self.session.execute(statement)
            task = result.scalar_one_or_none()

            if not task:
                logger.warning(f"Task {task_id} not found")
                return False

            update_data = TaskRegistryUpdate(status=status, error_message=error_message)

            if status == TaskStatus.COMPLETED:
                update_data.completed_at = datetime.now(timezone.utc)

            for field, value in update_data.model_dump(exclude_unset=True).items():
                setattr(task, field, value)

            await self.session.commit()

            logger.info(f"Updated task {task_id} status to {status}")
            return True

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error updating task status for task {task_id}: {e}")
            return False

    async def get_task_by_request_id(
        self, request_id: str, user: AuthenticatedUser
    ) -> Optional[TaskRegistry]:
        """Get task by NATS request ID"""
        try:
            statement = select(TaskRegistry).where(
                TaskRegistry.request_id == request_id,  # type: ignore
                TaskRegistry.user_id == user.id,  # type: ignore
            )
            result = await self.session.execute(statement)
            task = result.scalar_one_or_none()

            if not task:
                logger.warning(f"Task with request_id {request_id} not found")
                return None

            return task

        except Exception as e:
            logger.error(f"Error getting task by request_id {request_id}: {e}")
            return None
