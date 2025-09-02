from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.database import get_async_session
from ..models.data_query import (
    CacheCleanupResponse,
    CacheStats,
    MetricQueryRequest,
    MetricValueResponse,
    MetricValueUpdate,
    TaskResponse,
    UpdateResponse,
)
from ..models.sql_users import AuthenticatedUser
from ..services.service_cache import CacheService
from ..services.service_data_query import DataQueryService
from ..sources.foundation import FoundationClient, FoundationService
from ..utils.auth import get_current_user

router = APIRouter(prefix="/data", tags=["data"])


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


# /metrics/{id}/value -> get_metric_value -> MetricValue
# /metrics/{id}/prediction-metadata -> get_prediction_metadata -> MetricPredictionMetadata
# /metrics/{id}/quality-score -> quality_score -> float


@router.post("/value", response_model=TaskResponse)
async def get_metric_value(
    request: MetricQueryRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    foundation_service: FoundationService = Depends(get_foundation_service),
) -> TaskResponse:
    """Endpoint 1: Get metric value"""

    try:
        # Create data query service
        data_service = DataQueryService(session, foundation_service)

        # Query metric data and get task ID
        task_id = await data_service.get_metric_value(
            metric_id=request.metric_id, user_id=current_user.id, params=request.params
        )

        return TaskResponse(
            task_id=task_id,
            status="PENDING",
            estimated_completion=datetime.now(timezone.utc),
            message="Task created successfully",
        )

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating query task: {str(e)}",
        )


@router.get("/task/{task_id}", response_model=MetricValueResponse)
async def get_task_result(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    foundation_service: FoundationService = Depends(get_foundation_service),
) -> MetricValueResponse:
    """Endpoint 2: Get task result by task ID"""

    try:
        # Create data query service
        data_service = DataQueryService(session, foundation_service)

        # Get task result
        result = await data_service.get_task_result(task_id)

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
    foundation_service: FoundationService = Depends(get_foundation_service),
) -> UpdateResponse:
    """Endpoint 3: Update task with results"""

    try:
        # Create data query service
        data_service = DataQueryService(session, foundation_service)

        # Update task with results
        success = await data_service.update_task_result(
            task_id=task_id, metric_value=result.metric_value
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task {task_id} not found for update",
            )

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


@router.get("/cache/stats", response_model=CacheStats)
async def get_cache_stats(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> CacheStats:
    """Get cache statistics (admin endpoint)"""

    try:
        # Create cache service and get statistics
        cache_service = CacheService(session)
        stats = await cache_service.get_cache_stats()

        return stats

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving cache stats: {str(e)}",
        )


@router.post("/cache/cleanup", response_model=CacheCleanupResponse)
async def cleanup_expired_cache(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> CacheCleanupResponse:
    """Clean up expired cache entries (admin endpoint)"""

    try:
        # Create cache service and cleanup expired entries
        cache_service = CacheService(session)
        cleaned_count = await cache_service.cleanup_expired_cache()

        return CacheCleanupResponse(
            message=f"Cleaned up {cleaned_count} expired cache entries",
            cleaned_count=cleaned_count,
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error cleaning up cache: {str(e)}",
        )
