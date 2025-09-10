"""
NATS Query Processor Service

This service listens for SQL query requests on NATS topics,
executes them using the Foundation service, and publishes results back.
"""

import asyncio
import logging
from typing import Optional

from handlers import ProductMetadataHandler, ProductsHandler, QueryHandler

import nats
from config import BrokerConfig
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

        # Initialize handlers (will be set after NATS connection)
        self.query_handler: Optional[QueryHandler] = None
        self.products_handler: Optional[ProductsHandler] = None
        self.product_metadata_handler: Optional[ProductMetadataHandler] = None

    async def start(self) -> None:
        """Start the NATS query processor service"""
        try:
            logger.info("Starting NATS Query Processor...")
            logger.info(f"Configuration: {self.config}")

            # Connect to NATS with retry logic
            await self._connect_to_nats()
            logger.info("Connected to NATS server")

            # Initialize handlers with NATS client
            self._initialize_handlers()

            # Subscribe to requests
            await self._setup_subscriptions()
            logger.info(
                "Subscribed to query.requests, products.requests, and product_metadata.requests topics"
            )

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

    def _initialize_handlers(self) -> None:
        """Initialize request handlers"""
        if not self.nc:
            raise RuntimeError("NATS client not connected")

        self.query_handler = QueryHandler(self.config, self.nc)
        self.products_handler = ProductsHandler(self.config, self.nc)
        self.product_metadata_handler = ProductMetadataHandler(self.config, self.nc)
        logger.info("Initialized request handlers")

    async def _setup_subscriptions(self) -> None:
        """Set up NATS subscriptions for different request types"""
        if not self.nc:
            raise RuntimeError("NATS client not connected")

        if (
            not self.query_handler
            or not self.products_handler
            or not self.product_metadata_handler
        ):
            raise RuntimeError("Handlers not initialized")

        # Subscribe to query requests
        await self.nc.subscribe("query.requests", cb=self.query_handler.handle_request)

        # Subscribe to products requests
        await self.nc.subscribe(
            "products.requests", cb=self.products_handler.handle_request
        )

        # Subscribe to product metadata requests
        await self.nc.subscribe(
            "product_metadata.requests", cb=self.product_metadata_handler.handle_request
        )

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
