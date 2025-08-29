from typing import List, Dict, Any, Optional
import logging
from foundation import Foundation

logger = logging.getLogger(__name__)


class ProductService:
    """Service for Product operations using Foundation API"""

    def __init__(self, foundation_client: Foundation):
        self.foundation_client = foundation_client

    def _ensure_connected(self) -> Foundation:
        """Ensure Foundation client is connected and return it"""
        if not self.foundation_client:
            raise ConnectionError("Foundation client is not initialized")
        return self.foundation_client

    async def get_products_by_organization(
        self, organization_id: int
    ) -> List[Dict[str, Any]]:
        """Get all products for a specific organization using Foundation API"""
        try:
            client = self._ensure_connected()
            
            # Use Foundation's products API to get products by organization
            # Based on the test code, we need to use the products endpoint
            response = client.products.get_by_organization(
                organization_id=organization_id
            )
            
            # Convert response to list of product dictionaries
            products = []
            if hasattr(response, 'data') and response.data:
                for product in response.data:
                    products.append({
                        'id': getattr(product, 'id', None),
                        'organization_id': getattr(
                            product, 'organization_id', organization_id
                        ),
                        'urn': getattr(product, 'urn', ''),
                        'label': getattr(product, 'label', ''),
                        'description': getattr(product, 'description', '')
                    })
            
            return products
            
        except Exception as e:
            logger.error(
                f"Error getting products for organization {organization_id}: {e}"
            )
            raise

    async def get_product_by_id(self, product_id: int) -> Optional[Dict[str, Any]]:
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
        self, name: str, organization_id: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Search products by name using Foundation API"""
        try:
            client = self._ensure_connected()
            
            # Use Foundation's search products by name endpoint
            response = client.products.search_by_name(name=name)
            
            # Convert response to list of product dictionaries
            products = []
            if hasattr(response, 'data') and response.data:
                for product in response.data:
                    # Filter by organization if specified
                    if (organization_id is None or
                            getattr(product, 'organization_id', None) == 
                            organization_id):
                        products.append({
                            'id': getattr(product, 'id', None),
                            'organization_id': getattr(
                                product, 'organization_id', None
                            ),
                            'urn': getattr(product, 'urn', ''),
                            'label': getattr(product, 'label', ''),
                            'description': getattr(product, 'description', '')
                        })
            
            return products
            
        except Exception as e:
            logger.error(f"Error searching products by name '{name}': {e}")
            raise
