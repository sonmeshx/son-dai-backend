import logging
from typing import List

from fastapi import APIRouter, HTTPException, Query

from ..db.database import DbSessionDep
from ..models.common import PaginationInfo
from ..models.sql_metrics import MetricCreate, MetricList, MetricResponse, MetricUpdate
from ..models.sql_users import AuthenticatedUser
from ..services.service_metric import MetricService
from ..utils.auth import CurrentUser

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])

logger = logging.getLogger(__name__)


@router.post("/", response_model=MetricResponse)
async def create_metric(
    metric_data: MetricCreate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> MetricResponse:
    """
    Create a new metric.

    Args:
        metric_data: Metric creation data
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Created metric response

    Raises:
        HTTPException: 400 if validation fails, 403 if access denied
    """
    # Ensure user can only create metrics for themselves
    if metric_data.owner_id != user.id:
        logger.warning(
            f"User {user.id} attempted to create metric for user {metric_data.owner_id}"
        )
        raise HTTPException(
            status_code=403, detail="You can only create metrics for yourself"
        )

    logger.info(f"User {user.id} creating new metric: {metric_data.name}")

    try:
        metric_service = MetricService(session)
        metric = await metric_service.create(metric_data)

        return metric
    except Exception as e:
        logger.error(f"Failed to create metric: {e}")
        raise HTTPException(status_code=500, detail="Failed to create metric")


@router.get("/{metric_id}", response_model=MetricResponse)
async def get_metric(
    metric_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> MetricResponse:
    """
    Get a metric by ID.

    Args:
        metric_id: ID of the metric to retrieve
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Metric response

    Raises:
        HTTPException: 404 if metric not found, 403 if access denied
    """
    logger.info(f"User {user.id} requesting metric {metric_id}")

    try:
        metric_service = MetricService(session)
        metric = await metric_service.get_by_id(metric_id)

        if not metric:
            raise HTTPException(status_code=404, detail="Metric not found")

        # Check if user has access to this metric
        # TODO: permission check
        # if metric.owner_id != user.id:
        #     logger.warning(f"User {user.id} denied access to metric {metric_id}")
        #     raise HTTPException(
        #         status_code=403, detail="Access denied. You don't own this metric."
        #     )

        return metric
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get metric {metric_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve metric")


@router.get("/", response_model=MetricList)
async def list_metrics(
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(
        100, ge=1, le=1000, description="Maximum number of items to return"
    ),
) -> MetricList:
    """
    List metrics owned by the current user with pagination.

    Args:
        skip: Number of items to skip for pagination
        limit: Maximum number of items to return
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Paginated list of metrics

    Raises:
        HTTPException: 500 if database operation fails
    """
    logger.info(f"User {user.id} requesting metrics list (skip={skip}, limit={limit})")

    try:
        metric_service = MetricService(session)
        metrics = await metric_service.get_by_owner(user.id, skip, limit)
        total_count = await metric_service.count_by_owner(user.id)

        # Since MetricResponse inherits from Metric, we can use the metrics directly
        metric_responses = metrics

        # Calculate pagination
        page = (skip // limit) + 1
        pagination = PaginationInfo.create(page, limit, total_count)

        return MetricList(data=metric_responses, pagination=pagination)
    except Exception as e:
        logger.error(f"Failed to list metrics for user {user.id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve metrics")


@router.put("/{metric_id}", response_model=MetricResponse)
async def update_metric(
    metric_id: int,
    metric_data: MetricUpdate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> MetricResponse:
    """
    Update a metric.

    Args:
        metric_id: ID of the metric to update
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Updated metric response

    Raises:
        HTTPException: 404 if metric not found, 403 if access denied
    """
    logger.info(f"User {user.id} updating metric {metric_id}")

    try:
        metric_service = MetricService(session)

        # First check if metric exists and user has access
        existing_metric = await metric_service.get_by_id(metric_id)
        if not existing_metric:
            raise HTTPException(status_code=404, detail="Metric not found")
        
        # TODO: permission check
        # if existing_metric.owner_id != user.id:
        #     logger.warning(f"User {user.id} denied access to metric {metric_id}")
        #     raise HTTPException(
        #         status_code=403, detail="Access denied. You don't own this metric."
        #     )

        # Update the metric
        updated_metric = await metric_service.update(metric_id, metric_data)
        if not updated_metric:
            raise HTTPException(
                status_code=404, detail="Metric not found during update"
            )

        return updated_metric
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update metric {metric_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to update metric")


@router.delete("/{metric_id}")
async def delete_metric(
    metric_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Delete a metric.

    Args:
        metric_id: ID of the metric to delete
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Success message

    Raises:
        HTTPException: 404 if metric not found, 403 if access denied
    """
    logger.info(f"User {user.id} deleting metric {metric_id}")

    try:
        metric_service = MetricService(session)

        # First check if metric exists and user has access
        existing_metric = await metric_service.get_by_id(metric_id)
        if not existing_metric:
            raise HTTPException(status_code=404, detail="Metric not found")

        # TODO: permission check
        # if existing_metric.owner_id != user.id:
        #     logger.warning(f"User {user.id} denied access to metric {metric_id}")
        #     raise HTTPException(
        #         status_code=403, detail="Access denied. You don't own this metric."
        #     )

        # Delete the metric
        success = await metric_service.delete(metric_id)
        if not success:
            raise HTTPException(
                status_code=404, detail="Metric not found during deletion"
            )

        return {"message": "Metric deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete metric {metric_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete metric")


@router.get("/search/name", response_model=List[MetricResponse])
async def search_metrics_by_name(
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
    name: str = Query(..., description="Metric name to search for"),
) -> List[MetricResponse]:
    """
    Search metrics by name for the current user.

    Args:
        name: Metric name to search for
        session: Database session dependency
        user: Current authenticated user

    Returns:
        List of matching metrics

    Raises:
        HTTPException: 500 if database operation fails
    """
    logger.info(f"User {user.id} searching metrics by name: {name}")

    try:
        metric_service = MetricService(session)
        metrics = await metric_service.find_by_name(name, user.id)

        # Since MetricResponse inherits from Metric, we can return the metrics directly
        return metrics
    except Exception as e:
        logger.error(f"Failed to search metrics by name for user {user.id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to search metrics")


@router.get("/search/type", response_model=List[MetricResponse])
async def search_metrics_by_type(
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
    metric_type: str = Query(..., description="Metric type to search for"),
) -> List[MetricResponse]:
    """
    Search metrics by type for the current user.

    Args:
        metric_type: Metric type to search for
        session: Database session dependency
        user: Current authenticated user

    Returns:
        List of matching metrics

    Raises:
        HTTPException: 500 if database operation fails
    """
    logger.info(f"User {user.id} searching metrics by type: {metric_type}")

    try:
        metric_service = MetricService(session)
        metrics = await metric_service.find_by_type(metric_type, user.id)
        return metrics
    except Exception as e:
        logger.error(f"Failed to search metrics by type for user {user.id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to search metrics")
