import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.data_query import MetricQueryParams, TaskResponse
from ..models.sql_metrics import Metric
from ..models.sql_task_registry import (
    TaskRegistry,
    TaskRegistryCreate,
    TaskRegistryUpdate,
    TaskStatus,
)
from ..services.service_cache import CacheService
from ..sources.foundation import FoundationService

logger = logging.getLogger(__name__)


class DataQueryService:
    """Service for handling data queries and caching"""

    def __init__(self, session: AsyncSession, foundation_service: FoundationService):
        self.session = session
        self.foundation_service = foundation_service
        self.cache_service = CacheService(session)

    async def query_metric_data(
        self, metric_id: int, user_id: int, params: MetricQueryParams
    ) -> TaskResponse:
        """Query metric data and return task response"""

        try:
            # 1. Check cache if not explicitly disabled
            if params.cached:
                cached_result = await self.cache_service.get_cached_result(
                    metric_id, params.model_dump()
                )
                if cached_result:
                    logger.info(
                        f"Cache hit for metric {metric_id}, returning cached result"
                    )
                    # TODO: Return cached result directly instead of creating task
                    # For now, we'll still create a task but this could be optimized
                    pass

            # 2. Get metric details from database
            metric = await self._get_metric(metric_id)
            if not metric:
                raise ValueError(f"Metric {metric_id} not found")

            # 3. Generate SQL query
            sql_query = await self._generate_sql_query(metric, params)

            # 4. Create task registry entry
            task = await self._create_task_registry(
                metric_id, user_id, sql_query, params
            )

            # 5. Invoke Foundation service asynchronously
            await self._invoke_foundation_service(task, sql_query)

            # Return proper TaskResponse
            return TaskResponse(
                task_id=task.task_id,
                status=task.status,
                estimated_completion=task.expires_at,
                message="Task created successfully",
            )

        except Exception as e:
            logger.error(f"Error querying metric data for metric {metric_id}: {e}")
            raise

    async def get_task_result(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get result for a specific task"""
        try:
            statement = select(TaskRegistry).where(TaskRegistry.task_id == task_id)
            result = await self.session.execute(statement)
            task = result.scalar_one_or_none()

            if not task:
                logger.warning(f"Task {task_id} not found")
                return None

            if task.status == TaskStatus.COMPLETED:
                # TODO: Return actual metric value from cache or storage
                return {
                    "task_id": task.task_id,
                    "metric_id": task.metric_id,
                    "status": task.status,
                    "completed_at": task.completed_at,
                    "metric_value": {},  # Placeholder
                }
            elif task.status == TaskStatus.FAILED:
                return {
                    "task_id": task.task_id,
                    "metric_id": task.metric_id,
                    "status": task.status,
                    "error_message": task.error_message,
                }
            else:
                return {
                    "task_id": task.task_id,
                    "metric_id": task.metric_id,
                    "status": task.status,
                    "created_at": task.created_at,
                }

        except Exception as e:
            logger.error(f"Error getting task result for task {task_id}: {e}")
            return None

    async def update_task_result(
        self, task_id: str, metric_value: Dict[str, Any]
    ) -> bool:
        """Update task registry with results"""
        try:
            statement = select(TaskRegistry).where(TaskRegistry.task_id == task_id)
            result = await self.session.execute(statement)
            task = result.scalar_one_or_none()

            if not task:
                logger.warning(f"Task {task_id} not found for update")
                return False

            # Update task status and completion time
            update_data = TaskRegistryUpdate(
                status=TaskStatus.COMPLETED, completed_at=datetime.now(timezone.utc)
            )

            for field, value in update_data.model_dump(exclude_unset=True).items():
                setattr(task, field, value)

            await self.session.commit()
            logger.info(f"Updated task {task_id} with results")

            # TODO: Cache the result
            # await self._cache_result(task.metric_id, task.cache_key, metric_value)

            return True

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error updating task result for task {task_id}: {e}")
            return False

    async def _get_metric(self, metric_id: int) -> Optional[Metric]:
        """Get metric details from database"""
        try:
            statement = select(Metric).where(Metric.id == metric_id)
            result = await self.session.execute(statement)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Error getting metric {metric_id}: {e}")
            return None

    async def _generate_sql_query(
        self, metric: Metric, params: MetricQueryParams
    ) -> str:
        """Generate SQL query based on metric configuration and parameters"""
        # This is a simplified SQL generation - in practice, this would be more complex
        base_query = f"SELECT * FROM {metric.table_name}"

        # Add date range filters if specified
        if params.date_range:
            start_date = params.date_range.start_date.strftime("%Y-%m-%d")
            end_date = params.date_range.end_date.strftime("%Y-%m-%d")
            base_query += (
                f" WHERE {metric.date_column} BETWEEN '{start_date}' AND '{end_date}'"
            )

        # Add aggregation if specified
        if params.aggregation:
            base_query = base_query.replace(
                "SELECT *", f"SELECT {params.aggregation}(*)"
            )

        return base_query

    async def _create_task_registry(
        self, metric_id: int, user_id: int, sql_query: str, params: MetricQueryParams
    ) -> TaskRegistry:
        """Create task registry entry"""
        try:
            # Generate unique task ID
            task_id = str(uuid.uuid4())

            # Generate cache key
            cache_key = f"metric_{metric_id}_{hash(str(params.model_dump()))}"

            # Set expiration time (1 hour from now)
            expires_at = datetime.now(timezone.utc) + timedelta(hours=1)

            task_data = TaskRegistryCreate(
                metric_id=metric_id,
                user_id=user_id,
                sql_query=sql_query,
                cache_key=cache_key,
                expires_at=expires_at,
            )

            task = TaskRegistry(task_id=task_id, **task_data.model_dump())

            self.session.add(task)
            await self.session.commit()
            await self.session.refresh(task)

            logger.info(f"Created task registry entry {task_id} for metric {metric_id}")
            return task

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error creating task registry for metric {metric_id}: {e}")
            raise

    async def _invoke_foundation_service(
        self, task: TaskRegistry, sql_query: str
    ) -> None:
        """Invoke Foundation service to execute the query"""
        try:
            # Update task status to running
            task.status = TaskStatus.RUNNING
            task.updated_at = datetime.now(timezone.utc)
            await self.session.commit()

            # Execute query asynchronously via Foundation service
            foundation_task_id = await self.foundation_service.execute_query_async(
                sql_query
            )

            # Update task with Foundation task ID
            task.foundation_task_id = foundation_task_id
            await self.session.commit()

            logger.info(f"Invoked Foundation service for task {task.task_id}")

        except Exception as e:
            # Update task status to failed
            task.status = TaskStatus.FAILED
            task.error_message = str(e)
            task.updated_at = datetime.now(timezone.utc)
            await self.session.commit()

            logger.error(
                f"Error invoking Foundation service for task {task.task_id}: {e}"
            )
            raise
