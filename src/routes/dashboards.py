import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import selectinload

from db.database import DbSessionDep
from models.sql_dashboards import (
    Dashboard,
    DashboardBase,
    DashboardCreate,
    DashboardSortOption,
    DashboardUpdate,
)
from models.sql_pagination import PaginationInfo
from models.sql_users import User
from services.service_user import UserService
from utils.auth import CurrentUser

router = APIRouter(prefix="/api/v1/dashboards", tags=["dashboards"])

logger = logging.getLogger(__name__)


class DashboardOwnerInfo(BaseModel):
    """Owner information for dashboard response"""

    id: int
    name: str
    email: str
    username: str
    picture: Optional[str] = None


class DashboardResponse(DashboardBase):
    owner: DashboardOwnerInfo


class DashboardList(BaseModel):
    """Response for enhanced dashboard list endpoint"""

    data: List[DashboardResponse] = Field(description="List of dashboards")
    pagination: PaginationInfo = Field(description="Pagination information")


# Dashboard endpoints
@router.post("/")
async def create_dashboard(
    dashboard: DashboardCreate,
    session: DbSessionDep,
    user: User = CurrentUser,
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
        import hashlib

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


@router.get("/")
async def list_dashboards(
    session: DbSessionDep,
    sort_by: DashboardSortOption = DashboardSortOption.CREATED_DATE,
    organizations: Optional[
        str
    ] = None,  # Changed to str to handle comma-separated values
    owners: Optional[str] = None,  # Changed to str to handle comma-separated values
    # pinned: Optional[bool] = False,
    name: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[str] = None,  # Changed to str to handle comma-separated values
    page: int = 1,
    page_size: int = 10,
    user: User = CurrentUser,
) -> DashboardList:
    """
    Enhanced dashboard list with metadata
    """

    user_id = user.id
    logger.info(
        f"list_dashboards called for user: {user_id}, org_id: {organizations}, sort_by: {sort_by}"
    )

    user_repo = UserService(session)
    # Get all user's organization IDs
    user_orgs = await user_repo.get_user_organizations(user.id)
    user_org_ids = [org.id for org in user_orgs]
    logger.info(f"User {user_id} belongs to organizations: {user_org_ids}")

    # TODO: this can be optimised by using SQL query to filter orgs when select dashboards.
    # Parse organizations parameter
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
                    detail="One or more organization_id values are not accessible by the user",
                )
            organizations = org_ids
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid organizations parameter format. Use comma-separated integers.",
            )
    else:
        organizations = user_org_ids

    if len(organizations) == 0:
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
        .where(or_(Dashboard.organization_id.in_(organizations), Dashboard.is_public))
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

    # # TODO: this can be better done - the UI requests a list of pinned dashboards and the requests a list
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
    print(f"Dashboards: {dashboards}")

    for dashboard in dashboards:
        if dashboard.owner:
            print(f"Owner: {dashboard.owner.name} ({dashboard.owner.email})")
        else:
            raise HTTPException(
                status_code=500,
                detail="Owner not loaded",
            )

    # TODO: this can be improve with query limits but not a big deal as now.
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    paginated_all = dashboards[start_idx:end_idx]

    # Dashboard objects already have owner relationship loaded via selectinload

    # Create pagination info
    pagination = PaginationInfo.create(
        page=page, page_size=page_size, total_count=len(dashboards)
    )

    response = DashboardList(
        data=paginated_all,
        pagination=pagination,
    )
    print(f"Response: {response.data[0].owner.name}")
    print(f"Response: {response}")
    return response

    # #TODO: ? this should be part of the dashboard, not the user preferences
    #     logger.info(f"Getting share statuses for {len(all_dashboards)} dashboards")
    #     share_statuses = {}
    #     for dashboard in all_dashboards:
    #         share = await user_preference_service.get_dashboard_share(str(dashboard.id))
    #         if share:
    #             base_url = config.app_base_url or "https://app.domain.com"
    #             share_statuses[str(dashboard.id)] = DashboardShareStatus(
    #                 is_shared=True,
    #                 share_url=f"{base_url}/shared/dashboards/{share.share_token}",
    #                 expires_at=share.expires_at,
    #             )
    #     logger.info(f"Found {len(share_statuses)} shared dashboards")

    # TODO: this can be improved by querying with the owner id
    #     # Helper function to enhance dashboard with metadata
    #     async def enhance_dashboard(dashboard: Dashboard) -> EnhancedDashboard:
    #         logger.debug(f"Enhancing dashboard {dashboard.id}: {dashboard.name}")
    #         # Get owner info
    #         owner_info = DashboardOwner(
    #             id=dashboard.created_by or "unknown",
    #             name="Unknown",
    #             email="",
    #             initials="?",
    #         )
    # TODO: this can be improved by querying with the owner id
    #         # Get user preference for this dashboard
    #         pref = user_preferences.get(str(dashboard.id))
    #         is_pinned = pref.is_pinned if pref else False
    #         pinned_at = pref.pinned_at if pref else None
    #         user_color = pref.color if pref else None
    #         display_order = pref.display_order if pref else None

    #     # Enhance all dashboards
    #     logger.info(f"Starting enhancement of {len(all_dashboards)} dashboards")
    #     enhanced_dashboards = []
    #     for i, dashboard in enumerate(all_dashboards):
    #         logger.debug(
    #             f"Enhancing dashboard {i + 1}/{len(all_dashboards)}: {dashboard.id}"
    #         )
    #         try:
    #             enhanced = await enhance_dashboard(dashboard)
    #             enhanced_dashboards.append(enhanced)
    #             logger.debug(f"Successfully enhanced dashboard {dashboard.id}")
    #         except Exception as e:
    #             logger.error(
    #                 f"Failed to enhance dashboard {dashboard.id}: {e}", exc_info=True
    #             )
    #     logger.info(f"Enhanced {len(enhanced_dashboards)} dashboards successfully")

    #     # Sort dashboards
    #     logger.info(f"Sorting {len(enhanced_dashboards)} dashboards by: {sort_by}")
    #     if sort_by == DashboardSortOption.MANUAL:
    #         enhanced_dashboards.sort(
    #             key=lambda d: (d.display_order or float("inf"), d.created_at),
    #             reverse=True,
    #         )
    #     elif sort_by == DashboardSortOption.CREATED_DATE:
    #         enhanced_dashboards.sort(key=lambda d: d.created_at, reverse=True)
    #     elif sort_by == DashboardSortOption.UPDATED_DATE:
    #         enhanced_dashboards.sort(key=lambda d: d.updated_at, reverse=True)
    #     elif sort_by == DashboardSortOption.NAME:
    #         enhanced_dashboards.sort(key=lambda d: d.name.lower())
    #     elif sort_by == DashboardSortOption.OWNER:
    #         enhanced_dashboards.sort(key=lambda d: d.owner.name.lower())

    #     # Build sections
    #     logger.info(f"Building dashboard sections for user {user_id}")
    #     pinned = [d for d in enhanced_dashboards if d.is_pinned]
    #     created_by_me = [d for d in enhanced_dashboards if d.owner.id == user_id]
    #     all_dashboards_list = enhanced_dashboards
    #     logger.info(
    #         f"Sections - Pinned: {len(pinned)}, Created by me: {len(created_by_me)}, All: {len(all_dashboards_list)}"
    #     )

    #     # Apply filter if specified
    #     if filter == "pinned":
    #         all_dashboards_list = pinned
    #         logger.info(
    #             f"Applied 'pinned' filter, showing {len(all_dashboards_list)} dashboards"
    #         )
    #     elif filter == "created_by_me":
    #         all_dashboards_list = created_by_me
    #         logger.info(
    #             f"Applied 'created_by_me' filter, showing {len(all_dashboards_list)} dashboards"
    #         )

    #     response = DashboardListResponse(
    #         sections={
    #             "pinned": pinned,
    #             "created_by_me": created_by_me,
    #             "all": all_dashboards_list,
    #         },
    #         total_count=len(enhanced_dashboards),
    #         metadata={"sort_by": sort_by, "filter": filter},
    #     )
    #     logger.info(f"Returning response with {response.total_count} total dashboards")
    #     return response
    # except Exception as e:
    #     logger.error(f"Error listing dashboards: {str(e)}")
    #     raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.put("/{dashboard_id}")
async def update_dashboard(
    dashboard_id: int,
    dashboard_update: DashboardUpdate,
    session: DbSessionDep,
    user: User = CurrentUser,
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
                detail="Access denied. You don't belong to the organization this dashboard belongs to.",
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
    return existing_dashboard


@router.delete("/{dashboard_id}")
async def delete_dashboard(
    dashboard_id: int,
    session: DbSessionDep,
    user: User = CurrentUser,
):
    """
    Delete an existing dashboard
    """
    # Get the existing dashboard
    existing_dashboard = await session.get(Dashboard, dashboard_id)
    if not existing_dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")

    # Check if user has permission to delete this dashboard
    user_repo = UserService(session)

    # Only the owner can delete the dashboard
    if existing_dashboard.owner_id != user.id:
        raise HTTPException(
            status_code=403, detail="Only the dashboard owner can delete the dashboard"
        )

    # Check if user belongs to the organization (if dashboard has one)
    if existing_dashboard.organization_id:
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, existing_dashboard.organization_id
        )
        if not is_user_in_organization:
            raise HTTPException(
                status_code=403,
                detail="Access denied. You don't belong to the organization this dashboard belongs to.",
            )

    # Delete the dashboard
    await session.delete(existing_dashboard)
    await session.commit()

    return {"message": "Dashboard deleted successfully"}


@router.get("/{dashboard_id}")
async def get_dashboard(
    dashboard_id: int,
    session: DbSessionDep,
    user: User = CurrentUser,
) -> Dashboard:
    """
    Get a specific dashboard by ID
    """
    # Get the dashboard
    dashboard = await session.get(Dashboard, dashboard_id)
    if not dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")

    # Check if user has access to this dashboard
    user_repo = UserService(session)

    # If dashboard is public, allow access
    if dashboard.is_public:
        return dashboard

    # If dashboard is not public, check if user belongs to the organization
    if dashboard.organization_id:
        is_user_in_organization = await user_repo.is_user_in_organization(
            user.id, dashboard.organization_id
        )
        if not is_user_in_organization:
            raise HTTPException(
                status_code=403,
                detail="Access denied. Dashboard is not public and you don't belong to the organization.",
            )

    # If user is the owner, allow access
    if dashboard.owner_id == user.id:
        return dashboard

    raise HTTPException(
        status_code=403,
        detail="Access denied. Dashboard is not public and you don't have permission to view it.",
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
