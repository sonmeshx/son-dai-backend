"""
Product Metadata Handler for NATS Product Metadata Retrieval Processing

This module handles product metadata retrieval requests via NATS.
"""

import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from nats.aio.client import Client as NATS

# Add parent directory to path to import nats_models
parent_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(parent_dir))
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
            logger.debug(f"Organization: {request.organization}")

            # Create Foundation client
            async with self.get_foundation_client() as foundation_client:
                result = await foundation_client.get_product_metadata(
                    access_token=request.access_token,
                    product_uuid=request.product_uuid,
                    organization_id=request.organization,
                )

            logger.info(
                f"Product metadata request executed successfully for request "
                f"{request.request_id}"
            )

            product_metadata = ProductMetadata.from_dp_metadata_view_data(result)

            return ProductMetadataResponse.success(
                request_id=request.request_id,
                user_id=request.user_id,
                data=product_metadata,
            )

        except Exception as metadata_error:
            logger.error(
                f"Error executing product metadata request for request "
                f"{request.request_id}: "
                f"{metadata_error}"
            )
            return ProductMetadataResponse.error(
                request_id=request.request_id,
                user_id=request.user_id,
                error_message=str(metadata_error),
            )

    def create_error_response(
        self, request: Optional[ProductMetadataRequest], error_message: str
    ) -> ProductMetadataResponse:
        """Create an error response for product metadata requests"""
        if request:
            return ProductMetadataResponse.error(
                request_id=request.request_id,
                user_id=request.user_id,
                error_message=f"Internal error: {error_message}",
            )
        else:
            # Fallback for unparseable requests
            return ProductMetadataResponse.error(
                request_id="unknown",
                user_id=0,
                error_message=f"Failed to parse product metadata request: {error_message}",
            )

    async def publish_response(self, response: ProductMetadataResponse) -> None:
        """Publish the product metadata response to the callback topic"""
        try:
            response_data = response.model_dump_json()
            if self.nc and response.request_id != "unknown":
                await self.nc.publish(
                    f"product_metadata.responses.{response.request_id}",
                    response_data.encode(),
                )
                logger.info(
                    f"Published product metadata response for request {response.request_id}"
                )
        except Exception as e:
            logger.error(
                f"Failed to publish product metadata response for request "
                f"{response.request_id}: {e}"
            )
