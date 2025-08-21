from fastapi import APIRouter, HTTPException

from db.database import DbSessionDep
from models.sql_models import Dashboard, User, UserRepository
from utils.auth import CurrentUser

router = APIRouter(prefix="/api/v1/dashboards", tags=["dashboards"])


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

    if dashboard.created_by != user.id:
        raise HTTPException(400, "User must be the creator of the dashboard")

    session.add(dashboard)
    await session.commit()
    await session.refresh(dashboard)
    return dashboard
