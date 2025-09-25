import logging
import secrets
from datetime import datetime, timedelta, UTC
from typing import Dict, List, Optional

from sqlalchemy import select, update, and_, or_
from sqlalchemy.orm import selectinload

from ..db.database import DbSessionDep
from ..models.sql_dashboard_shares import (
    DashboardShare,
    DashboardShareCreate,
    DashboardShareResponse,
)
from ..models.sql_dashboards import Dashboard, DashboardSortOption, DashboardViewMode
from ..models.sql_user_dashboard_preferences import (
    UserDashboardPreference,
    UserDashboardPreferenceCreate,
    UserDashboardPreferenceUpdate,
    UserDashboardPreferenceResponse,
)
from ..models.sql_user_preferences import (
    UserPreferences,
    UserPreferencesUpdate,
    UserPreferencesResponse,
)
from ..utils.utils import serialize_datetime

logger = logging.getLogger(__name__)


class UserPreferencesService:
    """Service for managing user preferences and dashboard customizations"""

    @staticmethod
    async def pin_dashboard(
        session: DbSessionDep, user_id: int, dashboard_id: int
    ) -> UserDashboardPreferenceResponse:
        """Pin a dashboard for a user"""

        # Check if preference already exists
        stmt = select(UserDashboardPreference).where(
            and_(
                UserDashboardPreference.user_id == user_id,
                UserDashboardPreference.dashboard_id == dashboard_id,
            )
        )
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            # Update existing preference
            existing.is_pinned = True
            existing.pinned_at = datetime.now(UTC).replace(tzinfo=None)
            session.add(existing)
        else:
            # Create new preference
            existing = UserDashboardPreference(
                user_id=user_id,
                dashboard_id=dashboard_id,
                is_pinned=True,
                pinned_at=datetime.now(UTC).replace(tzinfo=None),
            )
            session.add(existing)

        await session.commit()
        await session.refresh(existing)

        return UserDashboardPreferenceResponse(
            id=existing.id,
            user_id=existing.user_id,
            dashboard_id=existing.dashboard_id,
            is_pinned=existing.is_pinned,
            pinned_at=existing.pinned_at,
            display_order=existing.display_order,
            color=existing.color,
            created_at=serialize_datetime(existing.created_at),
            updated_at=serialize_datetime(existing.updated_at),
        )

    @staticmethod
    async def unpin_dashboard(
        session: DbSessionDep, user_id: int, dashboard_id: int
    ) -> bool:
        """Unpin a dashboard for a user"""

        stmt = select(UserDashboardPreference).where(
            and_(
                UserDashboardPreference.user_id == user_id,
                UserDashboardPreference.dashboard_id == dashboard_id,
            )
        )
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.is_pinned = False
            existing.pinned_at = None
            session.add(existing)
            await session.commit()
            return True

        return False

    @staticmethod
    async def get_pinned_dashboard_ids(
        session: DbSessionDep, user_id: int
    ) -> List[int]:
        """Get list of pinned dashboard IDs for a user"""

        stmt = (
            select(UserDashboardPreference.dashboard_id)
            .where(
                and_(
                    UserDashboardPreference.user_id == user_id,
                    UserDashboardPreference.is_pinned == True,
                )
            )
            .order_by(UserDashboardPreference.pinned_at.desc())
        )
        result = await session.execute(stmt)
        return [row[0] for row in result.fetchall()]

    @staticmethod
    async def get_user_dashboard_preferences(
        session: DbSessionDep, user_id: int
    ) -> Dict[int, UserDashboardPreference]:
        """Get all dashboard preferences for a user as a dict keyed by dashboard_id"""

        stmt = select(UserDashboardPreference).where(
            UserDashboardPreference.user_id == user_id
        )
        result = await session.execute(stmt)
        preferences = result.scalars().all()

        return {pref.dashboard_id: pref for pref in preferences}

    @staticmethod
    async def update_dashboard_preferences(
        session: DbSessionDep,
        user_id: int,
        dashboard_id: int,
        color: Optional[str] = None,
        display_order: Optional[int] = None,
    ) -> UserDashboardPreferenceResponse:
        """Update display preferences for a dashboard"""

        stmt = select(UserDashboardPreference).where(
            and_(
                UserDashboardPreference.user_id == user_id,
                UserDashboardPreference.dashboard_id == dashboard_id,
            )
        )
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()

        if not existing:
            existing = UserDashboardPreference(
                user_id=user_id, dashboard_id=dashboard_id
            )
            session.add(existing)

        if color is not None:
            existing.color = color
        if display_order is not None:
            existing.display_order = display_order

        await session.commit()
        await session.refresh(existing)

        return UserDashboardPreferenceResponse(
            id=existing.id,
            user_id=existing.user_id,
            dashboard_id=existing.dashboard_id,
            is_pinned=existing.is_pinned,
            pinned_at=existing.pinned_at,
            display_order=existing.display_order,
            color=existing.color,
            created_at=serialize_datetime(existing.created_at),
            updated_at=serialize_datetime(existing.updated_at),
        )

    @staticmethod
    async def update_dashboard_order(
        session: DbSessionDep, user_id: int, dashboard_ids: List[int]
    ) -> bool:
        """Update the display order for multiple dashboards"""

        # Get existing preferences
        existing_prefs = await UserPreferencesService.get_user_dashboard_preferences(
            session, user_id
        )

        # Update order for each dashboard
        for index, dashboard_id in enumerate(dashboard_ids):
            if dashboard_id in existing_prefs:
                pref = existing_prefs[dashboard_id]
                pref.display_order = index
                session.add(pref)
            else:
                # Create new preference with order
                pref = UserDashboardPreference(
                    user_id=user_id,
                    dashboard_id=dashboard_id,
                    display_order=index,
                )
                session.add(pref)

        await session.commit()
        return True

    @staticmethod
    async def get_user_preferences(
        session: DbSessionDep, user_id: int
    ) -> UserPreferencesResponse:
        """Get or create global user preferences"""

        stmt = select(UserPreferences).where(UserPreferences.user_id == user_id)
        result = await session.execute(stmt)
        prefs = result.scalar_one_or_none()

        if not prefs:
            # Create default preferences
            prefs = UserPreferences(user_id=user_id)
            session.add(prefs)
            await session.commit()
            await session.refresh(prefs)

        return UserPreferencesResponse(
            id=prefs.id,
            user_id=prefs.user_id,
            default_sort=prefs.default_sort,
            default_view=prefs.default_view,
            show_thumbnails=prefs.show_thumbnails,
            created_at=serialize_datetime(prefs.created_at),
            updated_at=serialize_datetime(prefs.updated_at),
        )

    @staticmethod
    async def update_user_preferences(
        session: DbSessionDep,
        user_id: int,
        default_sort: Optional[DashboardSortOption] = None,
        default_view: Optional[DashboardViewMode] = None,
        show_thumbnails: Optional[bool] = None,
    ) -> UserPreferencesResponse:
        """Update global user preferences"""

        stmt = select(UserPreferences).where(UserPreferences.user_id == user_id)
        result = await session.execute(stmt)
        prefs = result.scalar_one_or_none()

        if not prefs:
            prefs = UserPreferences(user_id=user_id)
            session.add(prefs)

        if default_sort is not None:
            prefs.default_sort = default_sort
        if default_view is not None:
            prefs.default_view = default_view
        if show_thumbnails is not None:
            prefs.show_thumbnails = show_thumbnails

        await session.commit()
        await session.refresh(prefs)

        return UserPreferencesResponse(
            id=prefs.id,
            user_id=prefs.user_id,
            default_sort=prefs.default_sort,
            default_view=prefs.default_view,
            show_thumbnails=prefs.show_thumbnails,
            created_at=serialize_datetime(prefs.created_at),
            updated_at=serialize_datetime(prefs.updated_at),
        )

    @staticmethod
    async def create_dashboard_share(
        session: DbSessionDep,
        dashboard_id: int,
        created_by: int,
        expires_in_days: Optional[int] = None,
    ) -> DashboardShareResponse:
        """Create a shareable link for a dashboard"""

        # Generate secure token
        share_token = secrets.token_urlsafe(32)

        share = DashboardShare(
            dashboard_id=dashboard_id,
            share_token=share_token,
            created_by=created_by,
        )

        if expires_in_days:
            share.expires_at = datetime.now(UTC) + timedelta(days=expires_in_days)

        session.add(share)
        await session.commit()
        await session.refresh(share)

        # Generate share URL (you may want to configure the base URL)
        base_url = "https://app.domain.com"  # Configure this
        share_url = f"{base_url}/shared/dashboards/{share.share_token}"

        return DashboardShareResponse(
            id=share.id,
            dashboard_id=share.dashboard_id,
            share_token=share.share_token,
            created_by=share.created_by,
            expires_at=share.expires_at,
            is_active=share.is_active,
            access_count=share.access_count,
            share_url=share_url,
            created_at=serialize_datetime(share.created_at),
            updated_at=serialize_datetime(share.updated_at),
        )

    @staticmethod
    async def get_dashboard_share(
        session: DbSessionDep, dashboard_id: int
    ) -> Optional[DashboardShare]:
        """Get active share for a dashboard"""

        stmt = select(DashboardShare).where(
            and_(
                DashboardShare.dashboard_id == dashboard_id,
                DashboardShare.is_active == True,
            )
        )
        result = await session.execute(stmt)
        share = result.scalar_one_or_none()

        # Check if expired
        if share and share.expires_at and share.expires_at < datetime.now(UTC):
            share.is_active = False
            session.add(share)
            await session.commit()
            return None

        return share

    @staticmethod
    async def get_share_by_token(
        session: DbSessionDep, share_token: str
    ) -> Optional[DashboardShare]:
        """Get share by token and increment access count"""

        stmt = select(DashboardShare).where(
            and_(
                DashboardShare.share_token == share_token,
                DashboardShare.is_active == True,
            )
        )
        result = await session.execute(stmt)
        share = result.scalar_one_or_none()

        if not share:
            return None

        # Check if expired
        if share.expires_at and share.expires_at < datetime.now(UTC):
            share.is_active = False
            session.add(share)
            await session.commit()
            return None

        # Increment access count
        share.access_count += 1
        session.add(share)
        await session.commit()

        return share

    @staticmethod
    async def revoke_dashboard_share(
        session: DbSessionDep, dashboard_id: int
    ) -> bool:
        """Revoke all active shares for a dashboard"""

        stmt = select(DashboardShare).where(
            and_(
                DashboardShare.dashboard_id == dashboard_id,
                DashboardShare.is_active == True,
            )
        )
        result = await session.execute(stmt)
        shares = result.scalars().all()

        if shares:
            for share in shares:
                share.is_active = False
                session.add(share)

            await session.commit()
            return True

        return False