"""
Query Handler for NATS SQL Query Processing

This module handles SQL query requests via NATS.
"""

import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from nats.aio.client import Client as NATS

# Add parent directory to path to import nats_models
parent_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(parent_dir))
from nats_models import QueryRequest, QueryResponse

from .base_handler import BaseHandler

logger = logging.getLogger(__name__)


class QueryHandler(BaseHandler[QueryRequest, QueryResponse]):
    """Handler for SQL query requests"""

    def __init__(self, config, nats_client: NATS):
        super().__init__(config)
        self.nc = nats_client

    async def handle_request(self, msg) -> None:
        """Handle incoming query requests"""
        await self._handle_request_template(msg)

    def parse_request(self, request_data: Dict[str, Any]) -> QueryRequest:
        """Parse request data into QueryRequest object"""
        return QueryRequest(**request_data)

    async def execute_request(self, request: QueryRequest) -> QueryResponse:
        """Execute the SQL query using Foundation service"""
        try:
            logger.info("Executing query using Foundation service...")
            logger.debug(f"SQL Query: {request.sql_query}")

            # Log if this appears to be a quality score query
            if (
                "_validations" in request.sql_query
                and "success_percent" in request.sql_query
            ):
                logger.info(
                    f"Processing quality score query for request {request.request_id}"
                )

            # Create Foundation client
            async with self.get_foundation_client() as foundation_client:
                result = await foundation_client.execute_query(
                    request.sql_query, request.access_token
                )

            logger.info(f"Query executed successfully for request {request.request_id}")
            return QueryResponse(
                request_id=request.request_id,
                user_id=request.user_id,
                status="success",
                data=result,
                error_message=None,
            )

        except Exception as query_error:
            logger.error(
                f"Error executing query for request {request.request_id}: {query_error}"
            )
            return QueryResponse(
                request_id=request.request_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=str(query_error),
            )

    def create_error_response(
        self, request: Optional[QueryRequest], error_message: str
    ) -> QueryResponse:
        """Create an error response for query requests"""
        if request:
            return QueryResponse(
                request_id=request.request_id,
                user_id=request.user_id,
                status="error",
                data=None,
                error_message=f"Internal error: {error_message}",
            )
        else:
            # Fallback for unparseable requests
            return QueryResponse(
                request_id="unknown",
                user_id=0,
                status="error",
                data=None,
                error_message=f"Failed to parse request: {error_message}",
            )

    async def publish_response(self, response: QueryResponse) -> None:
        """Publish the query response to the callback topic"""
        try:
            response_data = response.model_dump_json()
            if self.nc and response.request_id != "unknown":
                await self.nc.publish(
                    f"query.responses.{response.request_id}", response_data.encode()
                )
                logger.info(f"Published response for request {response.request_id}")
        except Exception as e:
            logger.error(f"Failed to publish response for request {response.request_id}: {e}")
