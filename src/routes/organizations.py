from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..db.database import DbSessionDep
from ..models.common import PaginatedResponse
from ..models.sql_organisations import Organization, OrganizationCreate
from ..models.sql_users import AuthenticatedUser
from ..models.sql_users_organizations import OrganizationRole
from ..services.service_organisation import OrganizationService
from ..services.service_user import UserService
from ..utils.auth import get_current_user

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])


@router.post("/")
async def create_organization(
    organization_data: OrganizationCreate,
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
) -> Organization:
    """
    Create a new organization.
    The authenticated user becomes the owner (admin) of the organization.
    """
    user_service = UserService(session)
    org_service = OrganizationService(session)

    # Check if organization name already exists
    existing_org = await org_service.get_by_name(organization_data.name)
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
        created_org = await org_service.create(new_org)

        # Add the creator as an admin of the organization
        await user_service.add_user_to_organization(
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
    user: AuthenticatedUser = Depends(get_current_user),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
) -> PaginatedResponse[Organization]:
    """
    List organizations with pagination.
    This endpoint demonstrates how to use the standardized pagination models.
    """
    user_service = UserService(session)

    # Get user's organizations
    user_orgs = await user_service.get_user_organizations(user.id)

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
    )


# TODO: Temporary endpoint
@router.post("/{organization_id}/join")
async def join_organization(
    organization_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """
    Join an organization.
    The authenticated user will be added as a member of the organization.
    """
    user_service = UserService(session)
    org_service = OrganizationService(session)

    # Check if organization exists
    organization = await org_service.get(Organization, organization_id)
    if not organization:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    # Check if user is already a member of the organization
    if await user_service.is_user_in_organization(user.id, organization_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is already a member of this organization",
        )

    try:
        # Add user to organization with default "member" role
        user_org = await user_service.add_user_to_organization(
            user_id=user.id,
            organization_id=organization_id,
            role=OrganizationRole.MEMBER,
        )

        return {
            "message": f"Successfully joined organization '{organization.name}'",
            "organization_id": organization_id,
            "user_id": user.id,
            "role": user_org.role,
            "joined_at": user_org.joined_at,
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to join organization: {str(e)}",
        )
