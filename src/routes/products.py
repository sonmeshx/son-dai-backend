from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..db.database import DbSessionDep
from ..models.sql_product import ProductPaginatedResponse
from ..models.sql_users import AuthenticatedUser
from ..services.service_product import ProductService
from ..services.service_user import UserService
from ..sources.foundation import FoundationClient, FoundationService
from ..utils.auth import get_current_user

router = APIRouter(prefix="/api/v1/products", tags=["products"])


def get_foundation_service(
    user: AuthenticatedUser = Depends(get_current_user),
) -> FoundationService:
    """Dependency to get Foundation service instance"""
    access_token = user.access_token
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is required",
        )
    foundation_client = FoundationClient()
    return FoundationService(foundation_client.get_client(access_token))


def get_product_service(
    foundation_service: FoundationService = Depends(get_foundation_service),
) -> ProductService:
    """Dependency to get ProductService instance"""
    return ProductService(foundation_service)


@router.get("/organization/{organization_id}")
async def get_products_by_organization(
    organization_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
    product_service: ProductService = Depends(get_product_service),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
) -> ProductPaginatedResponse:
    """
    Get all products in a specific organization.
    The user must have permission to access the organization.
    """
    user_service = UserService(session)

    # Check if user has permission to access this organization
    is_user_in_organization = await user_service.is_user_in_organization(
        user.id, organization_id
    )

    if not is_user_in_organization:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=("You don't have permission to access this organization"),
        )

    # TODO: fix this to use organization_id
    organization = "root"
    try:
        # Get products for the organization using ProductService with Foundation
        products = await product_service.get_products_by_organization(
            user, organization
        )

        total_count = len(products)
        # Apply pagination
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_products = products[start_idx:end_idx]

        return ProductPaginatedResponse.create(
            data=paginated_products,
            page=page,
            page_size=page_size,
            total_count=total_count,
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve products: {str(e)}",
        )


@router.get("/search")
async def search_products_by_name(
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
    product_service: ProductService = Depends(get_product_service),
    name: str = Query(..., description="Product name to search for"),
    organization_id: int = Query(
        None, description="Optional: Filter by organization ID"
    ),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
) -> ProductPaginatedResponse:
    """
    Search products by name within an organization.
    The user must have permission to access the organization.
    """
    user_service = UserService(session)

    # If organization_id is provided, check permissions
    if organization_id:
        is_user_in_organization = await user_service.is_user_in_organization(
            user.id, organization_id
        )

        if not is_user_in_organization:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=("You don't have permission to access this organization"),
            )

    # TODO: fix this to use organization_id
    organization = "root"
    try:
        # Search products by name using ProductService with Foundation
        products = await product_service.search_products_by_name(name, organization)

        total_count = len(products)

        # Apply pagination
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_results = products[start_idx:end_idx]

        return ProductPaginatedResponse.create(
            data=paginated_results,
            page=page,
            page_size=page_size,
            total_count=total_count,
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to search products: {str(e)}",
        )
