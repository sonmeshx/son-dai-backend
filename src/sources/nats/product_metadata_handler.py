"""
Product Metadata Handler for NATS

This module handles product metadata retrieval via NATS.
"""

import asyncio
import json
import jwt
import logging
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from nats_models import (
    ProductMetadata,
    ProductMetadataRequest,
    ProductMetadataResponse,
)
from src.config import config
from src.models.sql_users import AuthenticatedUser

if TYPE_CHECKING:
    from .service import NATSService

# Set up logger
logger = logging.getLogger(__name__)


class ProductMetadataHandler:
    """Handler for product metadata operations via NATS"""

    def __init__(self, nats_service: "NATSService"):
        self.nats_service = nats_service

    async def get_product_metadata(
        self,
        user: AuthenticatedUser,
        product_uuid: str,
        organization_id: str | None = None,
        timeout: float = 30.0,
    ) -> ProductMetadata:
        """Get product metadata for a specific product UUID via NATS"""
        try:
            # Generate request ID for tracking
            request_id = str(uuid.uuid4())

            # Get NATS connection - ensure connected first
            nats_client = self.nats_service.nats_client
            await nats_client.connect()
            nc = nats_client.get_connection()

            # Create callback topic with unique request ID
            callback_topic_base = f"foundation.events.data_product.response.metadata.{request_id}"
            callback_topic = self.nats_service.nats_client.build_subject(callback_topic_base)
            # Create a future to wait for the response
            response_future: asyncio.Future[ProductMetadataResponse] = asyncio.Future()

            async def response_handler(msg):
                try:
                    # Parse Foundation's raw response
                    foundation_response = json.loads(msg.data.decode())

                    # logger.info(f"Raw response for request {request_id}: {json.dumps(foundation_response, indent=2)}")

                    # Check if this response is for our request
                    if foundation_response.get('request_id') != request_id:
                        logger.debug(f"Ignoring response for different request: {foundation_response.get('request_id')}")
                        return

                    logger.info(
                        f"Received product metadata response for request {request_id}: "
                        f"{foundation_response.get('status')}"
                    )

                    # Create our response object from Foundation's response
                    if foundation_response.get('status') == 'error':
                        response = ProductMetadataResponse.error(
                            request_id=request_id,
                            error_message=foundation_response.get('error_message', 'Unknown error')
                        )
                    else:
                        # Handle success response - Foundation sends metadata
                        metadata = foundation_response.get('data')
                        if metadata:
                            response = ProductMetadataResponse.success(
                                request_id=request_id,
                                data=metadata
                            )
                        else:
                            response = ProductMetadataResponse.error(
                                request_id=request_id,
                                error_message="No metadata returned"
                            )

                    if not response_future.done():
                        response_future.set_result(response)
                except Exception as e:
                    logger.error(
                        f"Error handling product metadata response for request "
                        f"{request_id}: {e}"
                    )
                    if not response_future.done():
                        response_future.set_exception(e)

            # Subscribe to response topic using JetStream (ephemeral, deliver new only)
            # Use cached JetStream context for better performance
            js = await nats_client.get_jetstream()
            from nats.js.api import DeliverPolicy, ConsumerConfig
            subscription = await js.subscribe(
                callback_topic,
                cb=response_handler,
                config=ConsumerConfig(deliver_policy=DeliverPolicy.NEW)
            )
            logger.info(
                f"Subscribed to product metadata response topic (JetStream): {callback_topic}"
            )

            try:
                if not user.access_token:
                    raise ValueError("Access token is required")

                # Extract Auth0 subject to use as user_id
                try:
                    decoded = jwt.decode(user.access_token, options={"verify_signature": False})
                    auth0_subject = decoded.get('sub', '')
                    logger.info(f"Using Auth0 subject as user_id: {auth0_subject}")
                except Exception as e:
                    logger.error(f"Failed to extract Auth0 subject: {e}")
                    auth0_subject = str(user.id)  # Fallback to integer ID as string

                # Create product metadata request using ProductMetadataRequest
                product_metadata_request = ProductMetadataRequest(
                    request_id=request_id,
                    identifier=product_uuid, # Foundation expects 'identifier' field as UUID
                    user_id=auth0_subject,  # Send Auth0 subject as user_id
                    organization=organization_id or config.foundation_organization,
                    callback_topic=callback_topic,
                    access_token=user.access_token,
                    user_email=user.email,  
                )

                # Publish product metadata request
                request_data = product_metadata_request.model_dump_json()
                logger.info(f"Request model: {product_metadata_request.model_dump()}")
                logger.info(f"Request payload: {request_data}")

                # Publish using JetStream with prefix
                request_topic = self.nats_service.nats_client.build_subject("foundation.events.data_product.request.metadata")
                await js.publish(request_topic, request_data.encode())

                logger.info(
                    f"Published product metadata request for request {request_id}: "
                    f"product_uuid {product_uuid}"
                )

                # Wait for response with timeout
                response = await asyncio.wait_for(response_future, timeout=timeout)
                if response.status != "success":
                    raise ValueError(
                        f"Product metadata query failed for product {product_uuid}: "
                        f"{response.error_message}"
                    )

                logger.info(
                    f"Successfully retrieved product metadata for product "
                    f"{product_uuid}"
                )
                if response.data is None:
                    raise ValueError("No data returned from product metadata request")

                # Convert metadata response to ProductMetadata format
                metadata = response.data
                if isinstance(metadata, dict):
                    # Foundation returns ProductMetadata directly, validate it
                    return ProductMetadata.model_validate(metadata)
                else:
                    # Fallback for unexpected data format
                    return ProductMetadata()

            finally:
                # Clean up subscription
                await subscription.unsubscribe()
                logger.info(
                    f"Unsubscribed from product metadata response topic: "
                    f"{callback_topic}"
                )

        except asyncio.TimeoutError:
            logger.error(
                f"Product metadata request timed out for product {product_uuid}"
            )
            raise TimeoutError(
                f"Product metadata request timed out for product {product_uuid}"
            )
        except Exception as e:
            logger.error(
                f"Error getting product metadata for product {product_uuid}: {e}"
            )
            raise
