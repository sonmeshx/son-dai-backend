import logging
from typing import Dict, List, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.orm import selectinload

from ..db.database import DbSessionDep
from ..models.sql_dashboards import (
    Dashboard,
    DashboardOwnerInfo,
    DashboardResponse,
    DashboardSortOption,
    EnhancedDashboardResponse,
    DashboardSections,
    DashboardListResponse,
)
from ..models.sql_dashboard_shares import DashboardShare
from ..models.sql_user_dashboard_preferences import UserDashboardPreference
from ..models.sql_users import User
from ..services.service_user_preferences import UserPreferencesService
from ..utils.utils import serialize_datetime

logger = logging.getLogger(__name__)


class EnhancedDashboardService:
    """Service for enhanced dashboard operations including pinning and sharing"""

    @staticmethod
    async def get_enhanced_dashboard_list(
        session: DbSessionDep,
        user_id: int,
        organization_ids: List[int],
        sort_by: DashboardSortOption = DashboardSortOption.CREATED_DATE,
        filter_type: Optional[str] = "all",  # "all" | "created_by_me" | "pinned"
    ) -> DashboardListResponse:
        """
        Get enhanced dashboard list with sections and metadata

        Returns dashboards organized in sections: pinned, created_by_me, and all
        """

        # Get all accessible dashboards with owner info and tiles
        stmt = (
            select(Dashboard)
            .options(selectinload(Dashboard.owner))
            .options(selectinload(Dashboard.tiles))
            .where(Dashboard.organization_id.in_(organization_ids))
        )
        result = await session.execute(stmt)
        all_dashboards = result.scalars().all()

        # Get user preferences for all dashboards
        user_preferences = await UserPreferencesService.get_user_dashboard_preferences(
            session, user_id
        )

        # Get share statuses for all dashboards
        share_statuses = {}
        dashboard_ids = [d.id for d in all_dashboards]
        if dashboard_ids:
            shares_stmt = select(DashboardShare).where(
                and_(
                    DashboardShare.dashboard_id.in_(dashboard_ids),
                    DashboardShare.is_active == True,
                )
            )
            shares_result = await session.execute(shares_stmt)
            shares = shares_result.scalars().all()

            for share in shares:
                base_url = "https://app.domain.com"  # Configure this
                share_statuses[share.dashboard_id] = {
                    "is_shared": True,
                    "share_url": f"{base_url}/shared/dashboards/{share.share_token}",
                    "expires_at": serialize_datetime(share.expires_at) if share.expires_at else None,
                }

        # Enhance all dashboards with metadata
        enhanced_dashboards = []
        for dashboard in all_dashboards:
            enhanced = await EnhancedDashboardService._enhance_dashboard(
                dashboard, user_id, user_preferences, share_statuses
            )
            enhanced_dashboards.append(enhanced)

        # Sort dashboards
        enhanced_dashboards = EnhancedDashboardService._sort_dashboards(
            enhanced_dashboards, sort_by
        )

        # Build sections
        pinned = [d for d in enhanced_dashboards if d.is_pinned]
        created_by_me = [d for d in enhanced_dashboards if d.owner_id == user_id]
        all_dashboards_list = enhanced_dashboards

        # Apply filter if specified
        if filter_type == "pinned":
            all_dashboards_list = pinned
        elif filter_type == "created_by_me":
            all_dashboards_list = created_by_me

        sections = DashboardSections(
            pinned=pinned,
            created_by_me=created_by_me,
            all=all_dashboards_list,
        )

        return DashboardListResponse(
            sections=sections,
            total_count=len(enhanced_dashboards),
            metadata={"sort_by": sort_by, "filter": filter_type},
        )

    @staticmethod
    async def _enhance_dashboard(
        dashboard: Dashboard,
        user_id: int,
        user_preferences: Dict[int, UserDashboardPreference],
        share_statuses: Dict[int, Dict],
    ) -> EnhancedDashboardResponse:
        """Enhance dashboard with metadata"""

        # Get owner info
        owner_info = DashboardOwnerInfo(
            id=dashboard.owner.id,
            name=dashboard.owner.name,
            email=dashboard.owner.email,
            username=dashboard.owner.username,
            picture=dashboard.owner.picture,
        )

        # Get user preference for this dashboard
        pref = user_preferences.get(dashboard.id)
        is_pinned = pref.is_pinned if pref else False
        pinned_at = serialize_datetime(pref.pinned_at) if pref and pref.pinned_at else None
        user_color = pref.color if pref else None
        display_order = pref.display_order if pref else None

        # Generate default color if none set
        if not dashboard.color and not user_color:
            # Use dashboard ID to generate consistent color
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
            dashboard.color = colors[dashboard.id % len(colors)]

        # Get share status
        share_status = share_statuses.get(dashboard.id, {})

        return EnhancedDashboardResponse(
            id=dashboard.id,
            name=dashboard.name,
            description=dashboard.description,
            is_draft=dashboard.is_draft,
            is_public=dashboard.is_public,
            image_url=dashboard.image_url,
            thumbnail_url=dashboard.thumbnail_url,
            color=user_color or dashboard.color,
            tags=dashboard.tags,
            meta=dashboard.meta,
            owner_id=dashboard.owner_id,
            organization_id=dashboard.organization_id,
            created_at=serialize_datetime(dashboard.created_at),
            updated_at=serialize_datetime(dashboard.updated_at),
            tiles=dashboard.tiles,  # Include tiles for tile_count property
            owner=owner_info,
            is_pinned=is_pinned,
            pinned_at=pinned_at,
            display_order=display_order,
            is_shared=share_status.get("is_shared", False),
            share_url=share_status.get("share_url"),
            share_expires_at=share_status.get("expires_at"),
        )

    @staticmethod
    def _sort_dashboards(
        dashboards: List[EnhancedDashboardResponse], sort_by: DashboardSortOption
    ) -> List[EnhancedDashboardResponse]:
        """Sort dashboards based on sort option"""

        if sort_by == DashboardSortOption.MANUAL:
            # Sort by display_order, then by created_at desc
            dashboards.sort(
                key=lambda d: (
                    d.display_order if d.display_order is not None else float("inf"),
                    d.created_at,
                ),
                reverse=True,
            )
        elif sort_by == DashboardSortOption.CREATED_DATE:
            dashboards.sort(key=lambda d: d.created_at, reverse=True)
        elif sort_by == DashboardSortOption.UPDATED_DATE:
            dashboards.sort(
                key=lambda d: d.updated_at or d.created_at, reverse=True
            )
        elif sort_by == DashboardSortOption.NAME:
            dashboards.sort(key=lambda d: d.name.lower())
        elif sort_by == DashboardSortOption.OWNER:
            dashboards.sort(key=lambda d: d.owner.name.lower())

        return dashboards

    @staticmethod
    def _generate_dashboard_colors() -> List[str]:
        """Generate color palette for dashboards"""
        return [
            "#FF5733",  # Red-Orange
            "#33FF57",  # Green
            "#3357FF",  # Blue
            "#FF33F5",  # Magenta
            "#F5FF33",  # Yellow
            "#33FFF5",  # Cyan
            "#FF9633",  # Orange
            "#9633FF",  # Purple
            "#FF3366",  # Pink
            "#66FF33",  # Lime
            "#3366FF",  # Royal Blue
            "#FF6633",  # Coral
        ]