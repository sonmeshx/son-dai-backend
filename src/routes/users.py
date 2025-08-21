from typing import List

from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from auth import UserAuthDep
from db.database import DbSessionDep
from models.sql_models import OrganizationRole, User, UserRepository, UserUpdate

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("/me")
async def get_current_user_info(
    user: User = UserAuthDep,
) -> User:
    """
    Get current user information or create if doesn't exist.
    Uses the JWT token subject (sub) to identify the user.
    """
    return user


@router.put("/me")
async def update_current_user(
    user_update: UserUpdate,
    user: User = UserAuthDep,
    session: AsyncSession = DbSessionDep,
) -> User:
    """
    Update current user information.
    Allows updating: full_name, theme, language, timezone, and picture.
    """
    user_repo = UserRepository(session)
    # Update the user with the provided data
    updated_user = await user_repo.update_user(user, user_update)
    return updated_user


@router.get("/me/organizations")
async def get_current_user_organizations(
    user: User = UserAuthDep,
    session: AsyncSession = DbSessionDep,
) -> List[OrganizationRole]:
    """
    Get all organizations the current user belongs to with their roles.
    """
    user_repo = UserRepository(session)
    organizations_with_roles = await user_repo.get_user_organizations_with_roles(
        user.id
    )
    return organizations_with_roles
