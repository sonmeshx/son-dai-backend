from typing import List

from fastapi import APIRouter

from ..db.database import DbSessionDep
from ..models.sql_organisations import Organization
from ..models.sql_users import AuthenticatedUser, User, UserUpdate
from ..services.service_user import UserService
from ..utils.auth import CurrentUser

router = APIRouter(prefix="/api/v1/me", tags=["me"])


@router.get("/")
async def get_user_info(user: AuthenticatedUser = CurrentUser) -> AuthenticatedUser:
    """
    Get current user information or create if doesn't exist.
    Uses the JWT token subject (sub) to identify the user.
    """
    return user


@router.put("/")
async def update_user(
    user_update: UserUpdate,
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> User:
    """
    Update current user information.
    Allows updating: name, theme, language, timezone, and picture.
    """
    user_service = UserService(session)
    return await user_service.update_user(user, user_update)


@router.get("/organizations")
async def get_user_organizations(
    session: DbSessionDep,
    user: AuthenticatedUser = CurrentUser,
) -> List[Organization]:
    """
    Get all organizations the current user belongs to with their roles.
    """
    user_service = UserService(session)
    return await user_service.get_user_organizations(user.id)
