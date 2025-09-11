"""
Product Data Quality Handler for NATS Product Data Quality Retrieval Processing

This module handles product data quality retrieval requests via NATS.
"""

import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from nats.aio.client import Client as NATS

# Add parent directory to path to import nats_models
parent_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(parent_dir))
from nats_models import ProductDataQualityRequest, ProductDataQualityResponse

from .base_handler import BaseHandler

logger = logging.getLogger(__name__)


class ProductDataQualityHandler(
    BaseHandler[ProductDataQualityRequest, ProductDataQualityResponse]
):
    """Handler for product data quality retrieval requests"""

    def __init__(self, config, nats_client: NATS):
        super().__init__(config)
        self.nc = nats_client

    async def handle_request(self, msg) -> None:
        """Handle incoming product data quality requests"""
        await self._handle_request_template(msg)

    def parse_request(self, request_data: Dict[str, Any]) -> ProductDataQualityRequest:
        """Parse request data into ProductDataQualityRequest object"""
        return ProductDataQualityRequest(**request_data)

    async def execute_request(
        self, request: ProductDataQualityRequest
    ) -> ProductDataQualityResponse:
        """Execute the product data quality retrieval using Foundation service"""
        try:
            logger.info(
                "Executing product data quality request using Foundation service..."
            )
            logger.debug(f"Product UUID: {request.product_uuid}")
            logger.debug(f"Organization: {request.organization_id}")

            # Create Foundation client
            async with self.get_foundation_client() as foundation_client:
                result = await foundation_client.get_validation_results(
                    access_token=request.access_token,
                    product_uuid=request.product_uuid,
                    organization_id=request.organization_id,
                )

            logger.info(
                f"Product data quality request executed successfully for task "
                f"{request.task_id}"
            )

            return ProductDataQualityResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="success",
                data=result,
                error_message=None,
            )

        except Exception as quality_error:
            logger.error(
                f"Error executing product data quality request for task "
                f"{request.task_id}: "
                f"{quality_error}"
            )
            return ProductDataQualityResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=str(quality_error),
            )

    def create_error_response(
        self, request: Optional[ProductDataQualityRequest], error_message: str
    ) -> ProductDataQualityResponse:
        """Create an error response for product data quality requests"""
        if request:
            return ProductDataQualityResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=f"Internal error: {error_message}",
            )
        else:
            # Fallback for unparseable requests
            return ProductDataQualityResponse(
                task_id="unknown",
                user_id=0,
                status="error",
                data=None,
                error_message=(
                    f"Failed to parse product data quality request: {error_message}"
                ),
            )

    async def publish_response(self, response: ProductDataQualityResponse) -> None:
        """Publish the product data quality response to the callback topic"""
        try:
            response_data = response.model_dump_json()
            if self.nc and response.task_id != "unknown":
                await self.nc.publish(
                    f"product_data_quality.responses.{response.task_id}",
                    response_data.encode(),
                )
            logger.info(
                f"Published product data quality response for task {response.task_id}"
            )
        except Exception as e:
            logger.error(
                f"Failed to publish product data quality response for task "
                f"{response.task_id}: {e}"
            )
