"""
Product Warehouse Sync Job

Background task to sync data from NATS/Foundation to the product warehouse.
This is the ONLY place that queries NATS - API routes only query the warehouse.

Run this periodically (e.g., every 2-4 hours) via cron or Kubernetes CronJob.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from sqlalchemy.ext.asyncio import AsyncSession

from nats_models import ProductMetadata
from src.config import config
from src.db.database import get_async_session_context
from src.models.sql_users import User
from src.services.service_product_warehouse import ProductWarehouseService
from src.sources.nats import create_nats_service

logger = logging.getLogger(__name__)

# Debug file path for capturing Foundation data
DEBUG_SYNC_FILE = Path("/tmp/foundation_sync_debug.json")


class ProductWarehouseSyncJob:
    """Background job for syncing NATS data to warehouse"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.warehouse_service = ProductWarehouseService(session)

    async def sync_products_for_organization(
        self, organization_id: str, user: User
    ) -> Dict:
        """
        Sync all products for an organization from NATS to warehouse

        Args:
            organization_id: Organization to sync
            user: User with access token for NATS

        Returns:
            Sync statistics
        """
        start_time = datetime.now(timezone.utc)

        # Create sync log entry
        sync_log = await self.warehouse_service.create_sync_log(
            sync_type="products_full", organization_id=organization_id
        )

        stats = {
            "sync_log_id": sync_log.id,
            "organization_id": organization_id,
            "products_total": 0,
            "products_created": 0,
            "products_updated": 0,
            "products_deleted": 0,
            "products_failed": 0,
            "errors": [],
        }

        try:
            # Query NATS for all products
            logger.info(f"SYNC: Fetching products from NATS for org '{organization_id}'")
            nats_service = create_nats_service(self.session)

            try:
                products = await nats_service.get_products_by_organization(
                    user=user, organization_id=organization_id, timeout=120.0
                )
                stats["products_total"] = len(products)
                logger.info(
                    f"SYNC: Received {len(products)} products from NATS for org '{organization_id}'"
                )

                # # DEBUG: Write products from Foundation to file
                # debug_data = {
                #     "sync_time": datetime.now(timezone.utc).isoformat(),
                #     "organization_id": organization_id,
                #     "sync_type": "products",
                #     "products": [p.model_dump() for p in products],
                # }
                # with open(DEBUG_SYNC_FILE, "w") as f:
                #     json.dump(debug_data, f, indent=2, default=str)
                # logger.info(f"SYNC DEBUG: Wrote {len(products)} products to {DEBUG_SYNC_FILE}")

            finally:
                await nats_service.cleanup()

            # Upsert each product into warehouse
            for product in products:
                try:
                    product_data = product.model_dump()
                    product_uuid = product_data.get("identifier")

                    if not product_uuid:
                        logger.warning(f"SYNC: Product missing identifier, skipping: {product_data.get('name')}")
                        stats["products_failed"] += 1
                        continue

                    # Check if product exists
                    existing = await self.warehouse_service.get_product_by_uuid(
                        product_uuid
                    )

                    # Upsert product
                    await self.warehouse_service.upsert_product(
                        product_uuid=product_uuid,
                        organization_id=organization_id,
                        product_data=product_data,
                    )

                    if existing:
                        stats["products_updated"] += 1
                    else:
                        stats["products_created"] += 1

                except Exception as e:
                    logger.error(f"SYNC: Error upserting product: {e}")
                    stats["products_failed"] += 1
                    stats["errors"].append(
                        {"product": product_data.get("name"), "error": str(e)}
                    )

            # Mark products not in Foundation as inactive
            foundation_uuids = {
                p.model_dump().get("identifier") for p in products
            }
            warehouse_products = (
                await self.warehouse_service.get_products_by_organization(
                    organization_id, include_inactive=False
                )
            )

            for wp in warehouse_products:
                if wp.product_uuid not in foundation_uuids:
                    logger.info(
                        f"SYNC: Deactivating product '{wp.name}' (uuid={wp.product_uuid}) "
                        f"- no longer exists in Foundation"
                    )
                    wp.is_active = False
                    wp.updated_at = datetime.now(timezone.utc)
                    stats["products_deleted"] += 1

            if stats["products_deleted"] > 0:
                logger.info(
                    f"SYNC: Deactivated {stats['products_deleted']} products "
                    f"that no longer exist in Foundation"
                )

            # Update sync log with success
            end_time = datetime.now(timezone.utc)
            duration = (end_time - start_time).total_seconds()

            await self.warehouse_service.update_sync_log(
                sync_log_id=sync_log.id,
                updates={
                    "status": "success",
                    "completed_at": end_time,
                    "duration_seconds": duration,
                    "products_total": stats["products_total"],
                    "products_created": stats["products_created"],
                    "products_updated": stats["products_updated"],
                    "products_deleted": stats["products_deleted"],
                    "products_failed": stats["products_failed"],
                },
            )

            # Commit all changes
            await self.session.commit()

            logger.info(
                f"SYNC: Completed products sync for org '{organization_id}' "
                f"in {duration:.2f}s: {stats}"
            )

            return stats

        except Exception as e:
            # Update sync log with error
            end_time = datetime.now(timezone.utc)
            duration = (end_time - start_time).total_seconds()

            await self.warehouse_service.update_sync_log(
                sync_log_id=sync_log.id,
                updates={
                    "status": "error",
                    "completed_at": end_time,
                    "duration_seconds": duration,
                    "error_message": str(e),
                    "products_total": stats["products_total"],
                    "products_created": stats["products_created"],
                    "products_updated": stats["products_updated"],
                    "products_failed": stats["products_failed"],
                },
            )

            # Commit error state
            await self.session.commit()

            logger.error(f"SYNC: Failed to sync products for org '{organization_id}': {e}")
            raise

    async def sync_metadata_for_products(
        self, organization_id: str, user: User, product_uuids: List[str]
    ) -> Dict:
        """
        Sync metadata for specific products from NATS to warehouse

        Args:
            organization_id: Organization ID
            user: User with access token
            product_uuids: List of product UUIDs to sync metadata for

        Returns:
            Sync statistics
        """
        start_time = datetime.now(timezone.utc)

        # Create sync log
        sync_log = await self.warehouse_service.create_sync_log(
            sync_type="metadata_batch", organization_id=organization_id
        )

        stats = {
            "sync_log_id": sync_log.id,
            "metadata_total": len(product_uuids),
            "metadata_created": 0,
            "metadata_updated": 0,
            "metadata_failed": 0,
            "errors": [],
        }

        try:
            nats_service = create_nats_service(self.session)

            try:
                # Fetch metadata for each product
                for product_uuid in product_uuids:
                    try:
                        logger.info(f"SYNC: Fetching metadata for product {product_uuid}")

                        metadata = await nats_service.get_product_metadata(
                            user=user,
                            organization_id=organization_id,
                            product_uuid=product_uuid,
                            timeout=30.0,
                        )

                        # # DEBUG: Append metadata from Foundation to file
                        # metadata_dump = metadata.model_dump()
                        # try:
                        #     existing_debug = {"metadata": []}
                        #     if DEBUG_SYNC_FILE.exists():
                        #         with open(DEBUG_SYNC_FILE, "r") as f:
                        #             existing_debug = json.load(f)
                        #     if "metadata" not in existing_debug:
                        #         existing_debug["metadata"] = []
                        #     existing_debug["metadata"].append({
                        #         "product_uuid": product_uuid,
                        #         "sanitized_name": metadata_dump.get("sanitized_name"),
                        #         "name": metadata_dump.get("name"),
                        #         "identifier": metadata_dump.get("identifier"),
                        #         "schema_count": len(metadata_dump.get("schema") or []),
                        #     })
                        #     with open(DEBUG_SYNC_FILE, "w") as f:
                        #         json.dump(existing_debug, f, indent=2, default=str)
                        # except Exception as debug_err:
                        #     logger.warning(f"SYNC DEBUG: Failed to write metadata debug: {debug_err}")

                        # Check if metadata exists
                        existing = await self.warehouse_service.get_product_metadata(
                            product_uuid
                        )

                        # Upsert metadata
                        metadata_data = metadata.model_dump()
                        await self.warehouse_service.upsert_product_metadata(
                            product_uuid=product_uuid,
                            organization_id=organization_id,
                            metadata_data=metadata_data,
                        )

                        if existing:
                            stats["metadata_updated"] += 1
                        else:
                            stats["metadata_created"] += 1

                    except Exception as e:
                        logger.error(
                            f"SYNC: Error syncing metadata for product {product_uuid}: {e}"
                        )
                        stats["metadata_failed"] += 1
                        stats["errors"].append(
                            {"product_uuid": product_uuid, "error": str(e)}
                        )

            finally:
                await nats_service.cleanup()

            # Update sync log
            end_time = datetime.now(timezone.utc)
            duration = (end_time - start_time).total_seconds()

            await self.warehouse_service.update_sync_log(
                sync_log_id=sync_log.id,
                updates={
                    "status": "success",
                    "completed_at": end_time,
                    "duration_seconds": duration,
                    "products_total": stats["metadata_total"],
                    "products_created": stats["metadata_created"],
                    "products_updated": stats["metadata_updated"],
                    "products_failed": stats["metadata_failed"],
                },
            )

            # Commit all changes
            await self.session.commit()

            logger.info(f"SYNC: Completed metadata sync in {duration:.2f}s: {stats}")

            return stats

        except Exception as e:
            end_time = datetime.now(timezone.utc)
            duration = (end_time - start_time).total_seconds()

            await self.warehouse_service.update_sync_log(
                sync_log_id=sync_log.id,
                updates={
                    "status": "error",
                    "completed_at": end_time,
                    "duration_seconds": duration,
                    "error_message": str(e),
                },
            )

            # Commit error state
            await self.session.commit()

            logger.error(f"SYNC: Failed to sync metadata: {e}")
            raise


async def run_full_warehouse_sync(
    session: "AsyncSession" = None,
    organization_id: str = None,
    user: "AuthenticatedUser" = None,
) -> Dict:
    """
    Run full warehouse sync for an organization

    This is the main entry point for the sync job. Call this from a cron job.

    Args:
        session: Database session (optional, will create new one if not provided)
        organization_id: Organization to sync (defaults to foundation_organization)
        user: Authenticated user with access token (optional, will get from DB if not provided)

    Returns:
        Overall sync statistics
    """
    logger.info("=" * 80)
    logger.info("WAREHOUSE SYNC: Starting full sync job")
    logger.info("=" * 80)

    start_time = datetime.now(timezone.utc)
    org_id = organization_id or config.foundation_organization

    results = {
        "started_at": start_time.isoformat(),
        "organization_id": org_id,
        "products_sync": {},
        "metadata_sync": {},
    }

    # Helper function to run the sync logic
    async def _run_sync(sess):
        sync_job = ProductWarehouseSyncJob(sess)
        nonlocal user

        # Get user for NATS requests
        if not user:
            # TODO: Use a service account or system user
            from sqlalchemy import select
            from src.models.sql_users import User, AuthenticatedUser

            statement = select(User).limit(1)
            result = await sess.execute(statement)
            db_user = result.scalar_one_or_none()

            if not db_user:
                logger.error("SYNC: No user found in database")
                return {
                    **results,
                    "error": "No user found in database",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                }

            # Create an AuthenticatedUser (without token - will need to be provided by caller)
            user = AuthenticatedUser(
                id=db_user.id,
                username=db_user.username,
                email=db_user.email,
                name=db_user.name,
                theme=db_user.theme,
                language=db_user.language,
                timezone=db_user.timezone,
                picture=db_user.picture,
                access_token=None,
            )

        if not user.access_token:
            logger.error("SYNC: User has no access token")
            return {
                **results,
                "error": "User has no access token - please provide authenticated user",
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }

        try:
            # Step 1: Sync products
            logger.info(f"SYNC: Step 1 - Syncing products for org '{org_id}'")
            products_stats = await sync_job.sync_products_for_organization(
                organization_id=org_id, user=user
            )
            results["products_sync"] = products_stats

            # Step 2: Sync metadata for all products
            logger.info(f"SYNC: Step 2 - Syncing metadata for all products")
            warehouse_products = (
                await sync_job.warehouse_service.get_products_by_organization(org_id)
            )
            product_uuids = [p.product_uuid for p in warehouse_products]

            if product_uuids:
                metadata_stats = await sync_job.sync_metadata_for_products(
                    organization_id=org_id, user=user, product_uuids=product_uuids
                )
                results["metadata_sync"] = metadata_stats

        except Exception as e:
            logger.error(f"SYNC: Fatal error during sync: {e}")
            results["error"] = str(e)

    # Use provided session or create a new one
    if session:
        # Use the provided session directly
        await _run_sync(session)
    else:
        # Create a new session context for standalone execution
        async with get_async_session_context() as new_session:
            await _run_sync(new_session)

    end_time = datetime.now(timezone.utc)
    duration = (end_time - start_time).total_seconds()

    results["completed_at"] = end_time.isoformat()
    results["duration_seconds"] = duration

    logger.info("=" * 80)
    logger.info(f"WAREHOUSE SYNC: Completed in {duration:.2f}s")
    logger.info(f"WAREHOUSE SYNC: Results: {results}")
    logger.info("=" * 80)

    return results


# For manual/testing execution
if __name__ == "__main__":
    asyncio.run(run_full_warehouse_sync())
