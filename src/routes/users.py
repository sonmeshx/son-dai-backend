from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from typing_extensions import Annotated

from auth import get_current_user, get_current_user_or_create
from db.database import get_async_session
from models.sql_models import OrganizationRole, User, UserRepository, UserUpdate

router = APIRouter(prefix="/api/v1/users", tags=["users"])

SessionDep = Annotated[AsyncSession, Depends(get_async_session)]
UserDep = Depends(get_current_user)


@router.get("/me")
async def get_current_user_info(
    current_user: User = Depends(get_current_user_or_create),
) -> User:
    """
    Get current user information or create if doesn't exist.
    Uses the JWT token subject (sub) to identify the user.
    """
    return current_user


@router.put("/me")
async def update_current_user(
    user_update: UserUpdate,
    current_user: User = UserDep,
    session: AsyncSession = SessionDep,
) -> User:
    """
    Update current user information.
    Allows updating: full_name, theme, language, timezone, and picture.
    """
    user_repo = UserRepository(session)
    # Update the user with the provided data
    updated_user = await user_repo.update_user(current_user, user_update)
    return updated_user


@router.get("/me/organizations")
async def get_current_user_organizations(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> List[OrganizationRole]:
    """
    Get all organizations the current user belongs to with their roles.
    """
    user_repo = UserRepository(session)
    organizations_with_roles = (
        await user_repo.get_user_organizations_with_roles_by_username(
            current_user.username
        )
    )
    return organizations_with_roles
