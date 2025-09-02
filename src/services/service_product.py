import logging
from typing import List, Optional

from ..models.sql_product import Product
from ..models.sql_users import AuthenticatedUser
from ..sources.foundation import FoundationService

logger = logging.getLogger(__name__)


class ProductService:
    """Service for Product operations using Foundation API"""

    def __init__(self, foundation_service: FoundationService):
        self.foundation_service = foundation_service

    async def get_products_by_organization(
        self, user: AuthenticatedUser, organization_id: str
    ) -> List[Product]:
        """Get all products for a specific organization using Foundation API"""
        try:
            products = await self.foundation_service.get_products_by_organization(
                user, organization_id
            )
            return [
                Product.model_validate(product.model_dump()) for product in products
            ]
        except Exception as e:
            logger.error(
                f"Error getting products for organization {organization_id}: {e}"
            )
            raise

    async def get_product_by_id(self, product_id: int) -> Optional[Product]:
        """Get a product by its ID using Foundation API"""
        try:
            # Since Foundation API doesn't have a direct get by ID endpoint,
            # we'll need to search for it or implement a different approach
            # For now, we'll return None as this method needs to be implemented
            # based on available Foundation API endpoints
            logger.warning("get_product_by_id not yet implemented for Foundation API")
            return None

        except Exception as e:
            logger.error(f"Error getting product {product_id}: {e}")
            raise

    async def search_products_by_name(
        self, name: str, organization_id: str
    ) -> List[Product]:
        """Search products by name using Foundation API"""
        try:
            products = await self.foundation_service.search_products_by_name(
                name, organization_id
            )
            return [
                Product.model_validate(product.model_dump()) for product in products
            ]
        except Exception as e:
            logger.error(f"Error searching products by name '{name}': {e}")
            raise
