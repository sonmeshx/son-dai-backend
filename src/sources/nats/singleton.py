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
    """Get or create the singleton NATS client instance with auto-reconnect

    This function ensures only one NATS client exists. The NATS client itself
    handles reconnection automatically via connection callbacks, so we don't
    need to manually reconnect here.
    """
    global _nats_client_instance

    if _nats_client_instance is None:
        logger.info("Creating new NATS client singleton instance")
        _nats_client_instance = NATSClient()
        await _nats_client_instance.connect()
    elif not _nats_client_instance.is_connected():
        # Only reconnect if connection is completely dead
        # (NATS client handles transient disconnections automatically)
        logger.warning("NATS connection is not healthy, attempting reconnect...")
        try:
            await _nats_client_instance.connect()
        except Exception as e:
            logger.error(f"Failed to reconnect NATS: {e}, creating fresh instance")
            # Create fresh instance as last resort
            _nats_client_instance = NATSClient()
            await _nats_client_instance.connect()

    return _nats_client_instance


async def close_nats_client() -> None:
    """Gracefully close the NATS client connection"""
    global _nats_client_instance

    if _nats_client_instance:
        logger.info("Closing NATS client connection")
        await _nats_client_instance.disconnect()
        _nats_client_instance = None
