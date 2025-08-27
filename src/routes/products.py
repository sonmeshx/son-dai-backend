from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..db.database import DbSessionDep
from ..models.sql_product import Product, ProductPaginatedResponse
from ..models.sql_users import User
from ..services.service_user import UserService
from ..utils.auth import get_current_user

router = APIRouter(prefix="/api/v1/products", tags=["products"])


def get_mock_products():
    """Get mock products data - created at runtime to avoid import issues"""
    return [
        Product(
            id=1,
            organization_id=1,
            urn="urn:product:airliner:flight-performance",
            label="Flight Performance Analytics",
            description=(
                "Comprehensive dataset tracking flight efficiency, fuel consumption, "
                "on-time performance, and route optimization metrics across all "
                "aircraft types and routes."
            ),
        ),
        Product(
            id=2,
            organization_id=1,
            urn="urn:product:airliner:passenger-behavior",
            label="Passenger Behavior Intelligence",
            description=(
                "Detailed insights into passenger booking patterns, seat preferences, "
                "meal choices, and in-flight service utilization to enhance "
                "customer experience."
            ),
        ),
        Product(
            id=3,
            organization_id=1,
            urn="urn:product:airliner:maintenance-predictive",
            label="Predictive Maintenance Analytics",
            description=(
                "Real-time monitoring and predictive analysis of aircraft systems, "
                "engine performance, and component wear to optimize maintenance "
                "schedules and reduce downtime."
            ),
        ),
        Product(
            id=4,
            organization_id=1,
            urn="urn:product:airliner:revenue-optimization",
            label="Revenue Management Intelligence",
            description=(
                "Dynamic pricing models, demand forecasting, and yield management "
                "analytics to maximize revenue across different routes and "
                "booking periods."
            ),
        ),
        Product(
            id=5,
            organization_id=1,
            urn="urn:product:airliner:crew-scheduling",
            label="Crew Scheduling Optimization",
            description=(
                "Advanced algorithms for optimal crew assignment, duty time "
                "compliance, training scheduling, and workforce planning to "
                "ensure operational efficiency."
            ),
        ),
        Product(
            id=6,
            organization_id=1,
            urn="urn:product:airliner:baggage-tracking",
            label="Baggage Handling Analytics",
            description=(
                "End-to-end tracking of baggage movement, handling efficiency "
                "metrics, and predictive models to reduce lost luggage incidents "
                "and improve customer satisfaction."
            ),
        ),
        Product(
            id=7,
            organization_id=1,
            urn="urn:product:airliner:weather-impact",
            label="Weather Impact Assessment",
            description=(
                "Integration of meteorological data with flight operations to "
                "analyze weather-related delays, route diversions, and their "
                "impact on operational costs and passenger experience."
            ),
        ),
        Product(
            id=8,
            organization_id=1,
            urn="urn:product:airliner:fuel-efficiency",
            label="Fuel Efficiency Monitoring",
            description=(
                "Real-time fuel consumption tracking, efficiency benchmarking "
                "across aircraft types, and optimization recommendations to "
                "reduce operational costs and environmental impact."
            ),
        ),
        Product(
            id=9,
            organization_id=1,
            urn="urn:product:airliner:customer-satisfaction",
            label="Customer Satisfaction Analytics",
            description=(
                "Comprehensive analysis of customer feedback, service quality "
                "metrics, and sentiment analysis to identify improvement "
                "opportunities and enhance brand reputation."
            ),
        ),
        Product(
            id=10,
            organization_id=1,
            urn="urn:product:airliner:operational-intelligence",
            label="Operational Intelligence Dashboard",
            description=(
                "Real-time operational metrics, KPI tracking, and executive "
                "dashboards providing comprehensive visibility into airline "
                "performance across all business functions."
            ),
        ),
    ]


@router.get("/organization/{organization_id}")
async def get_products_by_organization(
    organization_id: int,
    session: DbSessionDep,
    user: User = Depends(get_current_user),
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

    try:
        # Get products for the organization using ProductService
        # products = await product_service.get_products_by_organization(organization_id)

        products = get_mock_products()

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
    user: User = Depends(get_current_user),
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

    try:
        # Get all products (in a real implementation,
        # this would be filtered by organization)
        all_products = get_mock_products()

        # Filter products by name (case-insensitive search)
        filtered_products = [
            product
            for product in all_products
            if (organization_id is None or product.organization_id == organization_id)
        ]

        # Search by name (case-insensitive)
        search_results = [
            product
            for product in filtered_products
            if (
                name.lower() in product.label.lower()
                or name.lower() in product.description.lower()
            )
        ]

        total_count = len(search_results)

        # Apply pagination
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_results = search_results[start_idx:end_idx]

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
