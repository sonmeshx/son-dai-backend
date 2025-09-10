"""
Product Metadata Handler for NATS Product Metadata Retrieval Processing

This module handles product metadata retrieval requests via NATS.
"""

import logging
from typing import Any, Dict, Optional

from nats.aio.client import Client as NATS
from nats_models import ProductMetadata, ProductMetadataRequest, ProductMetadataResponse

from .base_handler import BaseHandler

logger = logging.getLogger(__name__)


class ProductMetadataHandler(
    BaseHandler[ProductMetadataRequest, ProductMetadataResponse]
):
    """Handler for product metadata retrieval requests"""

    def __init__(self, config, nats_client: NATS):
        super().__init__(config)
        self.nc = nats_client

    async def handle_request(self, msg) -> None:
        """Handle incoming product metadata requests"""
        await self._handle_request_template(msg)

    def parse_request(self, request_data: Dict[str, Any]) -> ProductMetadataRequest:
        """Parse request data into ProductMetadataRequest object"""
        return ProductMetadataRequest(**request_data)

    async def execute_request(
        self, request: ProductMetadataRequest
    ) -> ProductMetadataResponse:
        """Execute the product metadata retrieval using Foundation service"""
        try:
            logger.info(
                "Executing product metadata request using Foundation service..."
            )
            logger.debug(f"Product UUID: {request.product_uuid}")
            logger.debug(f"Organization: {request.organization_id}")

            # Create Foundation client
            async with self.get_foundation_client() as foundation_client:
                result = await foundation_client.get_product_metadata(
                    access_token=request.access_token,
                    product_uuid=request.product_uuid,
                    organization_id=request.organization_id,
                )

            logger.info(
                f"Product metadata request executed successfully for task "
                f"{request.task_id}"
            )

            # Convert DPMetadataViewData to ProductMetadata for proper serialization
            product_metadata = ProductMetadata.from_dp_metadata_view_data(result)
            logger.info("Converted DPMetadataViewData to ProductMetadata")

            return ProductMetadataResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="success",
                data=product_metadata,
                error_message=None,
            )

        except Exception as metadata_error:
            logger.error(
                f"Error executing product metadata request for task "
                f"{request.task_id}: "
                f"{metadata_error}"
            )
            return ProductMetadataResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=str(metadata_error),
            )

    def create_error_response(
        self, request: Optional[ProductMetadataRequest], error_message: str
    ) -> ProductMetadataResponse:
        """Create an error response for product metadata requests"""
        if request:
            return ProductMetadataResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=f"Internal error: {error_message}",
            )
        else:
            # Fallback for unparseable requests
            return ProductMetadataResponse(
                task_id="unknown",
                user_id=0,
                status="error",
                data=None,
                error_message=(
                    f"Failed to parse product metadata request: {error_message}"
                ),
            )

    async def publish_response(self, response: ProductMetadataResponse) -> None:
        """Publish the product metadata response to the callback topic"""
        try:
            response_data = response.model_dump_json()
            logger.info(f"Response data: {response_data}")
            if self.nc and response.task_id != "unknown":
                await self.nc.publish(
                    f"product_metadata.responses.{response.task_id}",
                    response_data.encode(),
                )
                logger.info(
                    f"Published product metadata response for task {response.task_id}"
                )
        except Exception as e:
            logger.error(
                f"Failed to publish product metadata response for task "
                f"{response.task_id}: {e}"
            )
