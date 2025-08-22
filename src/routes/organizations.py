from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from db.database import DbSessionDep
from models.sql_models import (
    Organization,
    OrganizationCreate,
    OrganizationRepository,
    PaginatedResponse,
    PaginationInfo,
    User,
    UserRepository,
)
from utils.auth import get_current_user

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])


@router.post("/")
async def create_organization(
    organization_data: OrganizationCreate,
    session: DbSessionDep,
    user: User = Depends(get_current_user),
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


@router.get("/")
async def list_organizations(
    session: DbSessionDep,
    user: User = Depends(get_current_user),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    name: Optional[str] = Query(None, description="Filter by organization name"),
) -> PaginatedResponse[Organization]:
    """
    List organizations with pagination.
    This endpoint demonstrates how to use the standardized pagination models.
    """
    user_repo = UserRepository(session)
    org_repo = OrganizationRepository(session)

    # Get user's organizations
    user_orgs = await user_repo.get_user_organizations(user.id)
    user_org_ids = [org.id for org in user_orgs]

    # Get total count of accessible organizations
    total_count = len(user_orgs)

    # Apply pagination
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    paginated_orgs = user_orgs[start_idx:end_idx]

    # Create paginated response using the new model
    return PaginatedResponse.create(
        data=paginated_orgs,
        page=page,
        page_size=page_size,
        total_count=total_count,
        meta={
            "filter": {
                "name": name,
                "user_id": user.id,
                "total_user_organizations": total_count,
            }
        },
    )
