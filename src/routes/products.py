import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from nats_models import ProductMetadata

from ..config import config
from ..db.database import DbSessionDep, get_async_session
from ..models.sql_product import Product, ProductPaginatedResponse
from ..models.sql_users import AuthenticatedUser
from ..services.service_product import ProductService
from ..services.service_user import UserService
from ..sources.nats import NATSService
from ..sources.nats.singleton import get_nats_client
from ..utils.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/products", tags=["products"])


async def get_nats_service(
    user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> NATSService:
    """Dependency to get NATS service instance using singleton

    This creates a new NATSService wrapper per request, but reuses the
    singleton NATS client connection for optimal performance.
    """
    access_token = user.access_token
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is required",
        )

    try:
        nats_client = await get_nats_client()
        return NATSService(nats_client, session)
    except Exception as e:
        logger.error(f"Failed to get NATS client: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="NATS service is temporarily unavailable",
        )


def get_product_service(
    nats_service: NATSService = Depends(get_nats_service),
    session: AsyncSession = Depends(get_async_session),
) -> ProductService:
    """Dependency to get ProductService instance with warehouse support"""
    return ProductService(nats_service, session)


@router.get("/organization/{organization_id}")
async def get_products_by_organization(
    organization_id: int,
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
    product_service: ProductService = Depends(get_product_service),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    use_warehouse: bool = Query(True, description="Use warehouse (fast) or NATS (fresh from Foundation)"),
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

    organization = config.foundation_organization
    try:
        logger.info(f"API: Getting products for organization '{organization}' (user_id: {user.id}, use_warehouse={use_warehouse})")

        # Get products for the organization using ProductService
        products = await product_service.get_products_by_organization(
            user, organization, use_warehouse=use_warehouse
        )
        logger.info(f"API: Successfully received {len(products)} products from service")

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
        logger.error(f"API: Failed to retrieve products for organization '{organization}': {str(e)}")
        logger.error(f"Exception type: {type(e).__name__}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve products: {str(e)}",
        )


# TODO get better data type here
@router.get("/metadata/{product_uuid}", response_model=ProductMetadata)
async def get_product_metadata(
    product_uuid: str,
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
    product_service: ProductService = Depends(get_product_service),
    use_warehouse: bool = Query(True, description="Use warehouse (fast) or NATS (fresh from Foundation)"),
) -> ProductMetadata:
    """
    Get product metadata by product UUID.
    """
    try:
        res = await product_service.get_product_metadata(
            user=user, product_uuid=product_uuid, organization_id=config.foundation_organization,
            use_warehouse=use_warehouse
        )

        # Validate the response using Pydantic model validation
        try:
            validated_res = ProductMetadata.model_validate(res)
            return validated_res
        except Exception as validation_error:
            logger.error(f"Validation error for product metadata: {validation_error}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Invalid response format: {str(validation_error)}",
            )

    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        logger.error(f"Error getting product metadata for {product_uuid}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve product metadata: {str(e)}",
        )


@router.get("/urn/{urn}")
async def get_product_by_urn(
    urn: str,
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
    product_service: ProductService = Depends(get_product_service),
    organization_id: int = Query(
        None, description="Optional: Filter by organization ID"
    ),
) -> Product:
    """
    Get a single product by its exact URN.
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

    organization = config.foundation_organization
    try:
        # Get product by exact URN match using ProductService with NATS
        product = await product_service.get_product_by_urn(user, urn, organization)

        return product

    except ValueError as e:
        # Product not found
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get product by URN: {str(e)}",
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

    organization = config.foundation_organization
    try:
        # Search products by name using ProductService with NATS
        products = await product_service.search_products_by_name(
            user, name, organization
        )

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


@router.get("/quality-score/{product_uuid}", response_model=float)
async def get_quality_score(
    product_uuid: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    nats_service: NATSService = Depends(get_nats_service),
    organization_id: str = Query(config.foundation_organization, description="Organization ID"),
) -> float:
    """Get quality score for a data product using NATS service"""
    try:
        quality_score = await nats_service.get_quality_score(
            user=current_user,
            product_uuid=product_uuid,
            organization_id=organization_id,
        )

        return quality_score
    except Exception as e:
        logger.error(f"Error getting quality score for {product_uuid}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving quality score: {str(e)}",
        )
