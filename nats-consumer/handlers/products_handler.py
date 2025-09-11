"""
Products Handler for NATS Products Retrieval Processing

This module handles products retrieval requests via NATS.
"""

import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from nats.aio.client import Client as NATS

# Add parent directory to path to import nats_models
parent_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(parent_dir))
from nats_models import ProductsRequest, ProductsResponse

from .base_handler import BaseHandler

logger = logging.getLogger(__name__)


class ProductsHandler(BaseHandler[ProductsRequest, ProductsResponse]):
    """Handler for products retrieval requests"""

    def __init__(self, config, nats_client: NATS):
        super().__init__(config)
        self.nc = nats_client

    async def handle_request(self, msg) -> None:
        """Handle incoming products requests"""
        await self._handle_request_template(msg)

    def parse_request(self, request_data: Dict[str, Any]) -> ProductsRequest:
        """Parse request data into ProductsRequest object"""
        return ProductsRequest(**request_data)

    async def execute_request(self, request: ProductsRequest) -> ProductsResponse:
        """Execute the products retrieval using Foundation service"""
        try:
            logger.info("Executing products request using Foundation service...")
            logger.debug(f"Organization: {request.organization_id}")

            # Create Foundation client
            async with self.get_foundation_client() as foundation_client:
                result = await foundation_client.get_products_by_organization(
                    request.access_token, request.organization_id
                )

            logger.info(
                f"Products request executed successfully for task {request.task_id}"
            )
            return ProductsResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="success",
                data=result,
                error_message=None,
            )

        except Exception as products_error:
            logger.error(
                f"Error executing products request for task {request.task_id}: "
                f"{products_error}"
            )
            return ProductsResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=str(products_error),
            )

    def create_error_response(
        self, request: Optional[ProductsRequest], error_message: str
    ) -> ProductsResponse:
        """Create an error response for products requests"""
        if request:
            return ProductsResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=f"Internal error: {error_message}",
            )
        else:
            # Fallback for unparseable requests
            return ProductsResponse(
                task_id="unknown",
                user_id=0,
                status="error",
                data=None,
                error_message=f"Failed to parse products request: {error_message}",
            )

    async def publish_response(self, response: ProductsResponse) -> None:
        """Publish the products response to the callback topic"""
        try:
            response_data = response.model_dump_json()
            if self.nc and response.task_id != "unknown":
                await self.nc.publish(
                    f"products.responses.{response.task_id}", response_data.encode()
                )
                logger.info(f"Published products response for task {response.task_id}")
        except Exception as e:
            logger.error(
                f"Failed to publish products response for task {response.task_id}: {e}"
            )
