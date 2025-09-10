"""
NATS Broker Client

This module provides a client interface for the NATS broker system.
It allows easy instantiation and management of the NATS query processor.
"""

import asyncio
import logging
import os
from typing import Optional

from .processor import NATSQueryProcessor

logger = logging.getLogger(__name__)


class NATSBrokerClient:
    """Client for managing NATS broker connections and query processing"""

    def __init__(
        self,
        nats_url: Optional[str] = None,
        foundation_url: Optional[str] = None,
        auto_start: bool = False,
    ):
        """
        Initialize the NATS broker client

        Args:
            nats_url: NATS server URL (defaults to env var or localhost)
            foundation_url: Foundation service URL (defaults to env var or dev)
            auto_start: Whether to automatically start the processor
        """
        self.nats_url = nats_url or os.getenv(
            "NATS_SERVER_URL", "nats://localhost:4222"
        )
        self.foundation_url = foundation_url or os.getenv(
            "FOUNDATION_SERVER_URL", "https://dev.meshx.dev"
        )
        self.auto_start = auto_start
        self.processor: Optional[NATSQueryProcessor] = None
        self._running = False

    async def start(self) -> None:
        """Start the NATS broker client"""
        if self._running:
            logger.warning("NATS broker client is already running")
            return

        try:
            logger.info("Starting NATS broker client...")
            logger.info(f"NATS URL: {self.nats_url}")
            logger.info(f"Foundation URL: {self.foundation_url}")

            # Create and start the processor
            self.processor = NATSQueryProcessor(
                nats_url=self.nats_url, foundation_url=self.foundation_url
            )
            self._running = True

            # Start the processor in a background task
            asyncio.create_task(self.processor.start())

            logger.info("NATS broker client started successfully")

        except Exception as e:
            logger.error(f"Error starting NATS broker client: {e}")
            self._running = False
            raise

    async def stop(self) -> None:
        """Stop the NATS broker client"""
        if not self._running:
            logger.warning("NATS broker client is not running")
            return

        try:
            logger.info("Stopping NATS broker client...")

            if self.processor:
                await self.processor.stop()
                self.processor = None

            self._running = False
            logger.info("NATS broker client stopped successfully")

        except Exception as e:
            logger.error(f"Error stopping NATS broker client: {e}")
            raise

    @property
    def is_running(self) -> bool:
        """Check if the client is running"""
        return self._running

    async def health_check(self) -> bool:
        """Perform a health check on the NATS broker"""
        try:
            if not self.processor or not self._running:
                return False

            # Check if NATS connection is still active
            if self.processor.nc and not self.processor.nc.is_closed:
                return True
            else:
                return False

        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False


# Factory function for easy client creation
def create_nats_broker_client(
    nats_url: Optional[str] = None,
    foundation_url: Optional[str] = None,
    auto_start: bool = False,
) -> NATSBrokerClient:
    """
    Create a NATS broker client instance

    Args:
        nats_url: NATS server URL
        foundation_url: Foundation service URL
        auto_start: Whether to automatically start the processor

    Returns:
        NATSBrokerClient instance
    """
    return NATSBrokerClient(
        nats_url=nats_url, foundation_url=foundation_url, auto_start=auto_start
    )


# Convenience function for running the broker as a service
async def run_broker_service(
    nats_url: Optional[str] = None,
    foundation_url: Optional[str] = None,
) -> None:
    """
    Run the NATS broker as a service (blocking)

    Args:
        nats_url: NATS server URL
        foundation_url: Foundation service URL
    """
    client = create_nats_broker_client(nats_url=nats_url, foundation_url=foundation_url)

    try:
        await client.start()
        logger.info("NATS broker service is running. Press Ctrl+C to stop.")

        # Keep the service running
        while client.is_running:
            await asyncio.sleep(1)

    except KeyboardInterrupt:
        logger.info("Received interrupt signal")
    except Exception as e:
        logger.error(f"Fatal error in broker service: {e}")
    finally:
        await client.stop()


if __name__ == "__main__":
    # Run as a service when executed directly
    asyncio.run(run_broker_service())
