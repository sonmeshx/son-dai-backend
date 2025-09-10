#!/usr/bin/env python3
"""
Start the NATS Query Processor
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

# Add current directory and parent directory to path for imports
current_dir = Path(__file__).parent
parent_dir = current_dir.parent
sys.path.insert(0, str(current_dir))
sys.path.insert(0, str(parent_dir))


from processor import NATSQueryProcessor

from config import BrokerConfig

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def main():
    """Main entry point"""
    logger.info("🚀 Starting NATS Query Processor Service...")

    # Get configuration from environment variables
    nats_url = os.getenv("NATS_SERVER_URL", "nats://localhost:4222")
    foundation_url = os.getenv("FOUNDATION_SERVER_URL", "https://dev.meshx.dev")

    logger.info("📋 Configuration:")
    logger.info(f"  🌐 NATS URL: {nats_url}")
    logger.info(f"  🏗️  Foundation URL: {foundation_url}")
    logger.info("  🔑 Access Token: Per-request (sent with each query)")

    # Create and start the processor
    config = BrokerConfig(nats_url=nats_url, foundation_url=foundation_url)
    processor = NATSQueryProcessor(config)

    try:
        logger.info("🔄 Starting processor...")
        await processor.start()
    except KeyboardInterrupt:
        logger.info("⏹️  Received interrupt signal, shutting down...")
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}")
        sys.exit(1)
    finally:
        await processor.stop()
        logger.info("✅ NATS Query Processor stopped")


if __name__ == "__main__":
    asyncio.run(main())
