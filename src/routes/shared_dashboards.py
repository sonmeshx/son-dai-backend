import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..db.database import DbSessionDep
from ..models.sql_dashboards import Dashboard, DashboardOwnerInfo
from ..models.sql_dashboard_shares import DashboardShare
from ..services.service_user_preferences import UserPreferencesService
from ..utils.utils import serialize_datetime

router = APIRouter(prefix="/api/v1/shared", tags=["shared-dashboards"])

logger = logging.getLogger(__name__)


@router.get("/dashboards/{share_token}")
async def get_shared_dashboard(
    share_token: str,
    session: DbSessionDep,
) -> dict:
    """
    Access a shared dashboard via share token (no authentication required)
    """
    try:
        # Get share by token
        share = await UserPreferencesService.get_share_by_token(session, share_token)
        if not share:
            raise HTTPException(status_code=404, detail="Invalid or expired share link")

        # Get the dashboard with owner info
        stmt = (
            select(Dashboard)
            .where(Dashboard.id == share.dashboard_id)
            .options(selectinload(Dashboard.owner))
        )
        result = await session.execute(stmt)
        dashboard = result.scalar_one_or_none()

        if not dashboard:
            raise HTTPException(status_code=404, detail="Dashboard not found")

        # Get owner information (limited for public access)
        owner_info = None
        if dashboard.owner:
            owner_info = DashboardOwnerInfo(
                id=dashboard.owner.id,
                name=dashboard.owner.name,
                email=dashboard.owner.email,
                username=dashboard.owner.username,
                picture=dashboard.owner.picture,
            )

        # Return dashboard with limited information
        return {
            "dashboard": {
                "id": dashboard.id,
                "name": dashboard.name,
                "description": dashboard.description,
                "image_url": dashboard.image_url,
                "thumbnail_url": dashboard.thumbnail_url,
                "color": dashboard.color,
                "tags": list(dashboard.tags) if dashboard.tags else [],
                "owner": owner_info.model_dump() if owner_info else None,
                "shared_at": serialize_datetime(share.created_at),
                "expires_at": serialize_datetime(share.expires_at) if share.expires_at else None,
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error accessing shared dashboard: {e}")
        raise HTTPException(status_code=500, detail="Failed to access shared dashboard")