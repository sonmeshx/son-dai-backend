import json
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.services.service_metric import MetricService

from ..db.database import get_async_session
from ..models.data_query import (
    CacheCleanupResponse,
    CacheStats,
    MetricQueryRequest,
    MetricValue,
    MetricValueUpdate,
    TaskResponse,
    UpdateResponse,
)
from ..models.sql_users import AuthenticatedUser
from ..services.service_cache import CacheService
from ..services.service_data import DataQueryService
from ..services.service_tasks import TasksService, TaskStatus
from ..sources.foundation import FoundationClient, FoundationService
from ..utils.auth import get_current_user

router = APIRouter(prefix="/data", tags=["data"])
logger = logging.getLogger(__name__)


def get_foundation_service(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> FoundationService:
    """Dependency to get Foundation service instance"""
    access_token = current_user.access_token
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is required",
        )
    foundation_client = FoundationClient()
    return FoundationService(foundation_client.get_client(access_token))


@router.post("/value", response_model=TaskResponse)
async def get_metric_value(
    request: MetricQueryRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    foundation_service: FoundationService = Depends(get_foundation_service),
) -> TaskResponse | MetricValue:
    cache_service = CacheService(session)
    metricService = MetricService(session)
    tasksService = TasksService(session)
    cache_key = request.model_dump_json()
    try:
        if request.params.cached:
            cached_result = await cache_service.get_cached_data(
                current_user.id, cache_key
            )
            if cached_result:
                logger.debug(
                    f"Cache hit for metric {request.metric_id}, returning cached result"
                )
                return json.loads(cached_result)

        metric = await metricService.get_by_id(request.metric_id)
        if not metric:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Metric not found"
            )
        if metric.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not allowed to access this metric",
            )

        data_service = DataQueryService(session, foundation_service)
        filters = request.params.filters or metric.filters
        aggregation = request.params.aggregation or metric.aggregation
        end_date = request.params.end_date or metric.end_date
        task_id = await data_service.get_metric_value(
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
            params=request.params,
        )
        return await tasksService.create_task(task_id, current_user.id, cache_key)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating query task: {str(e)}",
        )


@router.get("/task/{task_id}", response_model=MetricValue)
async def get_task_result(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    foundation_service: FoundationService = Depends(get_foundation_service),
) -> MetricValue:
    try:
        tasksService = TasksService(session)
        task = await tasksService.get_task_result(task_id)
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task {task_id} not found",
            )
        if task.status == TaskStatus.COMPLETED:
            return json.loads(task.cached_data)
        elif task.status == TaskStatus.FAILED:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Task {task_id} failed",
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Task {task_id} is not completed",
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
    foundation_service: FoundationService = Depends(get_foundation_service),
) -> UpdateResponse:
    """Endpoint 3: Update task with results"""

    try:
        tasksService = TasksService(session)
        success = await tasksService.write_task_result(
            task_id=task_id, metric_value=result.metric_value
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
