from fastapi import APIRouter, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from auth import UserAuthDep
from db.database import DbSessionDep
from models.sql_models import (
    Organization,
    OrganizationCreate,
    OrganizationRepository,
    User,
    UserRepository,
)

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])


@router.post("/")
async def create_organization(
    organization_data: OrganizationCreate,
    session: AsyncSession = DbSessionDep,
    user: User = UserAuthDep,
) -> Organization:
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
        await user_repo.add_user_to_organization(
            user_id=user.id, organization_id=created_org.id, role="admin"
        )

        return created_org
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create organization: {str(e)}",
        )
