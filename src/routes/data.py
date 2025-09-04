import logging
from datetime import UTC, datetime
from typing import Union, cast

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_task_registry import TaskResponse
from src.services.service_metric import MetricService

from ..db.database import get_async_session
from ..models.data_query import MetricQueryRequest, MetricValueUpdate, UpdateResponse
from ..models.sql_metric_value import MetricValue
from ..models.sql_users import AuthenticatedUser
from ..services.service_cache import CacheService
from ..services.service_data import DataQueryService
from ..services.service_tasks import TasksService, TaskStatus
from ..sources.foundation import FoundationClient, FoundationService
from ..sources.nats import NATSService, create_nats_service
from ..utils.auth import get_current_user

router = APIRouter(prefix="/data", tags=["data"])
logger = logging.getLogger(__name__)


def get_foundation_service(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> FoundationService:
    """Dependency to get Foundation service instance"""
    access_token = current_user.access_token
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is required",
        )
    foundation_client = FoundationClient()
    return FoundationService(foundation_client.get_client(access_token), session)


def get_nats_service(
    session: AsyncSession = Depends(get_async_session),
) -> NATSService:
    """Dependency to get NATS service instance"""
    return create_nats_service(session)


@router.post("/value")
async def get_metric_value(
    request: MetricQueryRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    nats_service: NATSService = Depends(get_nats_service),
) -> Union[TaskResponse, MetricValue]:
    cache_service = CacheService(session)
    metricService = MetricService(session)
    cache_key = request.model_dump_json()
    if request.params.cached:
        cached_result = await cache_service.get_cached_data(current_user.id, cache_key)
        if cached_result:
            logger.debug(
                f"Cache hit for metric {request.metric_id}, returning cached result"
            )
            # cached_result should be a MetricValue object
            return cast(Union[TaskResponse, MetricValue], cached_result)

    metric = await metricService.get_by_id(request.metric_id)
    logger.info(f"Metric: {metric}")
    if not metric:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Metric not found: {request.metric_id}",
        )
    if metric.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to access this metric",
        )

    data_service = DataQueryService(session, nats_service)
    filters = request.params.filters or metric.filters
    aggregation = request.params.aggregation or metric.aggregation
    end_date = request.params.end_date or datetime.now(UTC)
    task = await data_service.get_metric_value(
        user=current_user,
        metric_name=metric.name,
        metric_type=metric.type,
        catalog=metric.catalog,
        db_schema=metric.db_schema,
        table_name=metric.table_name,
        date_column=metric.date_column,
        value_column=metric.value_column,
        aggregation=aggregation,
        end_date=end_date,
        metric=metric,  # TODO: remove this
        time_resolution=metric.time_resolution,
        filters=filters,
    )
    return task


@router.get("/task/{task_id}")
async def get_task_result(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    nats_service: NATSService = Depends(get_nats_service),
) -> Union[TaskResponse, MetricValue, None]:
    try:
        logger.info(f"Getting task result for task {task_id}")
        tasksService = TasksService(session)
        task = await tasksService.get_task_result(current_user, task_id)
        logger.info(f"Task result: {task}")
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task {task_id} not found",
            )
        if task["status"] == TaskStatus.COMPLETED:
            logger.info(f"Task result: {task['cached_data']}")
            # Return the actual metric data when completed
            cached_data = task["cached_data"]
            if cached_data is None:
                logger.info(
                    f"No cached data found for completed task {task_id}, returning None"
                )
                return None
            # Ensure cached_data is a proper MetricValue object
            if isinstance(cached_data, dict):
                return MetricValue(**cached_data)
            elif isinstance(cached_data, MetricValue):
                return cached_data
            else:
                # If it's a string or other type, try to parse it
                try:
                    import json

                    if isinstance(cached_data, str):
                        data_dict = json.loads(cached_data)
                        return MetricValue(**data_dict)
                    else:
                        raise ValueError(
                            f"Unexpected cached data type: {type(cached_data)}"
                        )
                except Exception as e:
                    logger.error(f"Failed to parse cached data: {e}")
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=f"Invalid cached data format for task {task_id}",
                    )
        else:
            logger.info(f"Task result: {task}")
            # Return task status information for all other states
            # Ensure required datetime fields are not None
            created_at = task.get("created_at")
            updated_at = task.get("updated_at")
            expires_at = task.get("expires_at")

            if created_at is None or updated_at is None or expires_at is None:
                logger.error(
                    f"Missing required datetime fields for task {task_id}: "
                    f"created_at={created_at}, updated_at={updated_at}, "
                    f"expires_at={expires_at}"
                )
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Task {task_id} has missing required timestamp data",
                )
            return TaskResponse(
                task_id=task_id,
                user_id=current_user.id,
                status=task["status"],
                created_at=created_at,
                updated_at=updated_at,
                completed_at=task.get("completed_at"),
                error_message=task.get("error_message"),
                expires_at=expires_at,
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving task result: {str(e)}",
        )


@router.put("/task/{task_id}/result", response_model=UpdateResponse)
async def update_task_result(
    task_id: str,
    result: MetricValueUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    nats_service: NATSService = Depends(get_nats_service),
) -> UpdateResponse:
    """Endpoint 3: Update task with results"""

    try:
        tasksService = TasksService(session)
        success = await tasksService.write_task_result(
            task_id=task_id, user=current_user, data=result.metric_value
        )
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task {task_id} not found for update",
            )
        # Create data query service
        return UpdateResponse(
            success=True, message="Task result updated successfully", task_id=task_id
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating task result: {str(e)}",
        )


# @router.get("/cache/stats", response_model=CacheStats)
# async def get_cache_stats(
#     current_user: AuthenticatedUser = Depends(get_current_user),
#     session: AsyncSession = Depends(get_async_session),
# ) -> CacheStats:
#     """Get cache statistics (admin endpoint)"""

#     try:
#         # Create cache service and get statistics
#         cache_service = CacheService(session)
#         stats = await cache_service.get_cache_stats()

#         return stats

#     except Exception as e:
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Error retrieving cache stats: {str(e)}",
#         )


# @router.post("/cache/cleanup", response_model=CacheCleanupResponse)
# async def cleanup_expired_cache(
#     current_user: AuthenticatedUser = Depends(get_current_user),
#     session: AsyncSession = Depends(get_async_session),
# ) -> CacheCleanupResponse:
#     """Clean up expired cache entries (admin endpoint)"""

#     try:
#         # Create cache service and cleanup expired entries
#         cache_service = CacheService(session)
#         cleaned_count = await cache_service.cleanup_expired_cache()

#         return CacheCleanupResponse(
#             message=f"Cleaned up {cleaned_count} expired cache entries",
#             cleaned_count=cleaned_count,
#         )

#     except Exception as e:
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Error cleaning up cache: {str(e)}",
#         )


# # @router.get("/prediction-metadata", response_model=MetricPredictionMetadata)
# # async def get_prediction_metadata(
# #     metric_id: int,
# #     current_user: AuthenticatedUser = Depends(get_current_user),
# #     session: AsyncSession = Depends(get_async_session),
# #     foundation_service: FoundationService = Depends(get_foundation_service),
# # ) -> MetricPredictionMetadata:
# #     pass


# # @router.get("/quality-score", response_model=float)
# # async def get_quality_score(
# #     metric_id: int,
# #     current_user: AuthenticatedUser = Depends(get_current_user),
# #     session: AsyncSession = Depends(get_async_session),
# #     foundation_service: FoundationService = Depends(get_foundation_service),
# # ) -> float:
# #     pass
