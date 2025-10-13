"""
NATS Client for Connection Management

This module provides the NATS client configuration and connection management.
"""

import logging
from typing import Optional

import nats
from nats.aio.client import Client as NATS
from nats.js.api import RetentionPolicy, StreamConfig
from nats.js.client import JetStreamContext
from src.config import config

# Set up logger
logger = logging.getLogger(__name__)

# Global singleton instance
_nats_client_instance: Optional["NATSClient"] = None


class NATSClient:
    """NATS client configuration and connection management"""

    def __init__(self, server_url: Optional[str] = None):
        self.nc: Optional[NATS] = None
        self.js: Optional[JetStreamContext] = None
        self._connected = False
        # TODO: this is wrong, use contructor
        self.server_url = config.nats_server_url
        if self.server_url is None:
            raise ValueError("NATS_SERVER_URL is not set")

        # Get subject prefix from environment (e.g., "dev", "demo", "prod")
        self.subject_prefix = config.nats_subject_prefix

    def build_subject(self, subject: str) -> str:
        """Build subject with prefix if configured"""
        if self.subject_prefix:
            return f"{self.subject_prefix}.{subject}"
        return subject

    async def connect(self) -> None:
        """Connect to NATS server"""
        try:
            if self._connected:
                logger.debug(f"NATS client already connected to {self.server_url}")
                return

            logger.info(f"Attempting to connect to NATS server at {self.server_url}")
            if self.server_url:
                self.nc = await nats.connect(self.server_url)
                logger.info(f"Successfully connected to NATS server")

            if self.nc:
                self.js = self.nc.jetstream()
                logger.debug(f"JetStream context created")

            # Create stream for query requests if it doesn't exist
            await self._ensure_stream_exists()

            self._connected = True
            logger.info(
                f"NATS client fully initialized and connected to {self.server_url}"
            )

        except Exception as e:
            logger.error(f"Failed to connect to NATS server {self.server_url}: {e}")
            raise

    async def _ensure_stream_exists(self) -> None:
        """Ensure the stream exists"""
        try:
            stream_name = config.nats_stream_name

            # Check if stream already exists
            if self.js:
                try:
                    stream_info = await self.js.stream_info(stream_name)
                    logger.info(
                        f"Stream '{stream_name}' already exists with subjects: {stream_info.config.subjects}"
                    )
                    return
                except Exception:
                    # Stream doesn't exist, create it
                    pass

            # Only create stream if it doesn't exist and we're in local development
            if stream_name == "QUERY_STREAM":
                logger.debug(f"Creating {stream_name} with required subjects")
                stream_config = StreamConfig(
                    name=stream_name,
                    subjects=[
                        "foundation.events.data_product.request.list",
                        "foundation.events.data_product.response.list",
                        "foundation.events.data_product.request.schema",
                        "foundation.events.data_product.response.schema",
                        "foundation.events.data_product.request.quality",
                        "foundation.events.data_product.response.quality",
                        "foundation.events.data_product.request.query",
                        "foundation.events.data_product.response.query",
                        "foundation.events.data_product.request.profiling",
                        "foundation.events.data_product.response.profiling",
                        "foundation.events.data_product.request.validations",
                        "foundation.events.data_product.response.validations",
                    ],
                    retention=RetentionPolicy.LIMITS,
                    max_age=3600,  # 1 hour
                    max_msgs=10000,
                    max_bytes=100 * 1024 * 1024,  # 100MB
                )
                if self.js:
                    await self.js.add_stream(stream_config)
                logger.info(f"Stream '{stream_name}' created successfully")
            else:
                logger.info(
                    f"Using existing stream '{stream_name}' (managed externally)"
                )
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


def get_nats_client() -> NATSClient:
    """Get or create the singleton NATS client instance"""
    global _nats_client_instance
    if _nats_client_instance is None:
        _nats_client_instance = NATSClient()
    return _nats_client_instance
