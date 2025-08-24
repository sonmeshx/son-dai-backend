import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, func, or_, select

from db.database import DbSessionDep
from models.sql_models import (
    Dashboard,
    DashboardListResponse,
    DashboardOwner,
    DashboardSortOption,
    EnhancedDashboard,
    PaginationInfo,
    User,
    UserDashboardPreference,
    UserRepository,
)
from utils.auth import CurrentUser

router = APIRouter(prefix="/api/v1/dashboards", tags=["dashboards"])

logger = logging.getLogger(__name__)


# Dashboard endpoints
@router.post("/")
async def create_dashboard(
    dashboard: Dashboard,
    session: DbSessionDep,
    user: User = CurrentUser,
) -> Dashboard:
    """
    Create a new dashboard
    """
    user_repo = UserRepository(session)

    is_user_in_organization = await user_repo.is_user_in_organization(
        user.id, dashboard.organization_id
    )

    if not is_user_in_organization:
        raise HTTPException(400, "User must belong to organization to create dashboard")

    if dashboard.owner_id != user.id:
        raise HTTPException(400, "User must be the owner of the dashboard")

    session.add(dashboard)
    await session.commit()
    await session.refresh(dashboard)
    return dashboard


@router.get("/")
async def list_dashboards(
    session: DbSessionDep,
    sort_by: DashboardSortOption = DashboardSortOption.CREATED_DATE,
    organizations: Optional[
        str
    ] = None,  # Changed to str to handle comma-separated values
    owners: Optional[str] = None,  # Changed to str to handle comma-separated values
    pinned: Optional[bool] = False,
    name: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[str] = None,  # Changed to str to handle comma-separated values
    page: int = 1,
    page_size: int = 10,
    user: User = CurrentUser,
) -> DashboardListResponse:
    """
    Enhanced dashboard list with metadata
    """

    user_id = user.id
    logger.info(
        f"list_dashboards called for user: {user_id}, org_id: {organizations}, sort_by: {sort_by}"
    )

    user_repo = UserRepository(session)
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
        return DashboardListResponse(
            dashboards=[],
            pagination=PaginationInfo(
                page=page,
                page_size=page_size,
                total_count=0,
                total_pages=0,
                has_next=False,
                has_previous=False,
            ),
        )

    # Start with base dashboard query - join with User to get owner information
    base_query = (
        select(Dashboard, User)
        .join(User, Dashboard.owner_id == User.id)
        .where(or_(Dashboard.organization_id.in_(organizations), Dashboard.is_public))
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

    if pinned is not None:
        # Join with user preferences to check pinned status
        base_query = base_query.join(
            UserDashboardPreference,
            and_(
                Dashboard.id == UserDashboardPreference.dashboard_id,
                UserDashboardPreference.user_id == user_id,
                UserDashboardPreference.is_pinned == pinned,
            ),
            isouter=True,
        )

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
        base_query = base_query.join(User, Dashboard.owner_id == User.id)
        base_query = base_query.order_by(User.username.asc())
    elif sort_by == DashboardSortOption.MANUAL:
        # For manual sorting, we'll need to join with preferences
        base_query = base_query.join(
            UserDashboardPreference,
            and_(
                Dashboard.id == UserDashboardPreference.dashboard_id,
                UserDashboardPreference.user_id == user_id,
            ),
            isouter=True,
        )
        base_query = base_query.order_by(
            UserDashboardPreference.display_order.asc().nulls_last(),
            Dashboard.name.asc(),
        )

    # Get Owner info

    # Execute the query
    result = await session.execute(base_query)
    dashboard_user_pairs = result.all()

    # Get user preferences for pinned dashboards and display order
    # TODO: mixing preferences and listing dashboards is not good idea
    user_prefs_query = select(UserDashboardPreference).where(
        UserDashboardPreference.user_id == user_id
    )
    user_prefs_result = await session.execute(user_prefs_query)
    user_prefs = {pref.dashboard_id: pref for pref in user_prefs_result.scalars().all()}

    enhanced_dashboards = []
    for dashboard, owner in dashboard_user_pairs:
        # Create enhanced dashboard object
        enhanced_dashboard = EnhancedDashboard(
            id=dashboard.id,
            name=dashboard.name,
            description=dashboard.description,
            tile_count=dashboard.tile_count,
            is_pinned=user_prefs.get(dashboard.id, {}).get("is_pinned", False),
            pinned_at=user_prefs.get(dashboard.id, {}).get("pinned_at"),
            thumbnail_url=dashboard.thumbnail_url,
            color=user_prefs.get(dashboard.id, {}).get("color") or dashboard.color,
            owner=DashboardOwner(
                id=owner.id,
                full_name=owner.full_name,
                email=owner.email,
                picture=owner.picture,
            ),
            is_shared=len(dashboard.dashboard_shares) > 0
            if dashboard.dashboard_shares
            else False,
            share_status=None,  # TODO: Implement share status logic
            tags=list(dashboard.tags) if dashboard.tags else [],
            display_order=user_prefs.get(dashboard.id, {}).get("display_order"),
        )

        enhanced_dashboards.append(enhanced_dashboard)

    # TODO: this can be improve with query limits but not a big deal as now.
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    paginated_all = enhanced_dashboards[start_idx:end_idx]

    # Create pagination info
    pagination = PaginationInfo.create(
        page=page, page_size=page_size, total_count=len(enhanced_dashboards)
    )
    return DashboardListResponse(
        data=paginated_all,
        pagination=pagination,
    )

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
    #         if dashboard.created_by:
    #             try:
    #                 logger.debug(
    #                     f"Getting user details for dashboard owner: {dashboard.created_by}"
    #                 )
    #                 user_details = await postgres_service.get_user_details(
    #                     dashboard.created_by
    #                 )
    #                 if user_details:
    #                     logger.debug(f"Found user details for {dashboard.created_by}")
    #                     first_name = user_details.get("first_name", "")
    #                     last_name = user_details.get("last_name", "")
    #                     full_name = f"{first_name} {last_name}".strip()
    #                     initials = "".join(
    #                         [n[0].upper() for n in full_name.split() if n]
    #                     )[:2]

    #                     owner_info = DashboardOwner(
    #                         id=dashboard.created_by,
    #                         name=full_name or "Unknown",
    #                         email=user_details.get("email", ""),
    #                         initials=initials or "?",
    #                     )
    #             except Exception as e:
    #                 logger.warning(
    #                     f"Failed to get owner info for {dashboard.created_by}: {e}"
    #                 )

    #         # Get user preference for this dashboard
    #         pref = user_preferences.get(str(dashboard.id))
    #         is_pinned = pref.is_pinned if pref else False
    #         pinned_at = pref.pinned_at if pref else None
    #         user_color = pref.color if pref else None
    #         display_order = pref.display_order if pref else None

    #         # Generate default color if none set
    #         if not dashboard.color and not user_color:
    #             # Use dashboard ID to generate consistent color
    #             colors = [
    #                 "#FF5733",
    #                 "#33FF57",
    #                 "#3357FF",
    #                 "#FF33F5",
    #                 "#F5FF33",
    #                 "#33FFF5",
    #                 "#FF9633",
    #                 "#9633FF",
    #             ]
    #             hash_val = hash(str(dashboard.id))
    #             dashboard.color = colors[hash_val % len(colors)]

    #         return EnhancedDashboard(
    #             id=str(dashboard.id),
    #             name=dashboard.name,
    #             description=dashboard.description,
    #             tile_count=len(dashboard.tile_ids),
    #             is_pinned=is_pinned,
    #             pinned_at=pinned_at,
    #             thumbnail_path=dashboard.thumbnail_path,
    #             color=user_color or dashboard.color,
    #             owner=owner_info,
    #             created_at=dashboard.created_at,
    #             updated_at=dashboard.updated_at,
    #             is_shared=str(dashboard.id) in share_statuses,
    #             share_status=share_statuses.get(str(dashboard.id)),
    #             tags=dashboard.tags or [],
    #             display_order=display_order,
    #         )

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


@router.put("/")
async def update_dashboard(
    dashboard: Dashboard,
    session: DbSessionDep,
    user: User = CurrentUser,
):
    print(dashboard)
