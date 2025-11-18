#!/usr/bin/env python3
"""
Local testing script for warehouse sync

This script allows you to test the warehouse sync locally before deploying.
It connects to the UAT database and runs the sync with your local code changes.

Usage:
    # Set your Auth0 bearer token
    export AUTH0_TOKEN="your_bearer_token_here"

    # Run the test
    python scripts/test_warehouse_sync_local.py

    # Or with organization ID
    python scripts/test_warehouse_sync_local.py --organization-id demo
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import config
from src.db.database import get_async_session_context
from src.models.sql_users import AuthenticatedUser
from src.tasks.product_warehouse_sync import run_full_warehouse_sync

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def test_warehouse_sync(organization_id: str, access_token: str):
    """
    Test warehouse sync with local code against UAT database

    Args:
        organization_id: Organization to sync
        access_token: Auth0 bearer token for NATS authentication
    """
    logger.info("=" * 80)
    logger.info("LOCAL TEST: Starting warehouse sync test")
    logger.info(f"Organization: {organization_id}")
    logger.info(f"Database: {config.postgres_host}:{config.postgres_port}/{config.postgres_database}")
    logger.info("=" * 80)

    # Create a test user with the provided token
    test_user = AuthenticatedUser(
        id=999,  # Fake ID for testing
        username="test_user",
        email="test@example.com",
        name="Test User",
        theme=None,
        language=None,
        timezone=None,
        picture=None,
        access_token=access_token,
    )

    try:
        async with get_async_session_context() as session:
            logger.info("TEST: Running warehouse sync...")

            results = await run_full_warehouse_sync(
                session=session,
                organization_id=organization_id,
                user=test_user,
            )

            logger.info("=" * 80)
            logger.info("TEST: Sync completed!")
            logger.info(f"Results: {results}")
            logger.info("=" * 80)

            if "error" in results:
                logger.error(f"TEST FAILED: {results['error']}")
                return False

            # Print summary
            products_sync = results.get("products_sync", {})
            metadata_sync = results.get("metadata_sync", {})

            logger.info("SUMMARY:")
            logger.info(f"  Duration: {results.get('duration_seconds', 0):.2f}s")
            logger.info(f"  Products:")
            logger.info(f"    Total: {products_sync.get('products_total', 0)}")
            logger.info(f"    Created: {products_sync.get('products_created', 0)}")
            logger.info(f"    Updated: {products_sync.get('products_updated', 0)}")
            logger.info(f"    Failed: {products_sync.get('products_failed', 0)}")

            if metadata_sync:
                logger.info(f"  Metadata:")
                logger.info(f"    Total: {metadata_sync.get('metadata_total', 0)}")
                logger.info(f"    Created: {metadata_sync.get('metadata_created', 0)}")
                logger.info(f"    Updated: {metadata_sync.get('metadata_updated', 0)}")
                logger.info(f"    Failed: {metadata_sync.get('metadata_failed', 0)}")

            return True

    except Exception as e:
        logger.error(f"TEST FAILED: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test warehouse sync locally")
    parser.add_argument(
        "--organization-id",
        type=str,
        default="demo",
        help="Organization ID to sync (default: demo)",
    )
    parser.add_argument(
        "--token",
        type=str,
        help="Auth0 bearer token (or set AUTH0_TOKEN env var)",
    )

    args = parser.parse_args()

    # Get token from args or environment
    access_token = args.token or os.getenv("AUTH0_TOKEN")

    if not access_token:
        logger.error("ERROR: No Auth0 token provided!")
        logger.error("Please provide token via:")
        logger.error("  1. --token argument")
        logger.error("  2. AUTH0_TOKEN environment variable")
        logger.error("")
        logger.error("Example:")
        logger.error('  export AUTH0_TOKEN="your_token_here"')
        logger.error('  python scripts/test_warehouse_sync_local.py')
        sys.exit(1)

    # Run the test
    success = asyncio.run(test_warehouse_sync(args.organization_id, access_token))

    if success:
        logger.info("✓ TEST PASSED")
        sys.exit(0)
    else:
        logger.error("✗ TEST FAILED")
        sys.exit(1)
