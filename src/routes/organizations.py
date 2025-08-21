from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing_extensions import Annotated

from auth import UserToken, VerifyToken
from db.database import get_async_session
from models.sql_models import (
    Organization,
    OrganizationCreate,
    OrganizationRepository,
    UserOrganization,
    UserRepository,
)

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])

SessionDep = Annotated[AsyncSession, Depends(get_async_session)]


@router.post("/", response_model=dict)
async def create_organization(
    organization_data: OrganizationCreate,
    session: SessionDep,
    userToken: UserToken = Depends(VerifyToken().verify),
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
        await user_repo.add_user_to_organization(
            user_id=userToken.sub, organization_id=created_org.id, role="admin"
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


@router.get("/")
async def list_organizations(
    session: SessionDep,
    skip: int = 0,
    limit: int = 100,
    userToken: UserToken = Depends(VerifyToken().verify),
):
    """
    List all organizations with user's role in each (if member).
    """
    org_repo = OrganizationRepository(session)
    user_repo = UserRepository(session)
    organizations = await org_repo.find_all(Organization, skip=skip, limit=limit)

    result = []
    for org in organizations:
        # Check if user is a member of this organization
        user_role = await user_repo.get_user_organization_role(
            user_id=userToken.sub, organization_id=org.id
        )

        org_data = {
            "organization": {
                "id": org.id,
                "name": org.name,
                "logo_url": org.logo_url,
                "created_at": org.created_at,
                "updated_at": org.updated_at,
            }
        }

        if user_role:
            org_data["role"] = user_role
            # Get join date
            user_orgs = await user_repo.find_by(
                UserOrganization, user_id=userToken.sub, organization_id=org.id
            )
            if user_orgs:
                org_data["joined_at"] = user_orgs[0].joined_at
        else:
            org_data["role"] = None
            org_data["joined_at"] = None

        result.append(org_data)

    return result
