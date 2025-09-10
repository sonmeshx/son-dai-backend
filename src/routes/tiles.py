import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from ..db.database import DbSessionDep
from ..models.common import PaginationInfo
from ..models.sql_dashboards import Dashboard
from ..models.sql_metrics import MetricResponse
from ..models.sql_metrics_tile import (
    MetricOrderResponse,
    MetricOrderUpdateRequest,
    TileWithMetricsResponse,
)
from ..models.sql_tiles import TileCreate, TileList, TileResponse, TileUpdate
from ..models.sql_users import AuthenticatedUser
from ..services.service_metric import MetricService
from ..services.service_tile import TileService
from ..services.service_user import UserService
from ..utils.auth import CurrentUser

router = APIRouter(prefix="/api/v1/tiles", tags=["tiles"])

logger = logging.getLogger(__name__)


@router.post("/", response_model=TileResponse)
async def create_tile(
    tile_data: TileCreate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> TileResponse:
    """
    Create a new tile.

    Args:
        tile_data: Tile creation data
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Created tile response

    Raises:
        HTTPException: 400 if invalid data, 403 if access denied
    """
    logger.info(
        f"User {user.id} creating tile in organization {tile_data.organization_id}"
    )

    # Check if user belongs to the specified organization
    user_service = UserService(session)
    is_user_in_organization = await user_service.is_user_in_organization(
        user.id, tile_data.organization_id
    )
    if not is_user_in_organization:
        logger.warning(
            f"User {user.id} denied access to organization {tile_data.organization_id}"
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied. You don't belong to the specified organization.",
        )

    # Set the owner to the current user
    tile_data.owner_id = user.id

    try:
        tile_service = TileService(session)
        tile = await tile_service.create(tile_data)
        res = TileResponse.model_validate(tile)
        return res
    except Exception as e:
        logger.error(f"Failed to create tile: {e}")
        raise HTTPException(status_code=500, detail="Failed to create tile")


# @router.get("/{tile_id}", response_model=TileResponse)
# async def get_tile(
#     tile_id: int,
#     session: DbSessionDep,
#     user: AuthenticatedUser = CurrentUser,
# ) -> TileResponse:
#     """
#     Get a tile by ID.

#     Args:
#         tile_id: ID of the tile to retrieve
#         session: Database session dependency
#         user: Current authenticated user

#     Returns:
#         Tile response

#     Raises:
#         HTTPException: 404 if tile not found, 403 if access denied
#     """
#     logger.info(f"User {user.id} requesting tile {tile_id}")

#     try:
#         tile_service = TileService(session)
#         tile = await tile_service.get_by_id(tile_id)

#         if not tile:
#             raise HTTPException(status_code=404, detail="Tile not found")

#         # Check if user has access to the tile's organization
#         user_service = UserService(session)
#         is_user_in_organization = await user_service.is_user_in_organization(
#             user.id, tile.organization_id
#         )
#         if not is_user_in_organization:
#             logger.warning(f"User {user.id} denied access to tile {tile_id}")
#             raise HTTPException(
#                 status_code=403,
#                 detail="Access denied. You don't have access to this tile.",
#             )

#         return TileResponse.model_validate(tile)
#     except HTTPException:
#         raise
#     except Exception as e:
#         logger.error(f"Failed to get tile {tile_id}: {e}")
#         raise HTTPException(status_code=500, detail="Failed to retrieve tile")


@router.get("/{tile_id}", response_model=TileWithMetricsResponse)
async def get_tile_with_metrics(
    tile_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> "TileWithMetricsResponse":
    """
    Get a tile by ID with all associated metrics details.

    Args:
        tile_id: ID of the tile to retrieve
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Tile response with metrics details

    Raises:
        HTTPException: 404 if tile not found, 403 if access denied
    """
    logger.info(f"User {user.id} requesting tile {tile_id} with metrics")

    try:
        tile_service = TileService(session)
        tile = await tile_service.get_by_id_with_metrics(tile_id)

        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")

        # Check if user has access to the tile's organization
        user_service = UserService(session)
        is_user_in_organization = await user_service.is_user_in_organization(
            user.id, tile.organization_id
        )
        if not is_user_in_organization:
            logger.warning(f"User {user.id} denied access to tile {tile_id}")
            raise HTTPException(
                status_code=403,
                detail="Access denied. You don't have access to this tile.",
            )

        # Convert metrics to MetricResponse format

        metrics = []
        for metric_tile in tile.metrics:
            if metric_tile.metric:
                metric_data = metric_tile.metric.__dict__.copy()
                # Remove SQLAlchemy internal attributes
                metric_data.pop("_sa_instance_state", None)
                metrics.append(MetricResponse(**metric_data))

        # Create the response
        # TODO: this should be done in the model
        tile_data = {
            "id": tile.id,
            "name": tile.name,
            "type": tile.type,
            "description": tile.description,
            "config": tile.config,
            "product_name": tile.product_name,
            "product_urn": tile.product_urn,
            "tile_metadata": tile.tile_metadata,
            "tags": tile.tags,
            "organization_id": tile.organization_id,
            "owner_id": tile.owner_id,
            "metrics": metrics,
        }

        return TileWithMetricsResponse(**tile_data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get tile {tile_id} with metrics: {e}")
        raise HTTPException(
            status_code=500, detail="Failed to retrieve tile with metrics"
        )


@router.get("/", response_model=TileList)
async def list_tiles(
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
    organization_id: int = Query(..., description="Organization ID"),
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(100, ge=1, le=1000, description="Page size"),
    search: Optional[str] = Query(None, description="Search by tile name"),
) -> TileList:
    """
    List tiles in an organization with pagination and optional search.

    Args:
        organization_id: Organization ID to filter tiles
        page: Page number (1-based)
        size: Page size (1-1000)
        search: Optional search term for tile names
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Paginated list of tiles

    Raises:
        HTTPException: 400 if invalid parameters, 403 if access denied
    """
    logger.info(f"User {user.id} listing tiles for organization {organization_id}")

    # Check if user belongs to the specified organization
    user_service = UserService(session)
    is_user_in_organization = await user_service.is_user_in_organization(
        user.id, organization_id
    )
    if not is_user_in_organization:
        logger.warning(
            f"User {user.id} denied access to organization {organization_id}"
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied. You don't belong to the specified organization.",
        )

    try:
        tile_service = TileService(session)
        skip = (page - 1) * size

        if search:
            tiles = await tile_service.search_by_name(
                search, organization_id, skip, size
            )
        else:
            tiles = await tile_service.get_by_organization(organization_id, skip, size)

        total = await tile_service.count_by_organization(organization_id)

        pagination = PaginationInfo.create(page, size, total)
        return TileList(tiles=tiles, pagination=pagination)
    except Exception as e:
        logger.error(f"Failed to list tiles: {e}")
        raise HTTPException(status_code=500, detail="Failed to list tiles")


@router.put("/{tile_id}", response_model=TileResponse)
async def update_tile(
    tile_id: int,
    tile_data: TileUpdate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> TileResponse:
    """
    Update a tile.

    Args:
        tile_id: ID of the tile to update
        tile_data: Tile update data
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Updated tile response

    Raises:
        HTTPException: 404 if tile not found, 403 if access denied
    """
    logger.info(f"User {user.id} updating tile {tile_id}")

    try:
        tile_service = TileService(session)

        # First get the tile to check permissions
        existing_tile = await tile_service.get_by_id(tile_id)
        if not existing_tile:
            raise HTTPException(status_code=404, detail="Tile not found")

        # Check if user has access to the tile's organization
        user_service = UserService(session)
        is_user_in_organization = await user_service.is_user_in_organization(
            user.id, existing_tile.organization_id
        )
        if not is_user_in_organization:
            logger.warning(f"User {user.id} denied access to tile {tile_id}")
            raise HTTPException(
                status_code=403,
                detail="Access denied. You don't have access to this tile.",
            )

        # Check if user is the owner of the tile
        if existing_tile.owner_id != user.id:
            logger.warning(
                f"User {user.id} denied update of tile {tile_id} - not the owner"
            )
            raise HTTPException(
                status_code=403,
                detail="Access denied. Only the tile owner can update this tile.",
            )

        # Update the tile
        updated_tile = await tile_service.update(tile_id, tile_data)
        if not updated_tile:
            raise HTTPException(status_code=404, detail="Tile not found after update")

        return updated_tile
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update tile {tile_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to update tile")


@router.delete("/{tile_id}")
async def delete_tile(
    tile_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Delete a tile.

    Args:
        tile_id: ID of the tile to delete
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Success message

    Raises:
        HTTPException: 404 if tile not found, 403 if access denied
    """
    logger.info(f"User {user.id} deleting tile {tile_id}")

    try:
        tile_service = TileService(session)

        # First get the tile to check permissions
        existing_tile = await tile_service.get_by_id(tile_id)
        if not existing_tile:
            raise HTTPException(status_code=404, detail="Tile not found")

        # Check if user has access to the tile's organization
        user_service = UserService(session)
        is_user_in_organization = await user_service.is_user_in_organization(
            user.id, existing_tile.organization_id
        )
        if not is_user_in_organization:
            logger.warning(f"User {user.id} denied access to tile {tile_id}")
            raise HTTPException(
                status_code=403,
                detail="Access denied. You don't have access to this tile.",
            )

        # Check if user is the owner of the tile
        if existing_tile.owner_id != user.id:
            logger.warning(
                f"User {user.id} denied deletion of tile {tile_id} - not the owner"
            )
            raise HTTPException(
                status_code=403,
                detail="Access denied. Only the tile owner can delete this tile.",
            )

        # Delete the tile
        deleted = await tile_service.delete(tile_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Tile not found for deletion")

        return {"message": "Tile deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete tile {tile_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete tile")


@router.get(
    "/organization/{organization_id}/owner/{owner_id}",
    response_model=List[TileResponse],
)
async def get_tiles_by_owner(
    organization_id: int,
    owner_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> List[TileResponse]:
    """
    Get tiles by owner in a specific organization.

    Args:
        organization_id: Organization ID
        owner_id: Owner ID to filter tiles
        session: Database session dependency
        user: Current authenticated user

    Returns:
        List of tiles owned by the specified user

    Raises:
        HTTPException: 400 if invalid parameters, 403 if access denied
    """
    logger.info(
        f"User {user.id} requesting tiles for owner {owner_id} in "
        f"organization {organization_id}"
    )

    # Check if user belongs to the specified organization
    user_service = UserService(session)
    is_user_in_organization = await user_service.is_user_in_organization(
        user.id, organization_id
    )
    if not is_user_in_organization:
        logger.warning(
            f"User {user.id} denied access to organization {organization_id}"
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied. You don't belong to the specified organization.",
        )

    try:
        tile_service = TileService(session)
        tiles = await tile_service.get_by_owner(owner_id, organization_id)

        return tiles
    except Exception as e:
        logger.error(f"Failed to get tiles by owner: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve tiles")


@router.get("/dashboard/{dashboard_id}", response_model=List[TileResponse])
async def get_tiles_by_dashboard(
    dashboard_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> List[TileResponse]:
    """
    Get all tiles used in a specific dashboard.

    Args:
        dashboard_id: Dashboard ID to get tiles for
        session: Database session dependency
        user: Current authenticated user

    Returns:
        List of tiles used in the dashboard

    Raises:
        HTTPException: 404 if dashboard not found, 403 if access denied
    """
    logger.info(f"User {user.id} requesting tiles for dashboard {dashboard_id}")

    try:
        # First check if the dashboard exists and get its organization
        dashboard = await session.get(Dashboard, dashboard_id)

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Check if user has access to the dashboard's organization
        user_service = UserService(session)
        is_user_in_organization = await user_service.is_user_in_organization(
            user.id, dashboard.organization_id
        )
        if not is_user_in_organization:
            logger.warning(f"User {user.id} denied access to dashboard {dashboard_id}")
            raise HTTPException(
                status_code=403,
                detail="Access denied. You don't have access to this dashboard.",
            )

        # Get tiles for the dashboard
        tile_service = TileService(session)
        tiles = await tile_service.get_by_dashboard_id(dashboard_id)

        return tiles
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get tiles for dashboard {dashboard_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve tiles")


@router.post("/{tile_id}/metrics/{metric_id}")
async def associate_metric_with_tile(
    tile_id: int,
    metric_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Associate a metric with a tile.

    Args:
        tile_id: ID of the tile
        metric_id: ID of the metric to associate
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Success message

    Raises:
        HTTPException: 404 if tile or metric not found, 403 if access denied,
        409 if already associated
    """
    logger.info(f"User {user.id} associating metric {metric_id} with tile {tile_id}")

    try:
        # Validate tile exists and user has access
        tile_service = TileService(session)
        tile = await tile_service.get_by_id(tile_id)

        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")

        # Check if user is the owner of the tile
        if tile.owner_id != user.id:
            logger.warning(
                f"User {user.id} denied access to tile {tile_id} - not the owner"
            )
            raise HTTPException(
                status_code=403,
                detail="Access denied. Only the tile owner can associate "
                "metrics with this tile.",
            )

        # Validate metric exists and user has access
        metric_service = MetricService(session)
        metric = await metric_service.get_by_id(metric_id)

        if not metric:
            raise HTTPException(status_code=404, detail="Metric not found")

        # Check if user has access to the metric's owner organization
        # Note: We need to check if the metric owner belongs to the same
        # organization as the tile. For now, we'll allow if the user has access
        # to the tile's organization. This could be enhanced to check
        # metric-specific permissions

        # Associate the metric with the tile
        success = await tile_service.associate_metric(tile_id, metric_id)

        if not success:
            raise HTTPException(
                status_code=409, detail="Metric is already associated with this tile."
            )

        return {
            "message": f"Metric {metric_id} successfully associated with tile {tile_id}"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to associate metric {metric_id} with tile {tile_id}: {e}")
        raise HTTPException(
            status_code=500, detail="Failed to associate metric with tile"
        )


@router.delete("/{tile_id}/metrics/{metric_id}")
async def remove_metric_from_tile(
    tile_id: int,
    metric_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Remove association between a metric and a tile.

    Args:
        tile_id: ID of the tile
        metric_id: ID of the metric to remove
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Success message

    Raises:
        HTTPException: 404 if tile not found or association doesn't exist,
        403 if access denied
    """
    logger.info(f"User {user.id} removing metric {metric_id} from tile {tile_id}")

    try:
        # Validate tile exists and user has access
        tile_service = TileService(session)
        tile = await tile_service.get_by_id(tile_id)

        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")

        # Check if user is the owner of the tile
        if tile.owner_id != user.id:
            logger.warning(
                f"User {user.id} denied access to tile {tile_id} - not the owner"
            )
            raise HTTPException(
                status_code=403,
                detail="Access denied. Only the tile owner can remove "
                "metrics from this tile.",
            )

        # Remove the association
        success = await tile_service.remove_metric_association(tile_id, metric_id)

        if not success:
            raise HTTPException(
                status_code=404, detail="Association between metric and tile not found."
            )

        return {
            "message": f"Metric {metric_id} successfully removed from tile {tile_id}"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to remove metric {metric_id} from tile {tile_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to remove metric from tile")


@router.put("/{tile_id}/metrics/order", response_model=MetricOrderResponse)
async def update_metric_order(
    tile_id: int,
    order_request: MetricOrderUpdateRequest,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> MetricOrderResponse:
    """
    Update the order of metrics in a tile.

    Args:
        tile_id: ID of the tile
        order_request: Request containing metric IDs and their new orders
        session: Database session dependency
        user: Current authenticated user

    Returns:
        MetricOrderResponse with success message and ordered metric IDs

    Raises:
        HTTPException: 404 if tile not found, 403 if access denied,
        400 if invalid metric IDs provided
    """
    logger.info(f"User {user.id} updating metric order for tile {tile_id}")

    try:
        # Validate tile exists and user has access
        tile_service = TileService(session)
        tile = await tile_service.get_by_id(tile_id)

        if not tile:
            raise HTTPException(status_code=404, detail="Tile not found")

        # Check if user is the owner of the tile
        if tile.owner_id != user.id:
            logger.warning(
                f"User {user.id} denied access to tile {tile_id} - not the owner"
            )
            raise HTTPException(
                status_code=403,
                detail="Access denied. Only the tile owner can reorder "
                "metrics in this tile.",
            )

        # Convert request to dict format for service layer
        metric_orders = [
            {"metric_id": mo.metric_id, "order": mo.order}
            for mo in order_request.metric_orders
        ]

        # Update the metric orders
        ordered_metric_ids = await tile_service.update_metric_orders(
            tile_id, metric_orders
        )

        if not ordered_metric_ids:
            raise HTTPException(
                status_code=400,
                detail="Invalid metric IDs provided. "
                "All metrics must belong to this tile.",
            )

        return MetricOrderResponse(
            message=f"Successfully updated metric order for tile {tile_id}",
            ordered_metric_ids=ordered_metric_ids,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update metric order for tile {tile_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to update metric order")
