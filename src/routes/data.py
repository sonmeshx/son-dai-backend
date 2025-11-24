import logging
from typing import Union, cast

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_task_registry import TaskResponse
from src.sources.nats import NATSService
from src.sources.nats.singleton import get_nats_client

from ..db.database import get_async_session
from ..models.data_query import DataQueryRequest
from ..models.sql_metric_value import MetricValue
from ..models.sql_users import AuthenticatedUser
from ..services.service_cache import CacheService
from ..services.service_data import DataQueryService
from ..services.service_tasks import TasksService
from ..utils.auth import get_current_user

router = APIRouter(prefix="/data", tags=["data"])
logger = logging.getLogger(__name__)


async def get_nats_service(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> NATSService:
    """Dependency to get NATS service instance using singleton

    This creates a new NATSService wrapper per request, but reuses the
    singleton NATS client connection for optimal performance.
    """
    access_token = current_user.access_token
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is required",
        )

    try:
        nats_client = await get_nats_client()
        return NATSService(nats_client, session)
    except Exception as e:
        logger.error(f"Failed to get NATS client: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="NATS service is temporarily unavailable",
        )


# Execute a query
@router.post("/query")
async def query(
    request: DataQueryRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    nats_service: NATSService = Depends(get_nats_service),
) -> Union[TaskResponse, MetricValue]:
    cache_service = CacheService(session)
    cache_key = request.sql_query
    if request.cached:
        cached_result = await cache_service.get_cached_data(current_user.id, cache_key)
        if cached_result:
            logger.debug(
                f"Cache hit for metric {request.metric_id} {cache_key}, "
                f"returning cached result"
            )
            # cached_result should be a MetricValue object
            return cast(Union[TaskResponse, MetricValue], cached_result)

    data_service = DataQueryService(session, nats_service)
    task = await data_service.query(user=current_user, sql_query=request.sql_query)
    return task


@router.get("/task/{task_id}")
async def get_task_result(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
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
