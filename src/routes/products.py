import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from foundation.models.dpmetadataviewdata import DPMetadataViewData
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.database import DbSessionDep, get_async_session
from ..models.sql_product import Product, ProductPaginatedResponse
from ..models.sql_users import AuthenticatedUser
from ..services.service_product import ProductService
from ..services.service_user import UserService
from ..sources.foundation import FoundationClient, FoundationService
from ..sources.nats import NATSService, create_nats_service
from ..utils.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/products", tags=["products"])


def get_foundation_service(
    user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> FoundationService:
    """Dependency to get Foundation service instance"""
    access_token = user.access_token
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token is required",
        )
    foundation_client = FoundationClient()
    return FoundationService(foundation_client.get_client(access_token), session)


def get_product_service(
    foundation_service: FoundationService = Depends(get_foundation_service),
) -> ProductService:
    """Dependency to get ProductService instance"""
    return ProductService(foundation_service)


def get_nats_service(
    session: AsyncSession = Depends(get_async_session),
) -> NATSService:
    """Dependency to get NATS service instance"""
    return create_nats_service(session)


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


# TODO get better data type here
# TODO: change to NATS
@router.get("/metadata/{product_uuid}", response_model=DPMetadataViewData)
async def get_product_metadata(
    product_uuid: str,
    session: DbSessionDep,
    user: AuthenticatedUser = Depends(get_current_user),
    product_service: ProductService = Depends(get_product_service),
) -> DPMetadataViewData:
    """
    Get product metadata by product UUID.
    """
    try:
        # TODO: change to use organization_id
        res = await product_service.get_product_metadata(user, "root", product_uuid)

        # Validate the response using Pydantic model validation
        try:
            validated_res = DPMetadataViewData.model_validate(res)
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

    # TODO: fix this to use organization_id
    organization = "root"
    try:
        # Get product by exact URN match using ProductService with Foundation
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

    # TODO: fix this to use organization_id
    organization = "root"
    try:
        # Search products by name using ProductService with Foundation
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
) -> float:
    """Get quality score for a data product using NATS service"""
    try:
        # For now, we'll use hardcoded values for the quality table structure
        # In a real implementation, you'd look up the product metadata
        catalog = "iceberg"
        db_schema = "foundation"
        table_name = product_uuid  # Assuming product_uuid is the table name

        quality_score = await nats_service.get_quality_score(
            user=current_user,
            catalog=catalog,
            db_schema=db_schema,
            table_name=table_name,
        )

        return quality_score
    except Exception as e:
        logger.error(f"Error getting quality score for {product_uuid}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving quality score: {str(e)}",
        )
