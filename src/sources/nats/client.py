"""
NATS Client for Connection Management

This module provides the NATS client configuration and connection management.
"""

import asyncio
import logging
from typing import Optional

import nats
from nats.aio.client import Client as NATS
from nats.errors import TimeoutError as NATSTimeoutError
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
        self._js: Optional[JetStreamContext] = None  # Cached JetStream context
        self._connected = False
        self._connecting_lock = asyncio.Lock()  # Prevent concurrent connection attempts
        self._stream_checked = False  # Cache stream existence check

        # Use constructor parameter or config
        self.server_url = server_url or config.nats_url
        if self.server_url is None:
            raise ValueError("NATS_URL is not set")

        # Get subject prefix from environment (e.g., "dev", "demo", "prod")
        self.subject_prefix = config.nats_subject_prefix

        if config.nats_nkeys_enabled:
            if not config.nats_nkeys_secret:
                raise ValueError("NATS_NKEYS_SECRET is not set")
            self.nkeys_seed_str = config.nats_nkeys_secret
        else:
            self.nkeys_seed_str = None

    def build_subject(self, subject: str) -> str:
        """Build subject with prefix if configured"""
        if self.subject_prefix:
            return f"{self.subject_prefix}.{subject}"
        return subject

    async def _error_callback(self, error: Exception) -> None:
        """Callback for NATS errors"""
        logger.error(f"[NATS-CLIENT] ERROR callback triggered: {error}")

    async def _disconnected_callback(self) -> None:
        """Callback when disconnected from NATS"""
        logger.warning(f"[NATS-CLIENT] DISCONNECTED from NATS server {self.server_url}")
        self._connected = False

    async def _reconnected_callback(self) -> None:
        """Callback when reconnected to NATS"""
        logger.info(f"[NATS-CLIENT] RECONNECTED to NATS server {self.server_url}")
        self._connected = True

    async def _closed_callback(self) -> None:
        """Callback when connection is closed"""
        logger.info(f"[NATS-CLIENT] CONNECTION CLOSED to NATS server {self.server_url}")
        self._connected = False
        self._js = None  # Clear cached JetStream context

    async def connect(self) -> None:
        """Connect to NATS server with best practices"""
        # Fast path: already connected - no lock needed
        if self._connected and self.nc and not self.nc.is_closed:
            return

        async with self._connecting_lock:  # Prevent concurrent connection attempts
            try:
                # Double-check after acquiring lock (another task may have connected)
                if self._connected and self.nc and not self.nc.is_closed:
                    logger.debug(f"[NATS-CLIENT] Already connected to {self.server_url}")
                    return

                logger.info(f"[NATS-CLIENT] Attempting to connect to NATS server at {self.server_url} with prefix={self.subject_prefix}")

                # Connect with proper options for reconnection and timeouts
                self.nc = await nats.connect(
                    servers=[self.server_url],
                    name="dai-backend",

                    nkeys_seed_str=self.nkeys_seed_str,

                    # Reconnection settings - let NATS handle reconnection automatically
                    allow_reconnect=True,
                    max_reconnect_attempts=-1,  # Infinite retries
                    reconnect_time_wait=2,  # 2 seconds between reconnect attempts

                    # Timeouts
                    connect_timeout=10,  # 10 seconds to establish connection
                    drain_timeout=30,  # 30 seconds to drain on shutdown
                    ping_interval=20,  # Send ping every 20 seconds
                    max_outstanding_pings=3,  # Allow 3 pings without response

                    # Callbacks for connection lifecycle
                    error_cb=self._error_callback,
                    disconnected_cb=self._disconnected_callback,
                    reconnected_cb=self._reconnected_callback,
                    closed_cb=self._closed_callback,
                )

                logger.info(f"[NATS-CLIENT] Successfully connected to NATS server at {self.server_url}")
                self._connected = True

                # Note: JetStream context will be created lazily on first use
                # This avoids creating it unnecessarily and allows reuse

                # Create stream for query requests if it doesn't exist (only once)
                if not self._stream_checked:
                    await self._ensure_stream_exists()
                    self._stream_checked = True

                logger.info(
                    f"[NATS-CLIENT] Fully initialized and connected to {self.server_url}, subject_prefix={self.subject_prefix}"
                )

            except Exception as e:
                logger.error(f"[NATS-CLIENT] FAILED to connect to NATS server {self.server_url}: {e}")
                self._connected = False
                raise

    async def _ensure_stream_exists(self) -> None:
        """Ensure the stream exists (called only once on first connection)"""
        if not config.nats_auto_create_stream:
            return
        try:
            stream_name = config.nats_stream_name
            js = await self.get_jetstream()

            # Check if stream already exists
            try:
                stream_info = await js.stream_info(stream_name)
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
                        "foundation.events.data_product.request.metadata",
                        "foundation.events.data_product.response.metadata",
                    ],
                    retention=RetentionPolicy.LIMITS,
                    max_age=3600,  # 1 hour
                    max_msgs=10000,
                    max_bytes=100 * 1024 * 1024,  # 100MB
                )
                await js.add_stream(stream_config)
                logger.info(f"Stream '{stream_name}' created successfully")
            else:
                logger.info(
                    f"Using existing stream '{stream_name}' (managed externally)"
                )
        except Exception as e:
            logger.warning(f"Could not ensure stream exists: {e}")

    async def get_jetstream(self) -> JetStreamContext:
        """Get or create cached JetStream context (PERFORMANCE CRITICAL)"""
        if not self.nc or self.nc.is_closed:
            raise ConnectionError("NATS client is not connected")

        # Return cached JetStream context if available
        if self._js is not None:
            return self._js

        # Create and cache JetStream context
        self._js = self.nc.jetstream()
        logger.debug("Created new JetStream context (will be reused)")
        return self._js

    async def disconnect(self) -> None:
        """Gracefully disconnect from NATS server"""
        if self.nc and not self.nc.is_closed:
            try:
                # Drain is preferred over close - ensures messages are flushed
                await self.nc.drain()
                logger.info("Drained and disconnected from NATS server")
            except Exception as e:
                logger.warning(f"Error during drain, forcing close: {e}")
                await self.nc.close()
            finally:
                self._connected = False
                self._js = None

    def is_connected(self) -> bool:
        """Check if NATS client is connected"""
        connected = self._connected and self.nc is not None and not self.nc.is_closed
        logger.debug(f"[NATS-CLIENT] is_connected check: _connected={self._connected}, nc_exists={self.nc is not None}, nc_not_closed={self.nc is not None and not self.nc.is_closed}, result={connected}")
        return connected

    def get_connection(self) -> NATS:
        """Get the NATS connection (raises if not connected)"""
        if not self.is_connected() or not self.nc:
            logger.error(f"[NATS-CLIENT] get_connection FAILED: _connected={self._connected}, nc={self.nc}, is_closed={self.nc.is_closed if self.nc else 'N/A'}")
            raise ConnectionError(
                "NATS client is not connected. Call connect() first or wait for auto-reconnect."
            )
        logger.debug(f"[NATS-CLIENT] get_connection SUCCESS: returning active connection to {self.server_url}")
        return self.nc


def get_nats_client() -> NATSClient:
    """Get or create the singleton NATS client instance"""
    global _nats_client_instance
    if _nats_client_instance is None:
        _nats_client_instance = NATSClient()
    return _nats_client_instance
