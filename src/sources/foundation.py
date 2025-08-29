# Foundation REST API
import logging
import uuid
import os
from typing import Any, Dict, List, Optional

from foundation import Foundation

# Set up logger
logger = logging.getLogger(__name__)


class FoundationClient:
    """Foundation client configuration and initialization"""
    
    def __init__(
        self, 
        server_url: Optional[str] = None, 
        bearer: Optional[str] = None
    ):
        self.server_url = server_url or os.getenv("FOUNDATION_SERVER_URL", "https://dev.meshx.dev")
        self.bearer = bearer or os.getenv("FOUNDATION_BEARER")
        
        if not self.bearer:
            raise ValueError("Foundation bearer token is required")
    
    def get_client(self) -> Foundation:
        """Get configured Foundation client instance"""
        return Foundation(
            server_url=self.server_url,
            bearer=self.bearer
        )


class FoundationService:
    """Service for interacting with Foundation REST API"""

    def __init__(self, f_client: Foundation):
        self.f_client = f_client

    def _ensure_connected(self) -> Foundation:
        """Ensure Foundation client is connected and return it"""
        if not self.f_client:
            raise ConnectionError("Foundation client is not initialized")
        return self.f_client

    async def execute_query_async(self, sql_query: str) -> str:
        """Execute SQL query asynchronously and return task ID"""
        try:
            client = self._ensure_connected()

            # Use Foundation's data query endpoint
            # Note: This is a placeholder - adjust based on actual Foundation API
            response = await client.data.query_data_products_data_api_data_data_product_query_post_async(
                body={
                    "data_product_ids": ["default"],  # Use default data product
                    "query": sql_query,
                }
            )

            # Extract task ID from response
            # Adjust based on actual Foundation API response structure
            if hasattr(response, "task_id"):
                return response.task_id
            elif hasattr(response, "id"):
                return response.id
            else:
                # Generate a fallback task ID if none provided
                return str(uuid.uuid4())

        except Exception as e:
            logger.error(f"Error executing Foundation query: {e}")
            raise

    async def get_query_result(self, task_id: str) -> Dict[str, Any]:
        """Get result for a completed query task"""
        try:
            # TODO: Implement actual Foundation client call
            # This is a placeholder implementation
            # client = self._ensure_connected()
            # response = await client.data.get_query_result(task_id=task_id)

            return {"status": "completed", "data": [], "metadata": {}}
        except Exception as e:
            logger.error(f"Error getting query result for task {task_id}: {e}")
            raise

    async def get_data_product_data(self, data_product_id: str) -> Dict[str, Any]:
        """Get data product information and metadata"""
        try:
            client = self._ensure_connected()

            # Query Foundation for data product details
            data_product_list = (
                client.data_product.get_entities_api_data_data_product_list_get(
                    x_org="root"  # Default organization
                )
            )

            # Find the specific data product
            for product in data_product_list.data:
                if hasattr(product, "id") and product.id == data_product_id:
                    return {
                        "id": product.id,
                        "name": getattr(product, "name", "Unknown"),
                        "description": getattr(product, "description", ""),
                        "metadata": getattr(product, "metadata", {}),
                        "status": getattr(product, "status", "unknown"),
                    }

            raise ValueError(f"Data product {data_product_id} not found")

        except Exception as e:
            logger.error(f"Error getting data product {data_product_id}: {e}")
            raise

    async def get_products_by_organization(self, organization_id: int) -> List[Dict[str, Any]]:
        """Get all products for a specific organization using Foundation API"""
        try:
            client = self._ensure_connected()
            
            # Use Foundation's products API to get products by organization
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
