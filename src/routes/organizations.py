from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing_extensions import Annotated

from auth import UserToken, VerifyToken, get_current_user
from db.database import get_async_session
from models.sql_models import (
    Organization,
    OrganizationCreate,
    OrganizationRepository,
    User,
    UserOrganization,
    UserRepository,
)

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])

SessionDep = Annotated[AsyncSession, Depends(get_async_session)]


@router.post("/", response_model=dict)
async def create_organization(
    organization_data: OrganizationCreate,
    session: SessionDep,
    current_user: User = Depends(get_current_user),
):
    """
    Create a new organization.
    The authenticated user becomes the owner (admin) of the organization.
    """
    user_repo = UserRepository(session)
    org_repo = OrganizationRepository(session)

    # Check if organization name already exists
    existing_org = await org_repo.get_by_name(organization_data.name)
    if existing_org:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Organization with this name already exists",
        )

    # Create the organization
    new_org = Organization(
        name=organization_data.name,
        logo_url=organization_data.logo_url,
    )

    try:
        created_org = await org_repo.create(new_org)

        # Add the creator as an admin of the organization
        await user_repo.add_user_to_organization_by_username(
            username=current_user.username, organization_id=created_org.id, role="admin"
        )

        return {
            "organization": {
                "id": created_org.id,
                "name": created_org.name,
                "logo_url": created_org.logo_url,
                "created_at": created_org.created_at,
                "updated_at": created_org.updated_at,
            },
            "role": "admin",
            "joined_at": created_org.created_at,
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create organization: {str(e)}",
        )
