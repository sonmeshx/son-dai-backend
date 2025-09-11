"""
Standalone Foundation API client for NATS Broker

This module provides a simplified Foundation API client that only handles
SQL query execution, keeping the nats-broker package independent.
"""

import logging
from typing import Any, List

from foundation import Foundation
from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner
from foundation.models.dpmetadataviewdata import DPMetadataViewData

logger = logging.getLogger(__name__)


class FoundationClient:
    """Simplified Foundation API client for SQL query execution"""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    async def execute_query(
        self, sql_query: str, access_token: str, organization_id: str = "root"
    ) -> Any:
        """
        Execute a SQL query against the Foundation API

        Args:
            sql_query: The SQL query to execute
            access_token: Access token for authentication
            organization_id: Organization ID (default: "root")

        Returns:
            Query result data

        Raises:
            Exception: If the query execution fails
        """
        try:
            logger.info(f"Executing query: {sql_query}")

            # Create Foundation client with the access token for this request
            client = Foundation(server_url=self.base_url, bearer=access_token)

            # Use the Foundation SDK to execute the query
            result = await client.data_product.query_data_products_data_api_data_data_product_query_post_async(  # noqa: E501
                x_org=organization_id,
                query=sql_query,
            )

            result_info = len(result) if isinstance(result, list) else "data"
            logger.info(f"Query executed successfully, returned {result_info}")

            return result

        except Exception as e:
            error_msg = f"Foundation API error: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)

    async def get_products_by_organization(
        self, access_token: str, organization_id: str = "root"
    ) -> List[DataProductEntityWithOwner]:
        """
        Get all products for a specific organization

        Args:
            access_token: Access token for authentication
            organization_id: Organization ID (default: "root")

        Returns:
            List of products for the organization

        Raises:
            Exception: If the products retrieval fails
        """
        try:
            logger.info(f"Getting products for organization: {organization_id}")

            # Create Foundation client with the access token for this request
            client = Foundation(server_url=self.base_url, bearer=access_token)

            # Use the Foundation SDK to get products
            data_product_list = (
                client.data_product.get_entities_api_data_data_product_list_get(
                    x_org=organization_id
                )
            )

            products = data_product_list.entities
            logger.info(
                f"Retrieved {len(products)} products for organization {organization_id}"
            )

            # logger.debug(f"Products: {products}")
            return products

        except Exception as e:
            error_msg = f"Foundation API error getting products: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)

    async def get_product_metadata(
        self, access_token: str, product_uuid: str, organization_id: str = "root"
    ) -> DPMetadataViewData:
        """
        Get product metadata by product UUID

        Args:
            access_token: Access token for authentication
            product_uuid: Product UUID to get metadata for
            organization_id: Organization ID (default: "root")

        Returns:
            Product metadata data

        Raises:
            Exception: If the product metadata retrieval fails
        """
        try:
            logger.info(
                f"Getting product metadata for product: {product_uuid} "
                f"and organization: {organization_id}"
            )

            # Create Foundation client with the access token for this request
            client = Foundation(server_url=self.base_url, bearer=access_token)

            # Use the Foundation SDK to get product metadata
            result = await client.data_product.get_entity_metadata_api_data_data_product_metadata_get_async(
                identifier=product_uuid,
                x_org=organization_id,
            )

            logger.info(
                f"Retrieved product metadata for product {product_uuid} "
                f"and organization: {organization_id}"
            )
            logger.info(f"Result: {result}")

            return result

        except Exception as e:
            error_msg = f"Foundation API error getting product metadata: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)

    async def get_validation_results(
        self, access_token: str, product_uuid: str, organization_id: str = "root"
    ) -> Any:
        """
        Get validation results for a specific product

        Args:
            access_token: Access token for authentication
            product_uuid: Product UUID to get validation results for
            organization_id: Organization ID (default: "root")

        Returns:
            Validation results data

        Raises:
            Exception: If the validation results retrieval fails
        """
        try:
            logger.info(
                f"Getting validation results for product: {product_uuid} "
                f"and organization: {organization_id}"
            )

            # Create Foundation client with the access token for this request
            client = Foundation(server_url=self.base_url, bearer=access_token)

            # Use the Foundation SDK to get validation results
            result = await client.data_product.get_validation_results_api_data_data_product_quality_validations_get_async(  # noqa: E501
                identifier=product_uuid,
                x_org=organization_id,
            )

            logger.info(
                f"Retrieved validation results for product {product_uuid} "
                f"and organization: {organization_id}"
            )
            logger.info(f"Result: {result}")

            return result

        except Exception as e:
            error_msg = f"Foundation API error getting validation results: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)

    async def close(self) -> None:
        """Close the Foundation client"""
        # The Foundation SDK doesn't require explicit closing
        pass

    async def __aenter__(self):
        """Async context manager entry"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close()
