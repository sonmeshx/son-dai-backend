# Foundation REST API
import logging
import os
import uuid
from typing import Any, Dict, List, Optional

from foundation import Foundation
from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner
from foundation.models.dpmetadataviewdata import DPMetadataViewData
from pydantic import BaseModel, Field

from src.models.sql_task_registry import TaskId
from src.models.sql_users import AuthenticatedUser


class SchemaFieldMetadata(BaseModel):
    """Schema field metadata for data product fields"""

    description: Optional[str] = None
    primary: Optional[bool] = None
    optional: Optional[bool] = None
    classification_name: Optional[str] = None
    sensitivity_names: Optional[List[str]] = None
    tags: Optional[List[str]] = None


class DataProductMetadataResponse(BaseModel):
    """Data product metadata response model"""

    tags: List[str]
    classification_name: Optional[str] = Field(None, alias="classificationName")
    sensitivity_names: Optional[List[str]] = Field(None, alias="sensitivityNames")
    fields: Optional[Dict[str, SchemaFieldMetadata]] = None

    class Config:
        populate_by_name = True  # Allow both field name and alias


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

    async def execute_query(self, user: AuthenticatedUser, sql_query: str) -> Any:
        """Execute SQL query asynchronously and return task ID"""
        try:
            client = self._ensure_connected()

            logger.info(f"Executing query: {sql_query}")
            # TODO: user.organization_id
            organization_id = "root"
            return await client.data_product.query_data_products_data_api_data_data_product_query_post_async(  # noqa: E501
                x_org=organization_id,
                query=sql_query,
            )
        except Exception as e:
            raise Exception(f"Error executing Foundation query: {e}")

    async def execute_query_task(
        self, user: AuthenticatedUser, sql_query: str
    ) -> TaskId:
        """Execute SQL query asynchronously and return task ID"""
        try:
            # TODO: get new client with the correct bearer token
            client = self._ensure_connected()

            logger.info(f"Executing query: {sql_query}")
            # TODO: user.organization_id
            # TODO: root
            organization_id = "root"
            response = await client.data_product.query_data_products_data_api_data_data_product_query_post_async(  # noqa: E501
                x_org=organization_id,
                query=sql_query,
            )
            logger.info(f"Response: {response}")
            # TODO this is fake for now
            taskId = str(uuid.uuid4())
            return taskId

        except Exception as e:
            logger.error(f"Error executing Foundation query: {e}")
            raise

    async def get_query_result(
        self, user: AuthenticatedUser, task_id: TaskId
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

            matches = []
            for product in data_product_list.entities:
                if name.lower() in product.name.lower():
                    matches.append(product)
            return matches

        except Exception as e:
            logger.error(f"Error searching products by name '{name}': {e}")
            raise

    async def get_product_metadata(
        self, user: AuthenticatedUser, organization_id: str, product_uuid: str
    ) -> DPMetadataViewData:
        """Get product details using Foundation API"""
        try:
            client = self._ensure_connected()
            logger.info(f"Getting product details for {product_uuid}")

            res = await client.data_product.get_entity_metadata_api_data_data_product_metadata_get_async(  # noqa: E501
                identifier=product_uuid,
                x_org=organization_id,
            )
            return res
        except Exception as e:
            logger.error(f"Error getting product metadata for {product_uuid}: {e}")
            raise
