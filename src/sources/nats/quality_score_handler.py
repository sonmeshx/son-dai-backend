"""
Quality Score Handler for NATS

This module handles quality score retrieval via NATS.
"""

import asyncio
import json
import jwt
import logging
import uuid
from typing import TYPE_CHECKING, Any

from nats_models import ProductDataQualityRequest, ProductDataQualityResponse
from src.config import config
from src.models.sql_users import AuthenticatedUser

if TYPE_CHECKING:
    from .service import NATSService

# Set up logger
logger = logging.getLogger(__name__)


class QualityScoreHandler:
    """Handler for quality score operations via NATS"""

    def __init__(self, nats_service: "NATSService"):
        self.nats_service = nats_service

    async def get_quality_score(
        self,
        user: AuthenticatedUser,
        product_uuid: str,
        organization_id: str | None = None,
        timeout: float = 30.0,
    ) -> float:
        """Get the quality score for a product via NATS using validation results API"""
        try:
            # Generate a unique request ID for this request
            request_id = str(uuid.uuid4())

            # Get NATS connection - ensure connected first
            nats_client = self.nats_service.nats_client
            await nats_client.connect()
            nc = nats_client.get_connection()

            # Create callback topic with unique request ID
            callback_topic_base = f"foundation.events.data_product.response.quality.{request_id}"
            callback_topic = self.nats_service.nats_client.build_subject(callback_topic_base)

            # Create a future to wait for the response
            response_future: asyncio.Future[ProductDataQualityResponse] = (
                asyncio.Future()
            )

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
                        f"Received quality score response for request {request_id}: "
                        f"{foundation_response.get('status')}"
                    )

                    # Create our response object from Foundation's response
                    if foundation_response.get('status') == 'error':
                        response = ProductDataQualityResponse.error(
                            request_id=request_id,
                            error_message=foundation_response.get('error_message', 'Unknown error')
                        )
                    else:
                        # Handle success response
                        quality_data = foundation_response.get('data')
                        response = ProductDataQualityResponse.success(
                            request_id=request_id,
                            data=quality_data
                        )

                    if not response_future.done():
                        response_future.set_result(response)
                except Exception as e:
                    logger.error(
                        f"Error handling quality score response for request {request_id}: {e}"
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
            logger.info(f"Subscribed to quality score response topic (JetStream): {callback_topic}")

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

                # Create product data quality request
                request = ProductDataQualityRequest(
                    request_id=request_id,
                    user_id=auth0_subject,  # Send Auth0 subject as user_id
                    product_uuid=product_uuid,
                    organization=organization_id or config.foundation_organization,
                    callback_topic=callback_topic,
                    access_token=user.access_token,
                    user_email=user.email,  
                )

                # Publish product data quality request
                request_data = request.model_dump_json()
                logger.info(f"Request payload: {request_data}")

                # Publish using JetStream with prefix
                request_topic = self.nats_service.nats_client.build_subject("foundation.events.data_product.request.quality")
                await js.publish(request_topic, request_data.encode())

                logger.info(
                    f"Published quality score request for request {request_id}: "
                    f"product {product_uuid}"
                )

                # Wait for response with timeout
                response = await asyncio.wait_for(response_future, timeout=timeout)
                if response.status != "success":
                    raise ValueError(
                        f"Quality score query failed for {product_uuid}: "
                        f"{response.error_message}"
                    )

                # Parse the quality score from the validation results
                quality_score = self._parse_quality_score_from_response(
                    response.data, product_uuid
                )

                logger.info(
                    f"Successfully retrieved quality score {quality_score} "
                    f"for product {product_uuid}"
                )
                return quality_score

            finally:
                # Clean up subscription
                await subscription.unsubscribe()
                logger.info(
                    f"Unsubscribed from quality score response topic: {callback_topic}"
                )

        except asyncio.TimeoutError:
            logger.error(f"Quality score request timed out for product {product_uuid}")
            raise TimeoutError(
                f"Quality score request timed out for product {product_uuid}"
            )
        except Exception as e:
            logger.error(f"Error getting quality score for {product_uuid}: {e}")
            raise

    def _parse_quality_score_from_response(self, data: Any, product_uuid: str) -> float:
        """Parse the quality score from the validation results response"""
        if not data:
            raise ValueError(f"No quality score data returned for {product_uuid}")

        # Extract the quality score from the validation results
        # The validation results should contain success_percent or similar field
        if isinstance(data, list) and len(data) > 0:
            # If it's a list, get the latest result
            latest_result = data[0]
            if isinstance(latest_result, dict):
                # Look for common quality score field names
                quality_score = None
                for field in [
                    "success_percent",
                    "quality_score",
                    "score",
                    "success_rate",
                ]:
                    if field in latest_result and latest_result[field] is not None:
                        quality_score = latest_result[field]
                        break

                if quality_score is None:
                    raise ValueError(
                        f"Quality score not found in validation results "
                        f"for {product_uuid}: {latest_result}"
                    )
            else:
                raise ValueError(
                    f"Invalid validation result format for {product_uuid}: "
                    f"{latest_result}"
                )
        elif isinstance(data, dict):
            # If it's a single dict, look for quality score directly
            quality_score = None
            for field in [
                "success_percent",
                "quality_score",
                "score",
                "success_rate",
            ]:
                if field in data and data[field] is not None:
                    quality_score = data[field]
                    break

            if quality_score is None:
                raise ValueError(
                    f"Quality score not found in validation results "
                    f"for {product_uuid}: {data}"
                )
        else:
            raise ValueError(
                f"Invalid validation results format for {product_uuid}: {data}"
            )

        return float(quality_score)
