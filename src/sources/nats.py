# NATS client for query execution
import asyncio
import json
import logging
import os
import uuid
from typing import Any, Callable, Dict, Optional

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

import nats
from nats.aio.client import Client as NATS
from nats.js.api import RetentionPolicy, StreamConfig
from nats.js.client import JetStreamContext
from src.models.sql_task_registry import TaskId, TaskResponse, TaskStatus
from src.models.sql_users import AuthenticatedUser
from src.services.service_tasks import TasksService

# Set up logger
logger = logging.getLogger(__name__)


class QueryRequest(BaseModel):
    """Request model for SQL query execution via NATS"""

    task_id: str
    user_id: int
    sql_query: str
    organization_id: str = "root"  # Default organization
    callback_topic: str  # Topic to send response to
    access_token: str  # Access token for Foundation API authentication


class QueryResponse(BaseModel):
    """Response model for SQL query execution via NATS"""

    task_id: str
    user_id: int
    status: str  # "success" or "error"
    data: Optional[Any] = None
    error_message: Optional[str] = None


class ProductsRequest(BaseModel):
    """Request model for products retrieval via NATS"""

    task_id: str
    user_id: int
    organization_id: str = "root"  # Default organization
    callback_topic: str  # Topic to send response to
    access_token: str  # Access token for Foundation API authentication


class ProductsResponse(BaseModel):
    """Response model for products retrieval via NATS"""

    task_id: str
    user_id: int
    status: str  # "success" or "error"
    data: Optional[Any] = None
    error_message: Optional[str] = None


class NATSClient:
    """NATS client configuration and connection management"""

    def __init__(self, server_url: Optional[str] = None):
        self.server_url = server_url or os.getenv(
            "NATS_SERVER_URL", "nats://localhost:4222"
        )
        self.nc: Optional[NATS] = None
        self.js: Optional[JetStreamContext] = None
        self._connected = False

    async def connect(self) -> None:
        """Connect to NATS server"""
        try:
            if self._connected:
                return

            if self.server_url:
                self.nc = await nats.connect(self.server_url)
            if self.nc:
                self.js = self.nc.jetstream()

            # Create stream for query requests if it doesn't exist
            await self._ensure_stream_exists()

            self._connected = True
            logger.info(f"Connected to NATS server at {self.server_url}")

        except Exception as e:
            logger.error(f"Failed to connect to NATS server: {e}")
            raise

    async def _ensure_stream_exists(self) -> None:
        """Ensure the query stream exists"""
        try:
            stream_config = StreamConfig(
                name="QUERY_STREAM",
                subjects=["query.requests", "query.responses"],
                retention=RetentionPolicy.LIMITS,
                max_age=3600,  # 1 hour
                max_msgs=10000,
                max_bytes=100 * 1024 * 1024,  # 100MB
            )
            if self.js:
                await self.js.add_stream(stream_config)
            logger.info("Query stream ensured to exist")
        except Exception as e:
            logger.warning(f"Could not ensure stream exists: {e}")

    async def disconnect(self) -> None:
        """Disconnect from NATS server"""
        if self.nc and not self.nc.is_closed:
            await self.nc.close()
            self._connected = False
            logger.info("Disconnected from NATS server")

    def _ensure_connected(self) -> NATS:
        """Ensure NATS client is connected and return it"""
        if not self._connected or not self.nc:
            raise ConnectionError("NATS client is not connected")
        return self.nc


class NATSService:
    """Service for interacting with NATS for query execution"""

    def __init__(self, nats_client: NATSClient, session: Optional[AsyncSession] = None):
        self.nats_client = nats_client
        self.session = session
        self.tasks_service = TasksService(session) if session else None
        self._response_handlers: Dict[str, Callable] = {}

    async def get_quality_score(
        self,
        user: AuthenticatedUser,
        catalog: str,
        db_schema: str,
        table_name: str,
        quality_table_suffix: str = "_validations",
    ) -> float:
        """Get the quality score for a table via NATS"""
        try:
            # Build the quality query - only use the latest regardless of date
            quality_table = f"_{table_name}{quality_table_suffix}"
            query = f"""
            SELECT CAST(success_percent AS DOUBLE) as quality_score
            FROM {catalog}.{db_schema}.{quality_table}
            WHERE created_at = (
                SELECT MAX(created_at)
                FROM {catalog}.{db_schema}.{quality_table}
            )
            """

            # Create a callback to parse the quality score from the response
            def parse_quality_score_callback(response: QueryResponse) -> float:
                """Parse the query response and extract the quality score"""
                logger.info(
                    f"Received quality score response for {table_name}: "
                    f"{response.status}"
                )
                logger.info(f"Response data: {response.data}")

                if response.status != "success":
                    raise ValueError(
                        f"Quality score query failed for {table_name}: "
                        f"{response.error_message}"
                    )

                if not response.data:
                    raise ValueError(f"No quality score data returned for {table_name}")

                # Extract the quality score from the query result
                if not isinstance(response.data, list) or len(response.data) == 0:
                    raise ValueError(
                        f"Invalid quality score data format for {table_name}: "
                        f"{response.data}"
                    )

                first_row = response.data[0]
                if not isinstance(first_row, dict) or "quality_score" not in first_row:
                    raise ValueError(
                        f"Quality score not found in result for {table_name}: "
                        f"{first_row}"
                    )

                quality_score = first_row["quality_score"]
                if quality_score is None:
                    raise ValueError(f"Quality score is None for {table_name}")

                logger.info(
                    f"Successfully parsed quality score {quality_score} "
                    f"for {table_name}"
                )
                return float(quality_score)

            # Execute the query task and wait for completion
            task_response = await self.execute_query_task(
                user, query, parse_quality_score_callback
            )

            # For now, we need to poll for the result since this is async
            # In a real implementation, you might want to implement a
            # synchronous wait mechanism
            if not self.tasks_service:
                raise ValueError("Tasks service not available for quality score query")

            max_wait_time = 30  # 30 seconds timeout
            poll_interval = 1  # 1 second polling interval

            for _ in range(max_wait_time):
                result = await self.tasks_service.get_task_result(
                    user, task_response.task_id
                )
                if result and hasattr(result, "data") and result.data is not None:
                    # The callback should have already parsed the data into a float
                    return result.data
                await asyncio.sleep(poll_interval)

            raise TimeoutError(f"Quality score query timed out for {table_name}")
        except Exception as e:
            logger.error(f"Error getting quality score for {table_name}: {e}")
            raise

    async def execute_query_task(
        self,
        user: AuthenticatedUser,
        sql_query: str,
        callback: Callable[[QueryResponse], Any],
    ) -> TaskResponse:
        """Execute SQL query asynchronously via NATS and return task ID"""
        try:
            # Generate task ID
            task_id = str(uuid.uuid4())

            # Create task in registry if tasks service is available
            if self.tasks_service:
                cache_key = f"nats_query_{task_id}"
                task = await self.tasks_service.create_task(
                    task_id=task_id, user=user, cache_key=cache_key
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

            # Ensure NATS client is connected
            await self.nats_client.connect()
            nc = self.nats_client._ensure_connected()

            # Create callback topic for this specific task
            callback_topic = f"query.responses.{task_id}"

            # Store callback handler if provided
            self._response_handlers[task_id] = callback

            # Subscribe to response topic
            await nc.subscribe(
                callback_topic,
                cb=self._create_response_handler(task_id, user),
            )
            logger.info(f"Subscribed to response topic: {callback_topic}")

            if not user.access_token:
                raise ValueError("Access token is required")

            # Create callback topic for this specific task
            # Create query request
            query_request = QueryRequest(
                task_id=task_id,
                user_id=user.id,
                sql_query=sql_query,
                organization_id="root",  # TODO: use user.organization_id
                callback_topic=callback_topic,
                access_token=user.access_token,
            )

            # Publish query request
            request_data = query_request.model_dump_json()
            await nc.publish("query.requests", request_data.encode())

            logger.info(f"Published query request for task {task_id}: {sql_query}")

            return task

        except Exception as e:
            logger.error(f"Error executing NATS query: {e}")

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

    def _create_response_handler(self, task_id: str, user: AuthenticatedUser):
        """Create a response handler for a specific task"""

        async def response_handler(msg):
            try:
                # Parse response
                response_data = json.loads(msg.data.decode())
                response = QueryResponse(**response_data)

                logger.info(f"Received response for task {task_id}: {response.status}")

                # 1. Invoke the callback if any
                callback = self._response_handlers[task_id]
                try:
                    if callback:
                        response.data = callback(response)
                except Exception as callback_error:
                    logger.error(
                        f"Error in user callback for task {task_id}: {callback_error}"
                    )
                finally:
                    # Clean up callback handler
                    del self._response_handlers[task_id]

                # 2. Store the result (none or not) in the task
                # Store result regardless of success/failure
                result_data = response.data if response.status == "success" else None
                success = await self.tasks_service.store_task_result(
                    task_id=task_id, user=user, data=result_data
                )
                if not success:
                    logger.error(f"Failed to store result for task {task_id}")
                # 3. Update task status and return it
                if response.status == "success":
                    await self.tasks_service.update_task_status(
                        task_id=task_id,
                        user=user,
                        status=TaskStatus.COMPLETED,
                    )
                else:
                    await self.tasks_service.update_task_status(
                        task_id=task_id,
                        user=user,
                        status=TaskStatus.FAILED,
                        error_message=response.error_message,
                    )

            except Exception as e:
                logger.error(f"Error handling response for task {task_id}: {e}")

                # Store error result and update task status
                if self.tasks_service:
                    try:
                        # Store error result (None data)
                        await self.tasks_service.store_task_result(
                            task_id=task_id, user=user, data=None
                        )
                        # Update task status to failed
                        await self.tasks_service.update_task_status(
                            task_id=task_id,
                            user=user,
                            status=TaskStatus.FAILED,
                            error_message=f"Error processing response: {e}",
                        )
                    except Exception as update_error:
                        logger.error(f"Failed to update task status: {update_error}")

        return response_handler

    async def get_query_result(
        self, user: AuthenticatedUser, task_id: TaskId
    ) -> Dict[str, Any]:
        """Get result for a completed query task"""
        try:
            if not self.tasks_service:
                return {"status": "error", "message": "Tasks service not available"}

            result = await self.tasks_service.get_task_result(
                user=user, task_id=task_id
            )
            if not result:
                return {"status": "not_found", "message": f"Task {task_id} not found"}

            return result

        except Exception as e:
            logger.error(f"Error getting query result for task {task_id}: {e}")
            return {"status": "error", "message": str(e)}

    async def cleanup(self) -> None:
        """Clean up resources"""
        try:
            # Clear response handlers
            self._response_handlers.clear()

            # Disconnect from NATS
            await self.nats_client.disconnect()

            logger.info("NATS service cleanup completed")

        except Exception as e:
            logger.error(f"Error during NATS service cleanup: {e}")


# Factory function for creating NATS service
def create_nats_service(session: Optional[AsyncSession] = None) -> NATSService:
    """Create a NATS service instance"""
    nats_client = NATSClient()
    return NATSService(nats_client, session)
