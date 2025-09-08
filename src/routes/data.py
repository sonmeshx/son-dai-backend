import logging
from datetime import UTC, datetime
from typing import Union, cast

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_task_registry import TaskResponse
from src.services.service_metric import MetricService

from ..db.database import get_async_session
from ..models.data_query import (
    DataQueryRequest,
    MetricQueryRequest,
    MetricValueUpdate,
    UpdateResponse,
)
from ..models.sql_metric_value import MetricValue
from ..models.sql_users import AuthenticatedUser
from ..services.service_cache import CacheService
from ..services.service_data import DataQueryService
from ..services.service_tasks import TasksService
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


# Execute a query
@router.post("/query")
async def get_metric_query(
    request: DataQueryRequest,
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
    if not metric:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Metric not found: {request.metric_id}",
        )

    data_service = DataQueryService(session, nats_service)
    task = await data_service.query(user=current_user, sql_query=request.sql_query)
    return task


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
) -> Union[TaskResponse, MetricValue]:
    try:
        logger.info(f"Getting task result for task {task_id}")
        tasksService = TasksService(session)
        result = await tasksService.get_task_result(current_user, task_id)
        logger.info(f"Task result: {result}")

        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task {task_id} not found",
            )
        return result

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
