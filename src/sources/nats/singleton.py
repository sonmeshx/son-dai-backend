"""
NATS Client Singleton

Ensures only one NATS client connection is used across the application.
"""

import logging
from typing import Optional

from .client import NATSClient

logger = logging.getLogger(__name__)

_nats_client_instance: Optional[NATSClient] = None


async def get_nats_client() -> NATSClient:
    """Get or create the singleton NATS client instance with auto-reconnect"""
    global _nats_client_instance

    if _nats_client_instance is None:
        logger.info("Creating new NATS client singleton instance")
        _nats_client_instance = NATSClient()
        await _nats_client_instance.connect()
    elif not _nats_client_instance._connected or _nats_client_instance.nc is None or _nats_client_instance.nc.is_closed:
        # Connection was closed, attempt to reconnect
        logger.warning("NATS connection closed, attempting to reconnect...")
        try:
            await _nats_client_instance.connect()
        except Exception as e:
            logger.error(f"Failed to reconnect NATS: {e}, creating fresh instance")
            # Create fresh instance
            _nats_client_instance = NATSClient()
            await _nats_client_instance.connect()

    return _nats_client_instance


async def close_nats_client() -> None:
    """Close the NATS client connection"""
    global _nats_client_instance

    if _nats_client_instance and _nats_client_instance.nc:
        logger.info("Closing NATS client connection")
        await _nats_client_instance.nc.close()
        _nats_client_instance = None
