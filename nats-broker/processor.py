"""
NATS Query Processor Service

This service listens for SQL query requests on NATS topics,
executes them using the Foundation service, and publishes results back.
"""

import asyncio
import json
import logging
from typing import Optional

from foundation_client import FoundationClient

import nats
from config import BrokerConfig
from models import QueryRequest, QueryResponse
from nats.aio.client import Client as NATS

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class NATSQueryProcessor:
    """NATS-based query processor that executes SQL queries using Foundation service"""

    def __init__(self, config: Optional[BrokerConfig] = None):
        self.config = config or BrokerConfig()
        self.nc: Optional[NATS] = None
        self._running = False
        self._shutdown_event = asyncio.Event()

    async def start(self) -> None:
        """Start the NATS query processor service"""
        try:
            logger.info("Starting NATS Query Processor...")
            logger.info(f"Configuration: {self.config}")

            # Connect to NATS with retry logic
            await self._connect_to_nats()
            logger.info("Connected to NATS server")

            # Subscribe to query requests
            if self.nc:
                await self.nc.subscribe("query.requests", cb=self._handle_query_request)
            logger.info("Subscribed to query.requests topic")

            self._running = True
            logger.info("NATS Query Processor started successfully")

            # Wait for shutdown signal
            await self._shutdown_event.wait()

        except Exception as e:
            logger.error(f"Error starting NATS Query Processor: {e}")
            raise
        finally:
            await self._cleanup()

    async def stop(self) -> None:
        """Stop the NATS query processor service"""
        logger.info("Stopping NATS Query Processor...")
        self._running = False
        self._shutdown_event.set()

    async def _connect_to_nats(self, max_retries: int = 5) -> None:
        """Connect to NATS with retry logic"""
        for attempt in range(max_retries):
            try:
                self.nc = await nats.connect(self.config.nats_url)
                return
            except Exception as e:
                if attempt == max_retries - 1:
                    raise
                logger.warning(f"NATS connection attempt {attempt + 1} failed: {e}")
                await asyncio.sleep(2**attempt)  # Exponential backoff

    async def _cleanup(self) -> None:
        """Clean up resources"""
        try:
            if self.nc and not self.nc.is_closed:
                await self.nc.close()
                logger.info("Disconnected from NATS server")
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")

    async def _handle_query_request(self, msg) -> None:
        """Handle incoming query requests"""
        request = None
        try:
            # Parse the request
            request_data = json.loads(msg.data.decode())
            request = QueryRequest(**request_data)

            logger.info(f"Received query request for task {request.task_id}")
            logger.debug(f"SQL Query: {request.sql_query}")

            # Log if this appears to be a quality score query
            if (
                "_validations" in request.sql_query
                and "success_percent" in request.sql_query
            ):
                logger.info(
                    f"Processing quality score query for task {request.task_id}"
                )

            # Validate request
            if not request.access_token:
                raise ValueError("Access token is required")

            # Execute the query
            response = await self._execute_query(request)

        except Exception as e:
            logger.error(f"Error handling query request: {e}")
            response = self._create_error_response(request, str(e))

        # Publish the response
        await self._publish_response(response)

    async def _execute_query(self, request: QueryRequest) -> QueryResponse:
        """Execute the query using Foundation service"""
        try:
            logger.info("Executing query using Foundation service...")
            # Create Foundation client
            async with FoundationClient(
                self.config.foundation_url
            ) as foundation_client:
                result = await foundation_client.execute_query(
                    request.sql_query, request.access_token
                )

            logger.info(f"Query executed successfully for task {request.task_id}")
            return QueryResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="success",
                data=result,
                error_message=None,
            )

        except Exception as query_error:
            logger.error(
                f"Error executing query for task {request.task_id}: {query_error}"
            )
            return QueryResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=str(query_error),
            )

    def _create_error_response(
        self, request: Optional[QueryRequest], error_message: str
    ) -> QueryResponse:
        """Create an error response"""
        if request:
            return QueryResponse(
                task_id=request.task_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=f"Internal error: {error_message}",
            )
        else:
            # Fallback for unparseable requests
            return QueryResponse(
                task_id="unknown",
                user_id=0,
                status="error",
                data=None,
                error_message=f"Failed to parse request: {error_message}",
            )

    async def _publish_response(self, response: QueryResponse) -> None:
        """Publish the response to the callback topic"""
        try:
            response_data = response.model_dump_json()
            if self.nc and response.task_id != "unknown":
                await self.nc.publish(
                    f"query.responses.{response.task_id}", response_data.encode()
                )
                logger.info(f"Published response for task {response.task_id}")
        except Exception as e:
            logger.error(f"Failed to publish response for task {response.task_id}: {e}")


async def main():
    """Main entry point for the NATS Query Processor"""
    processor = NATSQueryProcessor()

    try:
        await processor.start()
    except KeyboardInterrupt:
        logger.info("Received interrupt signal")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
    finally:
        await processor.stop()


if __name__ == "__main__":
    asyncio.run(main())
