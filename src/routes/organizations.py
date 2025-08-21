from fastapi import APIRouter, Depends, HTTPException, Security, status

from db.database import DbSessionDep
from models.sql_models import (
    Organization,
    OrganizationCreate,
    OrganizationRepository,
    User,
    UserRepository,
)
from utils.auth import UserAuthentication

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])
auth = UserAuthentication()


@router.post("/")
async def create_organization(
    organization_data: OrganizationCreate,
    session=Depends(DbSessionDep),
    user: User = Security(auth.verify),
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
