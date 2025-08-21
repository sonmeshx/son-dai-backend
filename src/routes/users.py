from typing import List

from fastapi import APIRouter, Depends, Security

from db.database import DbSessionDep
from models.sql_models import OrganizationRole, User, UserRepository, UserUpdate
from utils.auth import UserAuthentication

router = APIRouter(prefix="/api/v1/users", tags=["users"])
auth = UserAuthentication()


@router.get("/me")
async def get_current_user_info(user: User = Security(auth.verify)) -> User:
    """
    Get current user information or create if doesn't exist.
    Uses the JWT token subject (sub) to identify the user.
    """
    return user


@router.put("/me")
async def update_current_user(
    user_update: UserUpdate,
    user: User = Security(auth.verify),
    session=Depends(DbSessionDep),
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
    user: User = Security(auth.verify),
    session=Depends(DbSessionDep),
) -> List[OrganizationRole]:
    """
    Get all organizations the current user belongs to with their roles.
    """
    user_repo = UserRepository(session)
    organizations_with_roles = await user_repo.get_user_organizations_with_roles(
        user.id
    )
    return organizations_with_roles
