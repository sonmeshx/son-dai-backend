# Foundation REST API
import logging
import os
import uuid
from typing import Any, Dict, List, Optional

from foundation import Foundation
from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner
from foundation.models.dpmetadataviewdata import DPMetadataViewData
from foundation.models.validationresults import ValidationResults
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.sql_task_registry import TaskId, TaskResponse, TaskStatus
from src.models.sql_users import AuthenticatedUser
from src.services.service_tasks import TasksService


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

    def __init__(self, f_client: Foundation, session: Optional[AsyncSession] = None):
        self.f_client = f_client
        self.session = session
        self.tasks_service = TasksService(session) if session else None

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
    ) -> TaskResponse:
        """Execute SQL query asynchronously and return task ID"""
        try:
            # Generate task ID
            task_id = str(uuid.uuid4())

            # Create task in registry if tasks service is available
            if self.tasks_service:
                # Generate cache key for this task
                cache_key = f"foundation_query_{task_id}"
                task = await self.tasks_service.create_task(
                    task_id=task_id, user=user, cache_key=cache_key
                )
                logger.info(f"Created task {task_id} in registry")

            # TODO: get new client with the correct bearer token
            client = self._ensure_connected()

            logger.info(f"Executing query: {sql_query}")
            # TODO: user.organization_id
            # TODO: root
            organization_id = "root"
            logger.info(f"query: {sql_query}")
            response = await client.data_product.query_data_products_data_api_data_data_product_query_post_async(  # noqa: E501
                x_org=organization_id,
                query=sql_query,
            )
            logger.info(f"Response: {response}")

            # Write result to task registry if tasks service is available
            if self.tasks_service:
                try:
                    # Convert response to JSON-serializable format for caching
                    if response:
                        # Try to convert to dict if it has model_dump method
                        if hasattr(response, "model_dump"):
                            result_data = response.model_dump()
                        # Try to convert to dict if it has a dict method
                        elif hasattr(response, "dict"):
                            result_data = response.dict()
                        # If it's already a dict, use it as is
                        elif isinstance(response, dict):
                            result_data = response
                        # Otherwise, convert to string
                        else:
                            result_data = str(response)
                    else:
                        result_data = {"message": "No data returned"}
                    success = await self.tasks_service.write_task_result(
                        task_id=task.task_id, user=user, data=result_data
                    )
                    if success:
                        logger.info(f"Successfully wrote result for task {task_id}")
                    else:
                        logger.error(f"Failed to write result for task {task_id}")
                except Exception as cache_error:
                    logger.error(f"Error writing to task registry: {cache_error}")
                    # Update task status to failed
                    await self.tasks_service.update_task_status(
                        task_id=task_id,
                        user=user,
                        status=TaskStatus.FAILED,
                        error_message=f"Failed to cache result: {cache_error}",
                    )

            return task

        except Exception as e:
            logger.error(f"Error executing Foundation query: {e}")
            # Update task status to failed if tasks service is available
            if self.tasks_service and "task_id" in locals():
                try:
                    await self.tasks_service.update_task_status(
                        task_id=task_id,
                        user=user,
                        status=TaskStatus.FAILED,
                        error_message=str(e),
                    )
                except Exception as update_error:
                    logger.error(f"Failed to update task status: {update_error}")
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

    async def get_product_by_urn(
        self, user: AuthenticatedUser, urn: str, organization_id: str
    ) -> DataProductEntityWithOwner:
        """Get a single product by exact URN match using Foundation API"""
        try:
            client = self._ensure_connected()

            data_product_list = (
                client.data_product.get_entities_api_data_data_product_list_get(
                    x_org=organization_id
                )
            )

            for product in data_product_list.entities:
                if product.urn == urn:
                    return product

            raise ValueError(f"Product with URN '{urn}' not found")

        except ValueError:
            # Re-raise ValueError as is
            raise
        except Exception as e:
            logger.error(f"Error getting product by URN '{urn}': {e}")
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

    async def get_data_product_quality_overview(
        self, user: AuthenticatedUser, organization_id: str, product_uuid: str
    ) -> ValidationResults:
        """Get data product quality overview using Foundation API"""
        try:
            client = self._ensure_connected()
            logger.info(f"Getting data product quality overview for {product_uuid}")

            # Get validation results for the specific product
            validation_results = await client.data_product.get_validation_results_api_data_data_product_quality_validations_get_async(  # noqa: E501
                identifier=product_uuid,
                x_org=organization_id,
            )

            return validation_results
        except Exception as e:
            logger.error(
                f"Error getting data product quality overview for {product_uuid}: {e}"
            )
            raise
