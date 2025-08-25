from typing import List

from fastapi import APIRouter

from db.database import DbSessionDep
from models.sql_organisations import Organization
from models.sql_users import User, UserUpdate
from services.service_user import UserService
from utils.auth import CurrentUser

router = APIRouter(prefix="/api/v1/me", tags=["me"])


@router.get("/")
async def get_user_info(user: User = CurrentUser) -> User:
    """
    Get current user information or create if doesn't exist.
    Uses the JWT token subject (sub) to identify the user.
    """
    print(user)
    return user


@router.put("/")
async def update_user(
    user_update: UserUpdate,
    session: DbSessionDep,
    user: User = CurrentUser,
) -> User:
    """
    Update current user information.
    Allows updating: name, theme, language, timezone, and picture.
    """
    user_service = UserService(session)
    # Update the user with the provided data
    updated_user = await user_service.update(user, user_update)
    return updated_user


@router.get("/organizations")
async def get_user_organizations(
    session: DbSessionDep,
    user: User = CurrentUser,
) -> List[Organization]:
    """
    Get all organizations the current user belongs to with their roles.
    """
    user_service = UserService(session)
    return await user_service.get_user_organizations(user.id)
