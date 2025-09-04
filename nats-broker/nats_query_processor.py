#!/usr/bin/env python3
"""
Standalone NATS Query Processor

This script runs the NATS query processor as a standalone service.
It listens for SQL query requests and executes them using the Foundation service.

Usage:
    python nats_query_processor.py

Environment Variables:
    NATS_SERVER_URL: NATS server URL (default: nats://localhost:4222)
    FOUNDATION_SERVER_URL: Foundation server URL (default: https://dev.meshx.dev)
    FOUNDATION_ACCESS_TOKEN: Access token for Foundation API
"""

import asyncio
import logging
import os

from nats_broker.processor import NATSQueryProcessor

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def main():
    """Main entry point"""
    logger.info("Starting NATS Query Processor Service...")

    # Get configuration from environment variables
    nats_url = os.getenv("NATS_SERVER_URL", "nats://localhost:4222")
    foundation_url = os.getenv("FOUNDATION_SERVER_URL", "https://dev.meshx.dev")
    access_token = os.getenv("FOUNDATION_ACCESS_TOKEN")

    if not access_token:
        logger.warning("FOUNDATION_ACCESS_TOKEN not set - queries may fail")

    logger.info("Configuration:")
    logger.info(f"  NATS URL: {nats_url}")
    logger.info(f"  Foundation URL: {foundation_url}")
    logger.info(f"  Access Token: {'***' if access_token else 'NOT SET'}")

    # Create and start the processor
    from nats_broker.config import BrokerConfig

    config = BrokerConfig(nats_url=nats_url, foundation_url=foundation_url)
    processor = NATSQueryProcessor(config)

    try:
        await processor.start()
    except KeyboardInterrupt:
        logger.info("Received interrupt signal, shutting down...")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        exit(1)
    finally:
        await processor.stop()
        logger.info("NATS Query Processor stopped")


if __name__ == "__main__":
    asyncio.run(main())
