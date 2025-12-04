"""
Products Handler for NATS

This module handles products retrieval via NATS.
"""

import asyncio
import json
import logging
import uuid
from typing import TYPE_CHECKING, Any, List

import jwt
from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner

from nats_models import ProductsRequest, ProductsResponse
from src.config import config
from src.models.sql_users import AuthenticatedUser

if TYPE_CHECKING:
    from .service import NATSService

# Set up logger
logger = logging.getLogger(__name__)


class ProductsHandler:
    """Handler for products operations via NATS"""

    def __init__(self, nats_service: "NATSService"):
        self.nats_service = nats_service

    async def get_products_by_organization(
        self,
        user: AuthenticatedUser,
        organization_id: str | None = None,
        timeout: float = 60.0,
    ) -> List[DataProductEntityWithOwner]:
        """Get all products for a specific organization via NATS"""
        try:
            # Generate request ID for tracking
            request_id = str(uuid.uuid4())
            logger.info(
                f"Starting products request for organization '{organization_id}' with request_id: {request_id}"
            )

            # Get NATS connection - ensure connected first
            nats_client = self.nats_service.nats_client
            await nats_client.connect()
            nc = nats_client.get_connection()

            # Create callback topic with unique request ID
            callback_topic_base = f"foundation.events.data_product.response.list.{request_id}"
            callback_topic = self.nats_service.nats_client.build_subject(
                callback_topic_base
            )
            logger.info(f"Using unique callback topic: {callback_topic}")

            # Create a future to wait for the response
            response_future: asyncio.Future[ProductsResponse] = asyncio.Future()

            async def response_handler(msg):
                try:
                    # Parse Foundation's raw response
                    foundation_response = json.loads(msg.data.decode())

                    # logger.info(
                    #     f"Raw response for request {request_id}: {json.dumps(foundation_response, indent=2)}"
                    # )

                    # Check if this response is for our request
                    if foundation_response.get("request_id") != request_id:
                        # this must never happen
                        logger.error(
                            f"Ignoring response for different request: {foundation_response.get('request_id')}"
                        )
                        return

                    logger.info(
                        f"Received products response for request {request_id}: "
                        f"{foundation_response.get('status')}"
                    )

                    # Create our response object from Foundation's response
                    if foundation_response.get("status") == "error":
                        response = ProductsResponse.error(
                            request_id=request_id,
                            error_message=foundation_response.get(
                                "error_message", "Unknown error"
                            ),
                        )
                    else:
                        # Handle success response - convert dicts to Pydantic models
                        raw_products = foundation_response.get("data", {}).get(
                            "entities", []
                        )

                        # Convert dict data to DataProductEntityWithOwner models
                        product_models = [
                            DataProductEntityWithOwner.model_validate(product)
                            for product in raw_products
                        ]

                        response = ProductsResponse.success(
                            request_id=request_id, data=product_models
                        )

                    if not response_future.done():
                        response_future.set_result(response)
                except Exception as e:
                    logger.error(
                        f"Error handling products response for request {request_id}: {e}"
                    )
                    if not response_future.done():
                        response_future.set_exception(e)

            # Subscribe to response topic using JetStream (ephemeral, deliver new only)
            # Use cached JetStream context for better performance
            js = await nats_client.get_jetstream()
            from nats.js.api import ConsumerConfig, DeliverPolicy

            subscription = await js.subscribe(
                callback_topic,
                cb=response_handler,
                config=ConsumerConfig(deliver_policy=DeliverPolicy.NEW),
            )
            logger.info(
                f"Subscribed to products response topic (JetStream): {callback_topic}"
            )

            try:
                if not user.access_token:
                    raise ValueError("Access token is required")

                # Extract Auth0 subject to use as user_id
                try:
                    decoded = jwt.decode(
                        user.access_token, options={"verify_signature": False}
                    )
                    auth0_subject = decoded.get("sub", "")
                    logger.info(f"Using Auth0 subject as user_id: {auth0_subject}")
                except Exception as e:
                    logger.error(f"Failed to extract Auth0 subject: {e}")
                    auth0_subject = str(user.id)  # Fallback to integer ID as string

                # Create products request with Auth0 subject as user_id
                products_request = ProductsRequest(
                    request_id=request_id,
                    user_id=auth0_subject,  # Send Auth0 subject as user_id
                    organization=organization_id or config.foundation_organization,
                    callback_topic=callback_topic,
                    access_token=user.access_token,  # Send original token
                    user_email=user.email,  
                )

                # Publish products request
                request_data = products_request.model_dump_json()
                logger.info(
                    f"Publishing products request to 'foundation.events.data_product.request.list' topic..."
                )
                logger.info(f"Request payload: {request_data}")

                # Publish using JetStream with prefix
                request_topic = self.nats_service.nats_client.build_subject(
                    "foundation.events.data_product.request.list"
                )
                await js.publish(request_topic, request_data.encode())
                logger.info("JetStream publish completed successfully")

                logger.info(
                    f"Published products request for request {request_id}: "
                    f"organization {organization_id}"
                )

                # Wait for response with timeout
                logger.info(
                    f"Waiting for response on topic '{callback_topic}' (timeout: {timeout}s)..."
                )
                response = await asyncio.wait_for(response_future, timeout=timeout)
                logger.info(f"Received response for request {request_id}")
                if response.status != "success":
                    raise ValueError(
                        f"Products query failed for organization {organization_id}: "
                        f"{response.error_message}"
                    )

                logger.info(
                    f"Successfully retrieved products for organization "
                    f"{organization_id}"
                )
                # Return the products list from response.data
                return response.data.get("products", [])

            finally:
                # Clean up subscription
                await subscription.unsubscribe()
                logger.info(
                    f"Unsubscribed from products response topic: {callback_topic}"
                )

        except asyncio.TimeoutError:
            logger.error(
                f"TIMEOUT: Products request timed out for organization {organization_id} after {timeout}s"
            )
            logger.error(
                f"No response received on topic: {callback_topic if 'callback_topic' in locals() else 'unknown'}"
            )
            logger.error(f"Request ID: {request_id}")
            logger.error(
                f"Published to topic: foundation.events.data_product.request.list"
            )
            logger.error(
                f"Expected response topic: {callback_topic if 'callback_topic' in locals() else 'unknown'}"
            )
            raise TimeoutError(
                f"Products request timed out for organization {organization_id}"
            )
        except Exception as e:
            logger.error(
                f"Error getting products for organization {organization_id}: {e}"
            )
            raise
