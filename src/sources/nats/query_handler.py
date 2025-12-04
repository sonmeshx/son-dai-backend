"""
Query Handler for NATS

This module handles SQL query execution via NATS.
"""

import json
import logging
import uuid
from typing import TYPE_CHECKING, Any, Callable

from nats_models import QueryRequest, QueryResponse
from src.config import config
from src.models.sql_task_registry import TaskResponse, TaskStatus
from src.models.sql_users import AuthenticatedUser

if TYPE_CHECKING:
    from .service import NATSService

# Set up logger
logger = logging.getLogger(__name__)


class QueryHandler:
    """Handler for SQL query operations via NATS"""

    def __init__(self, nats_service: "NATSService"):
        self.nats_service = nats_service

    async def execute_query_task(
        self,
        user: AuthenticatedUser,
        sql_query: str,
        callback: Callable[[QueryResponse], Any],
    ) -> TaskResponse:
        """Execute SQL query asynchronously via NATS and return task ID"""
        subscription = None
        request_id = None

        try:
            # Generate request ID
            request_id = str(uuid.uuid4())
            task_id = request_id  # Keep task_id for backward compatibility

            # Create task in registry if tasks service is available
            if self.nats_service.tasks_service:
                cache_key = f"nats_query_{task_id}"
                task = await self.nats_service.tasks_service.create_task(
                    task_id=task_id, user=user, request_id=request_id, cache_key=cache_key
                )
                logger.info(f"Created task {task_id} in registry")
            else:
                # Create a minimal task response if no tasks service
                task = TaskResponse(
                    task_id=task_id,
                    user_id=user.id,
                    status=TaskStatus.PENDING,
                    created_at=None,  # Will be set by the service
                    updated_at=None,
                    completed_at=None,
                    error_message=None,
                    expires_at=None,
                )

            # Get NATS connection - ensure connected first
            nats_client = self.nats_service.nats_client
            await nats_client.connect()
            nc = nats_client.get_connection()

            # Create callback topic for this specific request
            callback_topic_base = f"foundation.events.data_product.response.query.{request_id}"
            callback_topic = self.nats_service.nats_client.build_subject(callback_topic_base)

            # Store callback handler if provided
            self.nats_service._response_handlers[request_id] = callback

            # Subscribe to response topic - STORE SUBSCRIPTION FOR CLEANUP
            subscription = await nc.subscribe(
                callback_topic,
                cb=self._create_response_handler(request_id, user, lambda: subscription),
            )
            logger.info(f"Subscribed to response topic: {callback_topic}")

            if not user.access_token:
                raise ValueError("Access token is required")

            # Extract Auth0 subject to use as user_id
            try:
                import jwt
                decoded = jwt.decode(user.access_token, options={"verify_signature": False})
                auth0_subject = decoded.get('sub', '')
                logger.info(f"Using Auth0 subject as user_id: {auth0_subject}")
            except Exception as e:
                logger.error(f"Failed to extract Auth0 subject: {e}")
                auth0_subject = str(user.id)  # Fallback to integer ID as string

            # Create query request
            query_request = QueryRequest(
                request_id=request_id,
                sql_query=sql_query,
                user_id=auth0_subject,  # Send Auth0 subject as user_id
                organization=config.foundation_organization,
                callback_topic=callback_topic,
                access_token=user.access_token,
                user_email=user.email,  
            )

            # Publish query request
            request_data = query_request.model_dump_json()
            logger.info(f"Request payload: {request_data}")

            # Publish to request topic with prefix
            request_topic = self.nats_service.nats_client.build_subject("foundation.events.data_product.request.query")
            await nc.publish(request_topic, request_data.encode())

            logger.info(f"Published query request for task {request_id}:\n{sql_query}")

            return task

        except Exception as e:
            logger.error(f"Error executing NATS query: {e}")

            # Clean up subscription on error
            if subscription:
                try:
                    await subscription.unsubscribe()
                    logger.info(f"Unsubscribed from response topic for request {request_id}")
                except Exception as unsub_error:
                    logger.error(f"Failed to unsubscribe: {unsub_error}")

            # Clean up response handler on error
            if request_id and request_id in self.nats_service._response_handlers:
                del self.nats_service._response_handlers[request_id]

            # Update task status to failed if tasks service is available
            if self.nats_service.tasks_service and request_id:
                try:
                    await self.nats_service.tasks_service.update_task_status(
                        task_id=request_id,
                        user=user,
                        status=TaskStatus.FAILED,
                        error_message=str(e),
                    )
                except Exception as update_error:
                    logger.error(f"Failed to update task status: {update_error}")
            raise

    def _create_response_handler(self, request_id: str, user: AuthenticatedUser, get_subscription: Callable):
        """Create a response handler for a specific task"""

        async def response_handler(msg):
            try:
                # Parse response
                response_data = json.loads(msg.data.decode())

                # logger.info(f"Raw response for request {request_id}: {json.dumps(response_data, indent=2)}")

                response = QueryResponse(**response_data)

                logger.info(f"Received response for request {request_id}: {response.status}")
                if response.status == "error" and response.error_message:
                    logger.error(f"Query execution error for request {request_id}: {response.error_message}")

                # 1. Invoke the callback if any
                callback = self.nats_service._response_handlers.get(request_id)
                try:
                    if callback:
                        response.data = callback(response)
                except Exception as callback_error:
                    logger.error(
                        f"Error in user callback for request {request_id}: {callback_error}"
                    )
                finally:
                    # Clean up callback handler if it exists
                    if request_id in self.nats_service._response_handlers:
                        del self.nats_service._response_handlers[request_id]

                # 2. Store the result (none or not) in the task
                # Store result regardless of success/failure
                result_data = response.data if response.status == "success" else None
                success = await self.nats_service.tasks_service.store_task_result(
                    task_id=request_id, user=user, data=result_data
                )
                if not success:
                    logger.error(f"Failed to store result for request {request_id}")
                # 3. Update task status and return it
                if response.status == "success":
                    await self.nats_service.tasks_service.update_task_status(
                        task_id=request_id,
                        user=user,
                        status=TaskStatus.COMPLETED,
                    )
                else:
                    await self.nats_service.tasks_service.update_task_status(
                        task_id=request_id,
                        user=user,
                        status=TaskStatus.FAILED,
                        error_message=response.error_message,
                    )

            except Exception as e:
                logger.error(f"Error handling response for request {request_id}: {e}")

                # Store error result and update task status
                if self.nats_service.tasks_service:
                    try:
                        # Store error result (None data)
                        await self.nats_service.tasks_service.store_task_result(
                            task_id=request_id, user=user, data=None
                        )
                        # Update task status to failed
                        await self.nats_service.tasks_service.update_task_status(
                            task_id=request_id,
                            user=user,
                            status=TaskStatus.FAILED,
                            error_message=f"Error processing response: {e}",
                        )
                    except Exception as update_error:
                        logger.error(f"Failed to update task status: {update_error}")
            finally:
                # CRITICAL: Unsubscribe after processing response to prevent subscription leak
                try:
                    subscription = get_subscription()
                    if subscription:
                        await subscription.unsubscribe()
                        logger.info(f"Unsubscribed from response topic for request {request_id}")
                except Exception as unsub_error:
                    logger.error(f"Failed to unsubscribe in response handler: {unsub_error}")

        return response_handler
