#!/usr/bin/env python3
"""
Warehouse sync script for cron jobs

Run this during non-peak hours to sync NATS data to warehouse.
Uses asyncio to run the existing async sync implementation.

Usage:
    python scripts/sync_warehouse.py [--organization-id demo]
"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import config
from src.tasks.product_warehouse_sync import run_full_warehouse_sync

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def sync_warehouse(organization_id: str = None):
    """
    Run warehouse sync using the existing async implementation

    This wraps the async sync job so it can be called from a cron script.
    """
    org_id = organization_id or config.foundation_organization

    logger.info("=" * 80)
    logger.info(f"WAREHOUSE SYNC: Starting sync for org '{org_id}'")
    logger.info("=" * 80)

    try:
        # Run the full warehouse sync
        # Note: This will create its own session and sync logs
        results = await run_full_warehouse_sync(
            session=None,  # Create new session
            organization_id=org_id,
            user=None,  # Will try to get first user from DB
        )

        # Check for errors in results
        if "error" in results:
            logger.error(f"SYNC: Sync completed with error: {results['error']}")
            return False

        logger.info("=" * 80)
        logger.info(f"WAREHOUSE SYNC: Completed successfully")
        logger.info(f"SYNC: Products - total: {results.get('products_sync', {}).get('products_total', 0)}, "
                   f"created: {results.get('products_sync', {}).get('products_created', 0)}, "
                   f"updated: {results.get('products_sync', {}).get('products_updated', 0)}")
        logger.info("=" * 80)

        return True

    except Exception as e:
        logger.error(f"SYNC: Fatal error during sync: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync warehouse data from NATS")
    parser.add_argument(
        "--organization-id",
        type=str,
        help=f"Organization ID to sync (default: {config.foundation_organization})",
    )

    args = parser.parse_args()

    # Run the async sync function
    success = asyncio.run(sync_warehouse(organization_id=args.organization_id))
    sys.exit(0 if success else 1)
