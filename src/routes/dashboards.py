import hashlib
import logging
import time
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Form, Body, status
from fastapi.responses import StreamingResponse

# Use direct SQL delete instead of ORM delete to avoid relationship issues
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import selectinload

from ..db.database import DbSessionDep
from ..sources.nats import NATSService
from ..sources.nats.singleton import get_nats_client
from ..models.common import PaginationInfo
from ..models.sql_dashboards import (
    Dashboard,
    DashboardCreate,
    DashboardList,
    DashboardListResponse,
    DashboardOwnerInfo,
    DashboardResponse,
    DashboardSortOption,
    DashboardUpdate,
)
from ..models.sql_dashboards_tiles import DashboardTile, DashboardTilesUpdateRequest
from ..models.sql_metrics_tile import MetricTile
from ..models.sql_tiles import Tile
from ..models.sql_users import AuthenticatedUser, User
from ..models.sql_user_dashboard_preferences import (
    UserDashboardPreferenceUpdate,
    UserDashboardPreferenceResponse,
)
from ..models.sql_user_preferences import (
    UserPreferencesUpdate,
    UserPreferencesResponse,
)
from ..models.sql_dashboard_shares import (
    DashboardShareCreate,
    DashboardShareResponse,
)
from ..services.service_user import UserService
from ..services.service_user_preferences import UserPreferencesService
from ..services.service_dashboard_enhanced import EnhancedDashboardService
from ..services.service_dashboard_stream import DashboardStreamService
from ..services.service_tile import TileService
from ..services.service_user_tile_metric_preferences import (
    UserTileMetricPreferencesService,
)
from ..utils.auth import CurrentUser
from ..utils.utils import serialize_datetime

router = APIRouter(prefix="/api/v1/dashboards", tags=["dashboards"])

logger = logging.getLogger(__name__)


async def get_nats_service(session: DbSessionDep) -> NATSService:
    """Get NATS service for streaming endpoints"""
    try:
        nats_client = await get_nats_client()
        return NATSService(nats_client, session)
    except Exception as e:
        logger.error(f"Failed to get NATS client: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="NATS service is temporarily unavailable",
        )


async def validate_dashboard_access(
    dashboard: Dashboard,
    user: AuthenticatedUser,
    session: DbSessionDep,
    action: str = "access"
) -> None:
    """
    Validate if user has access to a dashboard.
    Users in the same organization can access any dashboard in that organization.

    Args:
        dashboard: The dashboard to check access for
        user: The authenticated user
        session: Database session
        action: Description of the action being performed (for error messages)

    Raises:
        HTTPException: If user doesn't have access to the dashboard
    """
    user_repo = UserService(session)

    # If dashboard is public, allow access
    if dashboard.is_public:
        return

    # If user is the owner, allow access
    if dashboard.owner_id == user.id:
        return

    # Check if user belongs to the same organization as the dashboard
    if dashboard.organization_id:
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, dashboard.organization_id
        )
        if is_user_in_organization:
            # Users in the same organization can access any dashboard in that org
            return

        raise HTTPException(
            status_code=403,
            detail=f"Access denied. You don't have permission to {action} this dashboard.",
        )

    # If no organization, only owner can access
    raise HTTPException(
        status_code=403,
        detail=f"Access denied. Dashboard is not public and you don't have permission to {action} it.",
    )


@router.get("/owners")
async def get_owners(
    organization_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> List[DashboardOwnerInfo]:
    """
    Get all unique owners of dashboards in a specific organization.

    Args:
        organization_id: The ID of the organization to query
        session: Database session dependency
        user: Current authenticated user

    Returns:
        List of unique dashboard owners in the organization

    Raises:
        HTTPException: 400 if organization_id is invalid, 403 if access denied
    """
    # Input validation
    if organization_id <= 0:
        raise HTTPException(
            status_code=400, detail="Organization ID must be a positive integer"
        )

    logger.info(
        f"User {user.id} requesting dashboard owners for organization {organization_id}"
    )

    user_repo = UserService(session)

    # Check if user belongs to the specified organization
    is_user_in_organization = await user_repo.is_user_in_organization(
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
        statement = (
            select(
                User.id,
                User.name,
                User.email,
                User.username,
                User.picture,
            )
            .select_from(Dashboard)
            .join(User, Dashboard.owner_id == User.id)
            .where(Dashboard.organization_id == organization_id)
            .distinct()
        )
        result = await session.execute(statement)
        owners_data = result.all()
        logger.debug(f"Owners data: {owners_data}")

        if not owners_data:
            logger.info(f"No dashboard owners found for organization {organization_id}")
            return []

        # Convert to DashboardOwnerInfo format using list comprehension for
        # better performance
        owner_info_list = [
            DashboardOwnerInfo(
                id=owner.id,
                name=owner.name,
                email=owner.email,
                username=owner.username,
                picture=owner.picture,
            )
            for owner in owners_data
        ]

        logger.info(
            f"Found {len(owner_info_list)} unique dashboard owners for "
            f"organization {organization_id}"
        )
        return owner_info_list

    except Exception as e:
        logger.error(
            f"Error fetching dashboard owners for organization {organization_id}: {
                str(e)
            }"
        )
        raise HTTPException(
            status_code=500,
            detail="Internal server error while fetching dashboard owners",
        )


@router.get("/tags")
async def get_tags(
    organization_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> List[str]:
    """
    Get all unique tags from dashboards in a specific organization.

    Args:
        organization_id: The ID of the organization to query
        session: Database session dependency
        user: Current authenticated user

    Returns:
        List of unique, sorted tags from dashboards in the organization

    Raises:
        HTTPException: 400 if organization_id is invalid, 403 if access denied
    """
    # Input validation
    if organization_id <= 0:
        raise HTTPException(
            status_code=400, detail="Organization ID must be a positive integer"
        )

    logger.info(
        f"User {user.id} requesting dashboard tags for organization {organization_id}"
    )

    user_repo = UserService(session)

    # Check if user belongs to the specified organization
    is_user_in_organization = await user_repo.is_user_in_organization(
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
        # Query for all tags from dashboards in this organization
        statement = (
            select(Dashboard.tags)
            .where(Dashboard.organization_id == organization_id)
            .where(Dashboard.tags.isnot(None))
        )

        result = await session.execute(statement)
        tags_results = result.scalars().all()

        if not tags_results:
            logger.info(f"No tags found for organization {organization_id}")
            return []

        # Flatten and deduplicate tags using set operations for better performance
        all_tags = set()
        for tags in tags_results:
            if tags:  # Check if tags is not None and not empty
                all_tags.update(tags)

        # Convert to sorted list
        sorted_tags = sorted(list(all_tags))

        logger.info(
            f"Found {len(sorted_tags)} unique tags for organization {organization_id}"
        )
        return sorted_tags

    except Exception as e:
        logger.error(
            f"Error fetching dashboard tags for organization {organization_id}: {
                str(e)
            }"
        )
        raise HTTPException(
            status_code=500,
            detail="Internal server error while fetching dashboard tags",
        )


# Dashboard endpoints
@router.post("/")
async def create_dashboard(
    dashboard: DashboardCreate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> Dashboard:
    """
    Create a new dashboard
    """
    user_repo = UserService(session)

    # Check if user belongs to the organization (organization_id is mandatory)
    is_user_in_organization = await user_repo.is_user_in_organization(
        user.id, dashboard.organization_id
    )
    if not is_user_in_organization:
        raise HTTPException(400, "User must belong to organization to create dashboard")

    if dashboard.owner_id != user.id:
        raise HTTPException(400, "User must be the owner of the dashboard")

    # Set a default color if none provided
    if not dashboard.color:
        # Use a hash of the name or a random color since we don't have an ID yet
        name_hash = hashlib.md5(dashboard.name.encode()).hexdigest()
        color_index = int(name_hash[:8], 16) % 8
        dashboard.color = get_dashboard_color(color_index)

    # Create the dashboard instance
    new_dashboard = Dashboard(
        name=dashboard.name,
        description=dashboard.description,
        is_draft=dashboard.is_draft,
        is_public=dashboard.is_public,
        image_url=dashboard.image_url,
        thumbnail_url=dashboard.thumbnail_url,
        color=dashboard.color,
        tags=dashboard.tags,
        meta=dashboard.meta,
        owner_id=dashboard.owner_id,
        organization_id=dashboard.organization_id,
    )

    session.add(new_dashboard)
    await session.commit()
    await session.refresh(new_dashboard)
    return new_dashboard


@router.get("/enhanced")
async def list_dashboards_enhanced(
    session: DbSessionDep,
    sort_by: DashboardSortOption = DashboardSortOption.CREATED_DATE,
    filter_type: Optional[str] = "all",  # "all" | "created_by_me" | "pinned"
    organizations: Optional[str] = None,  # comma-separated values
    user: AuthenticatedUser = CurrentUser,
) -> DashboardListResponse:
    """
    Enhanced dashboard list with sections and metadata

    Returns dashboards organized in sections: pinned, created_by_me, and all
    """

    user_id = user.id
    logger.info(
        f"list_dashboards_enhanced called for user: {user_id}, "
        f"sort_by: {sort_by}, filter: {filter_type}"
    )

    user_repo = UserService(session)
    # Get all user's organization IDs
    user_orgs = await user_repo.get_user_organizations(user.id)
    user_org_ids = [org.id for org in user_orgs]
    logger.info(f"User {user_id} belongs to organizations: {user_org_ids}")

    if not user_org_ids:
        logger.warning(f"No organizations found for user {user_id}")
        from ..models.sql_dashboards import DashboardSections
        return DashboardListResponse(
            sections=DashboardSections(pinned=[], created_by_me=[], all=[]),
            total_count=0,
            metadata={"sort_by": sort_by, "filter": filter_type}
        )

    # Parse organizations parameter
    selected_orgs = user_org_ids
    if organizations:
        try:
            org_ids = [
                int(org_id.strip())
                for org_id in organizations.split(",")
                if org_id.strip()
            ]
            # Ensure all provided organization_ids are accessible by the user
            if not all(org_id in user_org_ids for org_id in org_ids):
                raise HTTPException(
                    status_code=400,
                    detail="Organizations are not accessible by the user",
                )
            selected_orgs = org_ids
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid organizations. Use comma-separated integers.",
            )

    try:
        # Get enhanced dashboard list
        dashboard_list = await EnhancedDashboardService.get_enhanced_dashboard_list(
            session=session,
            user_id=user_id,
            organization_ids=selected_orgs,
            sort_by=sort_by,
            filter_type=filter_type,
        )

        logger.info(f"Returning response with {dashboard_list.total_count} total dashboards")
        return dashboard_list

    except Exception as e:
        logger.error(f"Error listing enhanced dashboards: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/")
async def list_dashboards(
    session: DbSessionDep,
    sort_by: DashboardSortOption = DashboardSortOption.CREATED_DATE,
    organizations: Optional[str] = None,  # comma-separated values
    owners: Optional[str] = None,  # comma-separated values
    # pinned: Optional[bool] = False,
    name: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[str] = None,  # comma-separated values
    page: int = 1,
    page_size: int = 10,
    user: AuthenticatedUser = CurrentUser,
) -> DashboardList:
    """
    Enhanced dashboard list with metadata
    """

    user_id = user.id
    logger.info(
        f"list_dashboards called for user: {user_id}, "
        f"org_id: {organizations}, sort_by: {sort_by}"
    )

    user_repo = UserService(session)
    # Get all user's organization IDs
    user_orgs = await user_repo.get_user_organizations(user.id)
    user_org_ids = [org.id for org in user_orgs]
    logger.info(f"User {user_id} belongs to organizations: {user_org_ids}")

    # TODO: optmise by using SQL query to filter orgs when select dashboards.
    # Parse organizations parameter
    selected_orgs: list[int] = []
    if organizations:
        try:
            org_ids = [
                int(org_id.strip())
                for org_id in organizations.split(",")
                if org_id.strip()
            ]
            # Ensure all provided organization_ids are accessible by the user
            if not all(org_id in user_org_ids for org_id in org_ids):
                raise HTTPException(
                    status_code=400,
                    detail="Organizations are not accessible by the user",
                )
            selected_orgs = org_ids
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid organizations. Use comma-separated integers.",
            )
    else:
        selected_orgs = user_org_ids

    if len(selected_orgs) == 0:
        logger.warning(f"No organizations found for user {user_id}")
        return DashboardList(
            data=[],
            pagination=PaginationInfo.create(
                page=page,
                page_size=page_size,
                total_count=0,
            ),
        )

    # Start with base dashboard query - load owner information via relationship

    base_query = (
        select(Dashboard)
        .where(
            or_(
                Dashboard.organization_id.in_(selected_orgs),
                Dashboard.is_public,
            )
        )
        .options(selectinload(Dashboard.tiles))
        .options(selectinload(Dashboard.owner))
    )

    # Apply filters
    if name:
        base_query = base_query.where(Dashboard.name.ilike(f"%{name}%"))

    if description:
        base_query = base_query.where(Dashboard.description.ilike(f"%{description}%"))

    # Parse tags parameter
    if tags:
        try:
            tag_list = [tag.strip() for tag in tags.split(",") if tag.strip()]
            # Filter by tags (assuming tags is a JSON array field)
            for tag in tag_list:
                base_query = base_query.where(Dashboard.tags.contains([tag]))
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="Invalid tags parameter format. Use comma-separated strings.",
            )

    # Parse owners parameter
    if owners:
        try:
            owner_ids = [
                int(owner_id.strip())
                for owner_id in owners.split(",")
                if owner_id.strip()
            ]
            base_query = base_query.where(Dashboard.owner_id.in_(owner_ids))
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid owners parameter format. Use comma-separated integers.",
            )

    # # #  # TODO: this can be better done - the UI requests a list of pinned
    # dashboards and
    # the
    # if pinned is not None:
    #     # Join with user preferences to check pinned status
    #     base_query = base_query.join(
    #         UserDashboardPreference,
    #         and_(
    #             Dashboard.id == UserDashboardPreference.dashboard_id,
    #             UserDashboardPreference.user_id == user_id,
    #             UserDashboardPreference.is_pinned == pinned,
    #         ),
    #         isouter=True,
    #     )

    # Apply sorting
    if sort_by == DashboardSortOption.CREATED_DATE:
        base_query = base_query.order_by(Dashboard.created_at.desc())
    elif sort_by == DashboardSortOption.UPDATED_DATE:
        base_query = base_query.order_by(
            Dashboard.created_at.desc()
        )  # Using created_at as proxy for now
    elif sort_by == DashboardSortOption.NAME:
        base_query = base_query.order_by(Dashboard.name.asc())
    elif sort_by == DashboardSortOption.OWNER:
        base_query = base_query.order_by(Dashboard.owner.name.asc())
    elif sort_by == DashboardSortOption.MANUAL:
        # TODO: this can be improved by querying with the owner id
        pass
        # # For manual sorting, we'll need to join with preferences
        # base_query = base_query.join(
        #     UserDashboardPreference,
        #     and_(
        #         Dashboard.id == UserDashboardPreference.dashboard_id,
        #         UserDashboardPreference.user_id == user_id,
        #     ),
        #     isouter=True,
        # )
        # base_query = base_query.order_by(
        #     UserDashboardPreference.display_order.asc().nulls_last(),
        #     Dashboard.name.asc(),
        # )

    # Execute the query
    result = await session.execute(base_query)
    dashboards = result.scalars().all()
    logger.debug(f"Dashboards: {dashboards}")

    data: List[DashboardResponse] = []

    for dashboard in dashboards:
        if dashboard.owner:
            logger.debug(f"Owner: {dashboard.owner.name} ({dashboard.owner.email})")
            # Convert Dashboard to DashboardResponse with owner info
            dashboard_response = DashboardResponse(
                id=dashboard.id,
                name=dashboard.name,
                description=dashboard.description,
                is_draft=dashboard.is_draft,
                is_public=dashboard.is_public,
                image_url=dashboard.image_url,
                thumbnail_url=dashboard.thumbnail_url,
                color=dashboard.color,
                tags=dashboard.tags,
                meta=dashboard.meta,
                owner_id=dashboard.owner_id,
                organization_id=dashboard.organization_id,
                tiles=dashboard.tiles,
                created_at=serialize_datetime(dashboard.created_at),
                updated_at=serialize_datetime(dashboard.updated_at),
                owner=DashboardOwnerInfo(
                    id=dashboard.owner.id,
                    name=dashboard.owner.name,
                    email=dashboard.owner.email,
                    username=dashboard.owner.username,
                    picture=dashboard.owner.picture,
                ),
            )
            data.append(dashboard_response)
        else:
            raise HTTPException(
                status_code=500,
                detail="Owner not loaded",
            )

    # TODO: this can be improve with query limits but not a big deal as now.
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    paginated_all = data[start_idx:end_idx]

    # Dashboard objects already have owner relationship loaded via selectinload

    # Create pagination info
    pagination = PaginationInfo.create(
        page=page, page_size=page_size, total_count=len(dashboards)
    )

    response = DashboardList(
        data=paginated_all,
        pagination=pagination,
    )
    return response


@router.put("/{dashboard_id}")
async def update_dashboard(
    dashboard_id: int,
    dashboard_update: DashboardUpdate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> Dashboard:
    """
    Update an existing dashboard
    """
    # Get the existing dashboard
    existing_dashboard = await session.get(Dashboard, dashboard_id)
    if not existing_dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")

    # Check if user has permission to update this dashboard
    user_repo = UserService(session)

    # Only the owner can update the dashboard
    if existing_dashboard.owner_id != user.id:
        raise HTTPException(
            status_code=403, detail="Only the dashboard owner can update the dashboard"
        )

    # Check if user belongs to the organization (if dashboard has one)
    if existing_dashboard.organization_id:
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, existing_dashboard.organization_id
        )
        if not is_user_in_organization:
            raise HTTPException(
                status_code=403,
                detail="Access denied. You don't belong to the organization "
                "this dashboard belongs to.",
            )

    # Update only the fields that are provided
    update_data = dashboard_update.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        if hasattr(existing_dashboard, field):
            setattr(existing_dashboard, field, value)

    # Save the updated dashboard
    session.add(existing_dashboard)
    await session.commit()
    await session.refresh(existing_dashboard)

    # Reload the dashboard with tiles and owner to return complete data
    updated_dashboard = await session.execute(
        select(Dashboard)
        .where(Dashboard.id == dashboard_id)
        .options(selectinload(Dashboard.tiles))
        .options(selectinload(Dashboard.owner))
    )
    return updated_dashboard.scalar_one()


@router.delete("/{dashboard_id}")
async def delete_dashboard(
    dashboard_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
):
    """
    Delete an existing dashboard

    This endpoint removes the dashboard and its tile associations while preserving
    the actual tile objects and other associated entities. Only the dashboard
    owner can delete their dashboards.
    """
    logger.info(f"User {user.id} attempting to delete dashboard {dashboard_id}")

    # Get the existing dashboard with tiles loaded to log what will be affected
    existing_dashboard = await session.execute(
        select(Dashboard)
        .where(Dashboard.id == dashboard_id)
        .options(selectinload(Dashboard.tiles))
    )
    existing_dashboard = existing_dashboard.scalar_one_or_none()

    if not existing_dashboard:
        logger.warning(f"Dashboard {dashboard_id} not found for deletion")
        raise HTTPException(status_code=404, detail="Dashboard not found")

    # Check if user has permission to delete this dashboard
    user_repo = UserService(session)

    # Only the owner can delete the dashboard
    # if existing_dashboard.owner_id != user.id:
    #     logger.warning(
    #         f"User {user.id} attempted to delete dashboard {dashboard_id} owned by {
    #             existing_dashboard.owner_id
    #         }"
    #     )
    #     raise HTTPException(
    #         status_code=403, detail="Only the dashboard owner can delete the dashboard"
    #     )

    # Check if user belongs to the organization (if dashboard has one)
    if existing_dashboard.organization_id:
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, existing_dashboard.organization_id
        )
        if not is_user_in_organization:
            logger.warning(
                f"User {user.id} denied access to delete dashboard "
                f"{dashboard_id} in organization "
                f"{existing_dashboard.organization_id}"
            )
            raise HTTPException(
                status_code=403,
                detail="Access denied. You don't belong to the organization "
                "this dashboard belongs to.",
            )

    # Log what will be affected
    tile_count = len(existing_dashboard.tiles) if existing_dashboard.tiles else 0
    logger.info(
        f"Deleting dashboard {dashboard_id} '{existing_dashboard.name}' with {
            tile_count
        } tile associations"
    )

    if tile_count > 0:
        logger.info(
            "Tile associations will be removed but tiles themselves will be preserved"
        )
        for tile_assoc in existing_dashboard.tiles:
            logger.debug(
                f"Will remove tile association: dashboard_id={
                    tile_assoc.dashboard_id
                }, tile_id={tile_assoc.tile_id}"
            )

    try:
        tiles_to_delete = []
        tiles_to_preserve = []
        if tile_count > 0:
            logger.info(
                f"Analyzing {tile_count} tiles associated with dashboard {dashboard_id}"
            )

            # Get all tiles associated with this dashboard
            for tile_assoc in existing_dashboard.tiles:
                tile_id = tile_assoc.tile_id

                # Check if this tile is associated with any other dashboards
                other_dashboard_associations = await session.execute(
                    select(DashboardTile)
                    .where(DashboardTile.tile_id == tile_id)
                    .where(DashboardTile.dashboard_id != dashboard_id)
                )
                other_associations = other_dashboard_associations.scalars().all()

                if not other_associations:
                    # Tile is only associated with this dashboard, mark for deletion
                    tiles_to_delete.append(tile_id)
                    logger.debug(
                        f"Tile {tile_id} will be deleted (only in this dashboard)"
                    )
                else:
                    # Tile is associated with other dashboards, preserve it
                    tiles_to_preserve.append(tile_id)
                    logger.debug(
                        f"Tile {tile_id} will be preserved (used in other dashboards)"
                    )

            # First delete all DashboardTile associations for this dashboard
            logger.info(
                f"Removing {tile_count} tile associations from dashboard {dashboard_id}"
            )

            dashboard_tile_delete = delete(DashboardTile).where(
                DashboardTile.dashboard_id == dashboard_id
            )
            await session.execute(dashboard_tile_delete)
            logger.debug(f"Deleted {tile_count} DashboardTile associations")

            # Commit the DashboardTile deletions before proceeding
            await session.commit()
            logger.debug("Committed DashboardTile deletions")

            # Refresh the dashboard object to clear the tiles relationship from memory
            await session.refresh(existing_dashboard)
            logger.debug("Refreshed dashboard object")

            # Delete tiles that are only associated with this dashboard
            if tiles_to_delete:
                logger.info(
                    f"Deleting {len(tiles_to_delete)} tiles that are only "
                    "in this dashboard"
                )

                for tile_id in tiles_to_delete:
                    # First delete MetricTile associations for this tile
                    metric_tile_associations = await session.execute(
                        select(MetricTile).where(MetricTile.tile_id == tile_id)
                    )
                    metric_tiles = metric_tile_associations.scalars().all()

                    for metric_tile in metric_tiles:
                        await session.delete(metric_tile)
                        logger.debug(
                            f"Deleted metric-tile association: "
                            f"metric_id={metric_tile.metric_id}, "
                            f"tile_id={metric_tile.tile_id}"
                        )

                    # Then delete the tile itself
                    tile_to_delete = await session.get(Tile, tile_id)
                    if tile_to_delete:
                        await session.delete(tile_to_delete)
                        logger.debug(f"Deleted tile {tile_id}")

                # Commit the tile deletions
                await session.commit()
                logger.debug("Committed tile deletions")

        # Now delete the dashboard itself
        await session.delete(existing_dashboard)
        await session.commit()

        logger.info(
            f"Successfully deleted dashboard {dashboard_id}, {
                len(tiles_to_delete)
            } tiles, "
            f"and {tile_count} tile associations. Preserved {
                len(tiles_to_preserve)
            } tiles."
        )

        return {
            "message": "Dashboard deleted successfully",
            "dashboard_id": dashboard_id,
            "tiles_deleted": len(tiles_to_delete),
            "tiles_preserved": len(tiles_to_preserve),
            "tile_associations_removed": tile_count,
            "note": (
                "Tiles used only in this dashboard were deleted. "
                "Tiles used in other dashboards were preserved."
            ),
        }

    except Exception as e:
        logger.error(f"Error deleting dashboard {dashboard_id}: {str(e)}")
        await session.rollback()
        raise HTTPException(
            status_code=500, detail=f"Failed to delete dashboard: {str(e)}"
        )


@router.get("/{dashboard_id}")
async def get_dashboard(
    dashboard_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> DashboardResponse:
    """
    Get a specific dashboard by ID
    """
    # Get the dashboard with tiles and owner loaded
    dashboard = await session.execute(
        select(Dashboard)
        .where(Dashboard.id == dashboard_id)
        .options(selectinload(Dashboard.tiles))
        .options(selectinload(Dashboard.owner))
    )
    dashboard = dashboard.scalar_one_or_none()
    if not dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")

    # Check if user has access to this dashboard
    await validate_dashboard_access(dashboard, user, session, "view")

    # Convert to DashboardResponse with owner info
    if not dashboard.owner:
        raise HTTPException(
            status_code=500,
            detail="Owner not loaded",
        )

    return DashboardResponse(
        id=dashboard.id,
        name=dashboard.name,
        description=dashboard.description,
        is_draft=dashboard.is_draft,
        is_public=dashboard.is_public,
        image_url=dashboard.image_url,
        thumbnail_url=dashboard.thumbnail_url,
        color=dashboard.color,
        tags=dashboard.tags,
        meta=dashboard.meta,
        owner_id=dashboard.owner_id,
        organization_id=dashboard.organization_id,
        tiles=dashboard.tiles,
        created_at=serialize_datetime(dashboard.created_at),
        updated_at=serialize_datetime(dashboard.updated_at),
        owner=DashboardOwnerInfo(
            id=dashboard.owner.id,
            name=dashboard.owner.name,
            email=dashboard.owner.email,
            username=dashboard.owner.username,
            picture=dashboard.owner.picture,
        ),
    )


@router.get("/{dashboard_id}/stream")
async def stream_dashboard_data(
    dashboard_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> StreamingResponse:
    """
    Stream ALL tiles data for a dashboard via a single SSE connection.

    This endpoint is optimized for dashboard loading performance:
    - Uses 1 HTTP connection instead of N (avoids browser connection limits)
    - Backend queries all tiles' metrics in parallel
    - Frontend receives all data through a single stream

    Events emitted:
    - tile_info: Tile metadata (one per tile)
    - metric_result: Individual metric results with tile_id field
    - error: Error events
    - done: Stream completion with summary

    Args:
        dashboard_id: The ID of the dashboard to stream

    Returns:
        StreamingResponse with SSE events
    """
    # Get dashboard with tiles loaded
    dashboard = await session.execute(
        select(Dashboard)
        .where(Dashboard.id == dashboard_id)
        .options(selectinload(Dashboard.tiles))
    )
    dashboard = dashboard.scalar_one_or_none()

    if not dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")

    # Validate access
    await validate_dashboard_access(dashboard, user, session, "view")

    # Get tile IDs from dashboard
    tile_ids = [dt.tile_id for dt in dashboard.tiles]

    if not tile_ids:
        # Return empty stream for dashboard with no tiles
        async def empty_stream():
            from src.models.sql_tile_stream import StreamDoneEvent
            yield f"data: {StreamDoneEvent(total_metrics=0, successful_metrics=0, failed_metrics=0).model_dump_json()}\n\n"

        return StreamingResponse(
            empty_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # Get full tiles with metrics
    tile_service = TileService(session)
    tiles = await tile_service.get_tiles_with_metrics(tile_ids)

    # Get user's metric order preferences for all tiles in this dashboard
    # Returns dict: tile_id -> (metric_id -> display_order)
    user_metric_preferences: dict[int, dict[int, int]] = {}
    for tile_id in tile_ids:
        tile_prefs = await UserTileMetricPreferencesService.get_user_metric_preferences(
            session, user.id, tile_id
        )
        if tile_prefs:
            user_metric_preferences[tile_id] = tile_prefs

    # Create NATS service and stream service
    try:
        nats_client = await get_nats_client()
        nats_service = NATSService(nats_client, session)
    except Exception as e:
        logger.error(f"Failed to get NATS client: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="NATS service is temporarily unavailable",
        )

    stream_service = DashboardStreamService(nats_service)

    return StreamingResponse(
        stream_service.stream_dashboard_data(dashboard, tiles, user, user_metric_preferences),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{dashboard_id}/tiles/{tile_id}")
async def add_tile_to_dashboard(
    dashboard_id: int,
    tile_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Add a tile to a dashboard.

    Args:
        dashboard_id: The ID of the dashboard to add the tile to
        tile_id: The ID of the tile to add
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Dictionary with success message and details

    Raises:
        HTTPException: 404 if dashboard or tile not found, 403 if access denied
    """
    logger.info(
        f"User {user.id} attempting to add tile {tile_id} to dashboard {dashboard_id}"
    )

    # Get the dashboard with owner and organization loaded
    dashboard = await session.execute(
        select(Dashboard)
        .where(Dashboard.id == dashboard_id)
        .options(selectinload(Dashboard.owner))
        .options(selectinload(Dashboard.organization))
    )
    dashboard = dashboard.scalar_one_or_none()

    if not dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")

    # Check if user is the owner of the dashboard
    if dashboard.owner_id != user.id:
        logger.warning(
            f"User {user.id} denied access to dashboard {dashboard_id} - not the owner"
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied. Only the dashboard owner can add tiles.",
        )

    # Get the tile with organization loaded
    tile = await session.execute(
        select(Tile).where(Tile.id == tile_id).options(selectinload(Tile.organization))
    )
    tile = tile.scalar_one_or_none()

    if not tile:
        raise HTTPException(status_code=404, detail="Tile not found")

    # Check if both dashboard and tile belong to the same organization as the user
    user_repo = UserService(session)

    # Check if user belongs to dashboard's organization
    is_user_in_dashboard_org = await user_repo.is_user_in_organization(
        user.id, dashboard.organization_id
    )
    if not is_user_in_dashboard_org:
        logger.warning(
            f"User {user.id} denied access to dashboard {
                dashboard_id
            } - not in organization {dashboard.organization_id}"
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied. You don't belong to the dashboard's organization.",
        )

    # Check if user belongs to tile's organization
    is_user_in_tile_org = await user_repo.is_user_in_organization(
        user.id, tile.organization_id
    )
    if not is_user_in_tile_org:
        logger.warning(
            f"User {user.id} denied access to tile {tile_id} - not in organization {tile.organization_id}"
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied. You don't belong to the tile's organization.",
        )

    # Check if dashboard and tile belong to the same organization
    if dashboard.organization_id != tile.organization_id:
        logger.warning(
            f"Dashboard {dashboard_id} and tile {tile_id} belong to different organizations"
        )
        raise HTTPException(
            status_code=400,
            detail="Dashboard and tile must belong to the same organization.",
        )

    # Check if tile is already in the dashboard
    existing_association = await session.execute(
        select(DashboardTile)
        .where(DashboardTile.dashboard_id == dashboard_id)
        .where(DashboardTile.tile_id == tile_id)
    )
    existing_association = existing_association.scalar_one_or_none()

    if existing_association:
        logger.info(f"Tile {tile_id} is already in dashboard {dashboard_id}")
        return {
            "message": "Tile is already in the dashboard",
            "dashboard_id": dashboard_id,
            "tile_id": tile_id,
            "status": "already_exists",
        }

    # Create the association
    try:
        # Get the next available order position
        existing_tiles = await session.execute(
            select(DashboardTile).where(DashboardTile.dashboard_id == dashboard_id)
        )
        existing_tiles = existing_tiles.scalars().all()

        # Calculate the next order value (place at the end)
        next_order = (
            max([tile_assoc.order for tile_assoc in existing_tiles], default=0) + 1
        )

        # Create the dashboard-tile association
        dashboard_tile = DashboardTile(
            dashboard_id=dashboard_id,
            tile_id=tile_id,
            order=next_order,
        )

        session.add(dashboard_tile)
        await session.commit()

        logger.info(f"Successfully added tile {tile_id} to dashboard {dashboard_id}")

        return {
            "message": "Tile added to dashboard successfully",
            "dashboard_id": dashboard_id,
            "tile_id": tile_id,
            "order": next_order,
            "status": "added",
        }

    except Exception as e:
        logger.error(
            f"Error adding tile {tile_id} to dashboard {dashboard_id}: {str(e)}"
        )
        await session.rollback()
        raise HTTPException(
            status_code=500, detail=f"Failed to add tile to dashboard: {str(e)}"
        )


@router.put("/{dashboard_id}/tiles/update")
async def update_dashboard_tiles(
    dashboard_id: int,
    request: DashboardTilesUpdateRequest,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
):
    """
    Update tiles associated with a dashboard.

    This endpoint allows updating the order of multiple tiles
    within a dashboard in a single request.

    Args:
        dashboard_id: ID of the dashboard to update tiles for
        request: DashboardTilesUpdateRequest containing list of tile updates
        session: Database session dependency
        user: Current authenticated user

    Returns:
        Success message with updated tile count

    Raises:
        HTTPException: 400 if validation fails, 403 if access denied, 404 if dashboard not found
    """

    logger.info(
        f"User {user.id} requesting to update tiles for dashboard {dashboard_id}"
    )

    # Get the dashboard and verify user access
    dashboard = await session.execute(
        select(Dashboard).where(Dashboard.id == dashboard_id)
    )
    dashboard = dashboard.scalar_one_or_none()

    if not dashboard:
        logger.warning(f"Dashboard {dashboard_id} not found")
        raise HTTPException(status_code=404, detail="Dashboard not found")

    # Check if user belongs to the dashboard's organization
    user_repo = UserService(session)
    is_user_in_organization = await user_repo.is_user_in_organization(
        user.id, dashboard.organization_id
    )
    if not is_user_in_organization:
        logger.warning(
            f"User {user.id} denied access to dashboard {dashboard_id} in organization {
                dashboard.organization_id
            }"
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied. You don't have access to this dashboard.",
        )

    try:
        # Validate that all tiles in the request exist and belong to the dashboard
        tile_ids = [tile.tile_id for tile in request.tiles]

        # Get existing dashboard tiles
        existing_tiles = await session.execute(
            select(DashboardTile).where(DashboardTile.dashboard_id == dashboard_id)
        )
        existing_tiles = existing_tiles.scalars().all()
        existing_tile_ids = {tile.tile_id for tile in existing_tiles}

        # Check if all requested tiles exist in the dashboard
        missing_tiles = set(tile_ids) - existing_tile_ids
        if missing_tiles:
            logger.warning(
                f"Tiles {missing_tiles} not found in dashboard {dashboard_id}"
            )
            raise HTTPException(
                status_code=400,
                detail=f"Tiles {
                    list(missing_tiles)
                } are not associated with this dashboard",
            )

        # Update each tile
        updated_count = 0
        for tile_update in request.tiles:
            # Find the existing dashboard tile
            dashboard_tile = next(
                (dt for dt in existing_tiles if dt.tile_id == tile_update.tile_id), None
            )

            if dashboard_tile:
                # Update the order field
                dashboard_tile.order = tile_update.order
                updated_count += 1

        # Commit all changes
        await session.commit()

        logger.info(
            f"Successfully updated {updated_count} tiles in dashboard {dashboard_id}"
        )

        return {
            "message": f"Successfully updated {updated_count} tiles in dashboard",
            "dashboard_id": dashboard_id,
            "updated_tiles_count": updated_count,
            "status": "success",
        }

    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        logger.error(f"Error updating tiles for dashboard {dashboard_id}: {str(e)}")
        await session.rollback()
        raise HTTPException(
            status_code=500, detail=f"Failed to update dashboard tiles: {str(e)}"
        )


def get_dashboard_color(id: int) -> str:
    colors = [
        "#FF5733",
        "#33FF57",
        "#3357FF",
        "#FF33F5",
        "#F5FF33",
        "#33FFF5",
        "#FF9633",
        "#9633FF",
    ]
    return colors[id % len(colors)]


# Dashboard pinning endpoints
@router.post("/{dashboard_id}/pin")
async def pin_dashboard(
    dashboard_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> UserDashboardPreferenceResponse:
    """
    Pin a dashboard for the current user
    """
    try:
        # Verify dashboard exists and user has access
        dashboard = await session.execute(
            select(Dashboard).where(Dashboard.id == dashboard_id)
        )
        dashboard = dashboard.scalar_one_or_none()

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Check if user has access to this dashboard
        await validate_dashboard_access(dashboard, user, session, "pin")

        # Pin the dashboard
        pref = await UserPreferencesService.pin_dashboard(session, user.id, dashboard_id)

        logger.info(f"User {user.id} pinned dashboard {dashboard_id}")
        return pref

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error pinning dashboard {dashboard_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to pin dashboard")


@router.delete("/{dashboard_id}/pin")
async def unpin_dashboard(
    dashboard_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Unpin a dashboard for the current user
    """
    try:
        # Verify dashboard exists and user has access
        dashboard = await session.execute(
            select(Dashboard).where(Dashboard.id == dashboard_id)
        )
        dashboard = dashboard.scalar_one_or_none()

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Check if user has access to this dashboard
        await validate_dashboard_access(dashboard, user, session, "unpin")

        success = await UserPreferencesService.unpin_dashboard(
            session, user.id, dashboard_id
        )

        logger.info(f"User {user.id} unpinned dashboard {dashboard_id}")
        return {"success": success}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error unpinning dashboard {dashboard_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to unpin dashboard")


# Dashboard ordering endpoints
@router.put("/order")
async def update_dashboard_order(
    dashboard_ids: List[int],
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Update the display order for multiple dashboards
    """
    try:
        user_repo = UserService(session)

        # Validate that user has access to all dashboards
        user_orgs = await user_repo.get_user_organizations(user.id)
        user_org_ids = [org.id for org in user_orgs]

        for dashboard_id in dashboard_ids:
            dashboard = await session.execute(
                select(Dashboard).where(Dashboard.id == dashboard_id)
            )
            dashboard = dashboard.scalar_one_or_none()

            if not dashboard or dashboard.organization_id not in user_org_ids:
                raise HTTPException(
                    status_code=403,
                    detail=f"You don't have access to dashboard {dashboard_id}",
                )

        # Update the order
        success = await UserPreferencesService.update_dashboard_order(
            session, user.id, dashboard_ids
        )

        logger.info(f"User {user.id} updated dashboard order")
        return {"success": success}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating dashboard order: {e}")
        raise HTTPException(status_code=500, detail="Failed to update dashboard order")


# Dashboard sharing endpoints
@router.post("/{dashboard_id}/share")
async def share_dashboard(
    dashboard_id: int,
    request: DashboardShareCreate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> DashboardShareResponse:
    """
    Create a shareable link for a dashboard
    """
    try:
        # Verify dashboard exists and user has access
        dashboard = await session.execute(
            select(Dashboard).where(Dashboard.id == dashboard_id)
        )
        dashboard = dashboard.scalar_one_or_none()

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Check if user has access to this dashboard
        user_repo = UserService(session)
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, dashboard.organization_id
        )
        if not is_user_in_organization:
            raise HTTPException(
                status_code=403, detail="You don't have access to this dashboard"
            )

        # Check if already shared
        existing_share = await UserPreferencesService.get_dashboard_share(
            session, dashboard_id
        )
        if existing_share:
            # Return existing share
            base_url = "https://app.domain.com"  # Configure this
            share_url = f"{base_url}/shared/dashboards/{existing_share.share_token}"
            return DashboardShareResponse(
                id=existing_share.id,
                dashboard_id=existing_share.dashboard_id,
                share_token=existing_share.share_token,
                created_by=existing_share.created_by,
                expires_at=existing_share.expires_at,
                is_active=existing_share.is_active,
                access_count=existing_share.access_count,
                share_url=share_url,
                created_at=serialize_datetime(existing_share.created_at),
                updated_at=serialize_datetime(existing_share.updated_at),
            )

        # Create new share
        share = await UserPreferencesService.create_dashboard_share(
            session=session,
            dashboard_id=dashboard_id,
            created_by=user.id,
            expires_in_days=request.expires_in_days,
        )

        logger.info(f"User {user.id} shared dashboard {dashboard_id}")
        return share

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error sharing dashboard {dashboard_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to share dashboard")


@router.delete("/{dashboard_id}/share")
async def revoke_dashboard_share(
    dashboard_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Revoke sharing for a dashboard
    """
    try:
        # Verify dashboard exists and user has access
        dashboard = await session.execute(
            select(Dashboard).where(Dashboard.id == dashboard_id)
        )
        dashboard = dashboard.scalar_one_or_none()

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Check if user has access to this dashboard
        user_repo = UserService(session)
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, dashboard.organization_id
        )
        if not is_user_in_organization:
            raise HTTPException(
                status_code=403, detail="You don't have access to this dashboard"
            )

        # Revoke share
        success = await UserPreferencesService.revoke_dashboard_share(
            session, dashboard_id
        )

        logger.info(f"User {user.id} revoked share for dashboard {dashboard_id}")
        return {"success": success}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error revoking dashboard share {dashboard_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to revoke dashboard share")


# User preferences endpoints
@router.get("/user/preferences")
async def get_user_dashboard_preferences(
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> UserPreferencesResponse:
    """
    Get user's global dashboard preferences
    """
    try:
        prefs = await UserPreferencesService.get_user_preferences(session, user.id)
        return prefs

    except Exception as e:
        logger.error(f"Error getting user preferences: {e}")
        raise HTTPException(status_code=500, detail="Failed to get user preferences")


@router.put("/user/preferences")
async def update_user_dashboard_preferences(
    request: UserPreferencesUpdate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> UserPreferencesResponse:
    """
    Update user's global dashboard preferences
    """
    try:
        prefs = await UserPreferencesService.update_user_preferences(
            session=session,
            user_id=user.id,
            default_sort=request.default_sort,
            default_view=request.default_view,
            show_thumbnails=request.show_thumbnails,
        )

        logger.info(f"User {user.id} updated dashboard preferences")
        return prefs

    except Exception as e:
        logger.error(f"Error updating user preferences: {e}")
        raise HTTPException(status_code=500, detail="Failed to update user preferences")


@router.patch("/{dashboard_id}/preferences")
async def update_dashboard_preferences(
    dashboard_id: int,
    request: UserDashboardPreferenceUpdate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> UserDashboardPreferenceResponse:
    """
    Update dashboard display preferences (color, order)
    """
    try:
        # Verify dashboard exists and user has access
        dashboard = await session.execute(
            select(Dashboard).where(Dashboard.id == dashboard_id)
        )
        dashboard = dashboard.scalar_one_or_none()

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Check if user has access to this dashboard
        user_repo = UserService(session)
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, dashboard.organization_id
        )
        if not is_user_in_organization:
            raise HTTPException(
                status_code=403, detail="You don't have access to this dashboard"
            )

        # Update dashboard preferences
        pref = await UserPreferencesService.update_dashboard_preferences(
            session=session,
            user_id=user.id,
            dashboard_id=dashboard_id,
            color=request.color,
            display_order=request.display_order,
        )

        logger.info(f"User {user.id} updated preferences for dashboard {dashboard_id}")
        return pref

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating dashboard preferences: {e}")
        raise HTTPException(
            status_code=500, detail="Failed to update dashboard preferences"
        )


# Dashboard image/thumbnail endpoints
@router.post("/{dashboard_id}/image")
async def set_dashboard_image_url(
    dashboard_id: int,
    image_url: str = Body(..., embed=True),
    session: DbSessionDep = None,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Set a thumbnail image URL for a dashboard (URL-based)
    """
    try:
        # Verify dashboard exists and user has access
        dashboard = await session.execute(
            select(Dashboard).where(Dashboard.id == dashboard_id)
        )
        dashboard = dashboard.scalar_one_or_none()

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Check if user has access to this dashboard
        user_repo = UserService(session)
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, dashboard.organization_id
        )
        if not is_user_in_organization:
            raise HTTPException(
                status_code=403, detail="You don't have access to this dashboard"
            )

        # Update dashboard with thumbnail URL
        dashboard.thumbnail_url = image_url
        session.add(dashboard)
        await session.commit()

        logger.info(f"User {user.id} set image for dashboard {dashboard_id}")
        return {"thumbnail_url": dashboard.thumbnail_url}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error setting dashboard image: {e}")
        raise HTTPException(status_code=500, detail="Failed to set dashboard image")


@router.delete("/{dashboard_id}/image")
async def delete_dashboard_image(
    dashboard_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> dict:
    """
    Remove the thumbnail image for a dashboard
    """
    try:
        # Verify dashboard exists and user has access
        dashboard = await session.execute(
            select(Dashboard).where(Dashboard.id == dashboard_id)
        )
        dashboard = dashboard.scalar_one_or_none()

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Check if user has access to this dashboard
        user_repo = UserService(session)
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, dashboard.organization_id
        )
        if not is_user_in_organization:
            raise HTTPException(
                status_code=403, detail="You don't have access to this dashboard"
            )

        if not dashboard.thumbnail_url:
            return {"success": False, "message": "No image to delete"}

        # Remove thumbnail URL
        dashboard.thumbnail_url = None
        session.add(dashboard)
        await session.commit()

        logger.info(f"User {user.id} removed image from dashboard {dashboard_id}")
        return {"success": True, "message": "Image removed successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting dashboard image: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete dashboard image")


@router.post("/{dashboard_id}/upload-image")
async def upload_dashboard_image_file(
    dashboard_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
    file: UploadFile = File(...),
) -> dict:
    """
    Upload a local image file as a dashboard thumbnail
    """
    from ..utils.file_storage import storage_service, FileValidationError

    try:
        # Verify dashboard exists and user has access
        dashboard = await session.execute(
            select(Dashboard).where(Dashboard.id == dashboard_id)
        )
        dashboard = dashboard.scalar_one_or_none()

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Check if user has access to this dashboard
        user_repo = UserService(session)
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, dashboard.organization_id
        )
        if not is_user_in_organization:
            raise HTTPException(
                status_code=403, detail="You don't have access to this dashboard"
            )

        # Read file content
        file_content = await file.read()
        content_type = file.content_type or "application/octet-stream"

        # Upload file and get URLs
        try:
            image_url, thumbnail_url = await storage_service.upload_file(
                file_content=file_content,
                filename=file.filename or "upload",
                content_type=content_type,
                folder=f"dashboard-{dashboard_id}"
            )
        except FileValidationError as e:
            raise HTTPException(status_code=400, detail=str(e))

        # Store old URLs for cleanup after commit
        old_thumbnail_url = dashboard.thumbnail_url
        old_image_url = dashboard.image_url

        # Update dashboard with new URLs
        dashboard.image_url = image_url
        dashboard.thumbnail_url = thumbnail_url
        session.add(dashboard)
        await session.commit()

        # Delete old images after successful database commit
        if old_thumbnail_url:
            await storage_service.delete_file(old_thumbnail_url)
        if old_image_url:
            await storage_service.delete_file(old_image_url)

        logger.info(f"User {user.id} uploaded image for dashboard {dashboard_id}")
        return {
            "image_url": dashboard.image_url,
            "thumbnail_url": dashboard.thumbnail_url,
            "message": "Image uploaded successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading dashboard image: {e}")
        raise HTTPException(status_code=500, detail="Failed to upload dashboard image")
