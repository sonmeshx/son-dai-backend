import logging
from typing import List

from nats_models import ProductMetadata

from ..models.sql_product import Product
from ..models.sql_users import AuthenticatedUser
from ..sources.nats import NATSService

logger = logging.getLogger(__name__)


class ProductService:
    """Service for Product operations using Foundation API"""

    def __init__(self, nats_service: NATSService):
        self.nats_service = nats_service

    async def get_products_by_organization(
        self, user: AuthenticatedUser, organization_id: str
    ) -> List[Product]:
        """Get all products for a specific organization using Foundation API"""
        try:
            logger.info(
                f"ProductService: Requesting products for organization '{organization_id}' via NATS..."
            )

            # Try NATS first with increased timeout
            try:
                products = await self.nats_service.get_products_by_organization(
                    user, organization_id, timeout=30.0
                )
                logger.info(
                    f"ProductService: Received {len(products) if products else 0} products from NATS service"
                )
            except TimeoutError as timeout_error:
                logger.warning(
                    f"ProductService: NATS timeout, falling back to direct Foundation API call: {timeout_error}"
                )
                # TODO: Implement direct Foundation API call as fallback
                raise timeout_error

            result = [
                Product.model_validate(product.model_dump()) for product in products
            ]
            logger.info(
                f"ProductService: Successfully converted to {len(result)} Product objects"
            )
            return result
        except Exception as e:
            logger.error(
                f"ProductService: Error getting products for organization {organization_id}: {e}"
            )
            logger.error(f"ProductService: Exception type: {type(e).__name__}")
            raise

    async def search_products_by_name(
        self, user: AuthenticatedUser, name: str, organization_id: str
    ) -> List[Product]:
        """Search products by name using Foundation API"""
        products = await self.nats_service.get_products_by_organization(
            user, organization_id
        )
        products = [
            product for product in products if name.lower() in product.name.lower()
        ]
        return [Product.model_validate(product.model_dump()) for product in products]

    async def get_product_by_urn(
        self, user: AuthenticatedUser, urn: str, organization_id: str
    ) -> Product:
        """Get a single product by exact URN match using Foundation API"""
        products = await self.nats_service.get_products_by_organization(
            user, organization_id
        )
        for product in products:
            if product.urn == urn:
                return Product.model_validate(product.model_dump())

        raise ValueError("Product not found")

    async def get_product_metadata(
        self, user: AuthenticatedUser, organization_id: str, product_uuid: str
    ) -> ProductMetadata:
        """Get product metadata using Foundation API"""
        return await self.nats_service.get_product_metadata(
            user=user, organization_id=organization_id, product_uuid=product_uuid
        )
