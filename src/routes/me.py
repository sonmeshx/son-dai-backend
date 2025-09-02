from typing import List

from fastapi import APIRouter, HTTPException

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
    # Fetch the actual User object from the database
    db_user = await user_service.get(User, user.id)
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    # Type assertion since we know it's a User object
    assert isinstance(db_user, User)
    return await user_service.update_user(db_user, user_update)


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
