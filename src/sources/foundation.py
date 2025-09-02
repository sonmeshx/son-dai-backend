# Foundation REST API
import logging
import os
import uuid
from typing import Any, Dict, List, Optional

from foundation import Foundation
from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner

from src.models.sql_users import AuthenticatedUser

# Set up logger
logger = logging.getLogger(__name__)


class FoundationClient:
    """Foundation client configuration and initialization"""

    def __init__(self, server_url: Optional[str] = None):
        if server_url:
            self.server_url = server_url
        else:
            self.server_url = os.getenv(
                "FOUNDATION_SERVER_URL", "https://dev.meshx.dev"
            )

    def get_client(self, bearer: str) -> Foundation:
        """Get configured Foundation client instance"""
        return Foundation(server_url=self.server_url, bearer=bearer)


class FoundationService:
    """Service for interacting with Foundation REST API"""

    def __init__(self, f_client: Foundation):
        self.f_client = f_client

    def _ensure_connected(self) -> Foundation:
        """Ensure Foundation client is connected and return it"""
        if not self.f_client:
            raise ConnectionError("Fo   undation client is not initialized")
        return self.f_client

    async def execute_query_async(
        self, user: AuthenticatedUser, organization_id: str, sql_query: str
    ) -> str:
        """Execute SQL query asynchronously and return task ID"""
        try:
            client = self._ensure_connected()
            # TODO: user.organization_id

            # Use Foundation's data query endpoint
            # Note: This is a placeholder - adjust based on actual Foundation API
            response = await client.data_product.query_data_products_data_api_data_data_product_query_post_async(
                x_org=organization_id,
                query=sql_query,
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

    async def get_query_result(
        self, user: AuthenticatedUser, task_id: str
    ) -> Dict[str, Any]:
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

    async def get_data_product_data_by_identifier(
        self,
        user: AuthenticatedUser,
        data_product_identifier: str,
        organization_id: str,
    ) -> DataProductEntityWithOwner:
        """Get data product information and metadata"""
        try:
            client = self._ensure_connected()

            data_product_list = (
                client.data_product.get_entities_api_data_data_product_list_get(
                    x_org=organization_id
                )
            )
            for product in data_product_list.entities:
                if product.identifier == data_product_identifier:
                    return product

            raise ValueError(f"Data product {data_product_identifier} not found")

        except Exception as e:
            logger.error(f"Error getting data product {data_product_identifier}: {e}")
            raise

    async def get_products_by_organization(
        self, user: AuthenticatedUser, organization_id: str
    ) -> List[DataProductEntityWithOwner]:
        """Get all products for a specific organization using Foundation API"""
        try:
            client = self._ensure_connected()
            # TODO: remove hardcoded organization_id
            organization_id = "root"
            data_product_list = (
                client.data_product.get_entities_api_data_data_product_list_get(
                    x_org=organization_id
                )
            )
            logger.info(f"Data product list: {data_product_list}")
            return data_product_list.entities

        except Exception as e:
            logger.error(
                f"Error getting products for organization {organization_id}: {e}"
            )
            raise

    async def search_products_by_name(
        self, user: AuthenticatedUser, name: str, organization_id: str
    ) -> List[DataProductEntityWithOwner]:
        """Search products by name using Foundation API"""
        try:
            client = self._ensure_connected()

            data_product_list = (
                client.data_product.get_entities_api_data_data_product_list_get(
                    x_org=organization_id
                )
            )
            for product in data_product_list.entities:
                # TODO: do matching?
                if product.name == name:
                    return [product]

            raise ValueError(f"Data product {name} not found")

        except Exception as e:
            logger.error(f"Error searching products by name '{name}': {e}")
            raise
