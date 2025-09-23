"""
Base Handler for NATS Request Processing

This module provides the base class for all NATS request handlers.
"""

import json
import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, Generic, Optional, TypeVar

from foundation_client import FoundationClient

from config import BrokerConfig

# Type variables for request and response types
RequestType = TypeVar("RequestType")
ResponseType = TypeVar("ResponseType")

logger = logging.getLogger(__name__)


class BaseHandler(ABC, Generic[RequestType, ResponseType]):
    """Base class for NATS request handlers"""

    def __init__(self, config: BrokerConfig):
        self.config = config

    @abstractmethod
    async def handle_request(self, msg) -> None:
        """Handle incoming NATS message"""
        pass

    @abstractmethod
    def parse_request(self, request_data: Dict[str, Any]) -> RequestType:
        """Parse request data into typed request object"""
        pass

    @abstractmethod
    async def execute_request(self, request: RequestType) -> ResponseType:
        """Execute the business logic for the request"""
        pass

    @abstractmethod
    def create_error_response(
        self, request: Optional[RequestType], error_message: str
    ) -> ResponseType:
        """Create an error response"""
        pass

    @abstractmethod
    async def publish_response(self, response: ResponseType) -> None:
        """Publish the response back to NATS"""
        pass

    async def _handle_request_template(self, msg) -> None:
        """Template method for handling requests"""
        request = None
        try:
            # Parse the request
            request_data = json.loads(msg.data.decode())
            request = self.parse_request(request_data)

            logger.info(
                f"Received {self.__class__.__name__} request for request {request.request_id}"
            )

            # Validate request
            if not request.access_token:
                raise ValueError("Access token is required")

            # Execute the request
            response = await self.execute_request(request)

        except Exception as e:
            logger.error(f"Error handling {self.__class__.__name__} request: {e}")
            response = self.create_error_response(request, str(e))

        # Publish the response
        await self.publish_response(response)

    def get_foundation_client(self) -> FoundationClient:
        """Get a Foundation client instance"""
        return FoundationClient(self.config.foundation_url)
