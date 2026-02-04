"""
Product Warehouse Service

Service for managing the product data warehouse - persistent storage for products,
metadata, and quality scores from NATS/Foundation.

This is the primary data access layer for product data. API routes query this warehouse,
NOT NATS directly.
"""

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from nats_models import ProductMetadata
from src.models.sql_product_warehouse import (
    ProductMetadataWarehouse,
    ProductQualityScoreWarehouse,
    ProductSyncLog,
    ProductWarehouse,
)

logger = logging.getLogger(__name__)


def _serialize_datetime_objects(data: Any) -> Any:
    """Recursively serialize datetime objects in nested dicts/lists to ISO format strings"""
    if isinstance(data, datetime):
        return data.isoformat()
    elif isinstance(data, dict):
        return {key: _serialize_datetime_objects(value) for key, value in data.items()}
    elif isinstance(data, (list, tuple)):
        return [_serialize_datetime_objects(item) for item in data]
    else:
        return data


class ProductWarehouseService:
    """Service for product warehouse operations"""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ===== Product Operations =====

    async def get_products_by_organization(
        self, organization_id: str, include_inactive: bool = False
    ) -> List[ProductWarehouse]:
        """
        Get all products for an organization from warehouse

        Args:
            organization_id: Organization ID
            include_inactive: If True, include inactive products

        Returns:
            List of products
        """
        start_time = time.time()

        try:
            statement = select(ProductWarehouse).where(
                ProductWarehouse.organization_id == organization_id
            )

            if not include_inactive:
                statement = statement.where(ProductWarehouse.is_active == True)

            statement = statement.order_by(ProductWarehouse.name)

            result = await self.session.execute(statement)
            products = result.scalars().all()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"WAREHOUSE: get_products_by_organization(org='{organization_id}') "
                f"returned {len(products)} products in {elapsed_ms:.2f}ms"
            )

            return list(products)

        except Exception as e:
            logger.error(
                f"Error getting products from warehouse for org '{organization_id}': {e}"
            )
            raise

    async def get_product_by_uuid(
        self, product_uuid: str
    ) -> Optional[ProductWarehouse]:
        """Get a single active product by UUID"""
        start_time = time.time()

        try:
            statement = select(ProductWarehouse).where(
                ProductWarehouse.product_uuid == product_uuid,
                ProductWarehouse.is_active == True,
            )
            result = await self.session.execute(statement)
            product = result.scalar_one_or_none()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"WAREHOUSE: get_product_by_uuid(uuid='{product_uuid}') "
                f"found={'yes' if product else 'no'} in {elapsed_ms:.2f}ms"
            )

            return product

        except Exception as e:
            logger.error(f"Error getting product by UUID '{product_uuid}': {e}")
            raise

    async def get_product_by_urn(self, urn: str) -> Optional[ProductWarehouse]:
        """Get a single active product by URN"""
        start_time = time.time()

        try:
            statement = select(ProductWarehouse).where(
                ProductWarehouse.urn == urn,
                ProductWarehouse.is_active == True,
            )
            result = await self.session.execute(statement)
            product = result.scalar_one_or_none()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"WAREHOUSE: get_product_by_urn(urn='{urn}') "
                f"found={'yes' if product else 'no'} in {elapsed_ms:.2f}ms"
            )

            return product

        except Exception as e:
            logger.error(f"Error getting product by URN '{urn}': {e}")
            raise

    async def search_products_by_name(
        self, organization_id: str, name: str
    ) -> List[ProductWarehouse]:
        """
        Search products by name (case-insensitive partial match)

        Args:
            organization_id: Organization ID
            name: Name to search for

        Returns:
            List of matching products
        """
        start_time = time.time()

        try:
            statement = (
                select(ProductWarehouse)
                .where(
                    ProductWarehouse.organization_id == organization_id,
                    ProductWarehouse.is_active == True,
                    ProductWarehouse.name.ilike(f"%{name}%"),
                )
                .order_by(ProductWarehouse.name)
            )

            result = await self.session.execute(statement)
            products = result.scalars().all()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"WAREHOUSE: search_products_by_name(org='{organization_id}', name='{name}') "
                f"returned {len(products)} products in {elapsed_ms:.2f}ms"
            )

            return list(products)

        except Exception as e:
            logger.error(f"Error searching products by name '{name}': {e}")
            raise

    async def upsert_product(
        self, product_uuid: str, organization_id: str, product_data: Dict[str, Any]
    ) -> ProductWarehouse:
        """
        Create or update a product in the warehouse

        Args:
            product_uuid: Product UUID
            organization_id: Organization ID
            product_data: Full product data dict

        Returns:
            Created or updated product
        """
        start_time = time.time()

        try:
            # Check if product exists (including inactive, for reactivation)
            statement = select(ProductWarehouse).where(
                ProductWarehouse.product_uuid == product_uuid
            )
            result = await self.session.execute(statement)
            existing = result.scalar_one_or_none()

            # Serialize datetime objects in product_data to ISO format strings
            serialized_product_data = _serialize_datetime_objects(product_data)

            # Extract denormalized fields from product_data
            name = product_data.get("name")
            sanitized_name = product_data.get("sanitized_name")
            urn = product_data.get("urn")
            description = product_data.get("description")
            owner = product_data.get("owner")
            is_active = product_data.get("is_active", True)

            if existing:
                # Update existing product
                existing.product_data = serialized_product_data
                existing.organization_id = organization_id
                existing.name = name
                existing.sanitized_name = sanitized_name
                existing.urn = urn
                existing.description = description
                existing.owner = owner
                existing.is_active = is_active
                existing.last_synced_at = datetime.now(timezone.utc)
                existing.sync_status = "synced"
                existing.sync_error = None
                existing.updated_at = datetime.now(timezone.utc)

                await self.session.flush()
                await self.session.refresh(existing)

                elapsed_ms = (time.time() - start_time) * 1000
                logger.info(
                    f"WAREHOUSE: Updated product uuid='{product_uuid}' in {elapsed_ms:.2f}ms"
                )

                return existing
            else:
                # Create new product
                new_product = ProductWarehouse(
                    product_uuid=product_uuid,
                    organization_id=organization_id,
                    product_data=serialized_product_data,
                    name=name,
                    sanitized_name=sanitized_name,
                    urn=urn,
                    description=description,
                    owner=owner,
                    is_active=is_active,
                    last_synced_at=datetime.now(timezone.utc),
                    sync_status="synced",
                )

                self.session.add(new_product)
                await self.session.flush()
                await self.session.refresh(new_product)

                elapsed_ms = (time.time() - start_time) * 1000
                logger.info(
                    f"WAREHOUSE: Created product uuid='{product_uuid}' in {elapsed_ms:.2f}ms"
                )

                return new_product

        except Exception as e:
            logger.error(f"Error upserting product '{product_uuid}': {e}")
            await self.session.rollback()
            raise

    # ===== Metadata Operations =====

    async def get_product_metadata(
        self, product_uuid: str
    ) -> Optional[ProductMetadataWarehouse]:
        """Get product metadata by UUID"""
        start_time = time.time()

        try:
            statement = select(ProductMetadataWarehouse).where(
                ProductMetadataWarehouse.product_uuid == product_uuid
            )
            result = await self.session.execute(statement)
            metadata = result.scalar_one_or_none()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"WAREHOUSE: get_product_metadata(uuid='{product_uuid}') "
                f"found={'yes' if metadata else 'no'} in {elapsed_ms:.2f}ms"
            )

            return metadata

        except Exception as e:
            logger.error(f"Error getting metadata for product '{product_uuid}': {e}")
            raise

    async def get_all_metadata_by_organization(
        self, organization_id: str, include_inactive: bool = False
    ) -> Dict[str, ProductMetadataWarehouse]:
        """
        Get all product metadata for an organization in one query.

        Args:
            organization_id: Organization ID
            include_inactive: If True, include inactive products (default: False)

        Returns:
            Dict mapping product_uuid to metadata
        """
        start_time = time.time()

        try:
            # Join with ProductWarehouse to filter by is_active
            statement = (
                select(ProductMetadataWarehouse)
                .join(
                    ProductWarehouse,
                    ProductMetadataWarehouse.product_uuid == ProductWarehouse.product_uuid,
                )
                .where(ProductMetadataWarehouse.organization_id == organization_id)
            )

            if not include_inactive:
                statement = statement.where(ProductWarehouse.is_active == True)

            result = await self.session.execute(statement)
            metadata_list = result.scalars().all()

            # Build dict mapping product_uuid -> metadata
            metadata_dict = {m.product_uuid: m for m in metadata_list}

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"WAREHOUSE: get_all_metadata_by_organization(org='{organization_id}') "
                f"returned {len(metadata_dict)} metadata records in {elapsed_ms:.2f}ms"
            )

            return metadata_dict

        except Exception as e:
            logger.error(
                f"Error getting all metadata for org '{organization_id}': {e}"
            )
            raise

    async def upsert_product_metadata(
        self, product_uuid: str, organization_id: str, metadata_data: Dict[str, Any]
    ) -> ProductMetadataWarehouse:
        """
        Create or update product metadata in the warehouse

        Args:
            product_uuid: Product UUID
            organization_id: Organization ID
            metadata_data: Full metadata dict

        Returns:
            Created or updated metadata
        """
        start_time = time.time()

        try:
            # Check if metadata exists
            statement = select(ProductMetadataWarehouse).where(
                ProductMetadataWarehouse.product_uuid == product_uuid
            )
            result = await self.session.execute(statement)
            existing = result.scalar_one_or_none()

            # Serialize datetime objects
            serialized_metadata_data = _serialize_datetime_objects(metadata_data)

            # Extract denormalized fields
            schema_data = metadata_data.get("schema") or metadata_data.get(
                "schema_data"
            )
            quality = metadata_data.get("quality")
            rows = metadata_data.get("rows")
            columns = metadata_data.get("columns")
            update_frequency = metadata_data.get("update_frequency")

            if existing:
                # Update existing metadata
                existing.metadata_data = serialized_metadata_data
                existing.organization_id = organization_id
                existing.schema_data = schema_data
                existing.quality = quality
                existing.rows = rows
                existing.columns = columns
                existing.update_frequency = update_frequency
                existing.last_synced_at = datetime.now(timezone.utc)
                existing.sync_status = "synced"
                existing.sync_error = None
                existing.updated_at = datetime.now(timezone.utc)

                await self.session.flush()
                await self.session.refresh(existing)

                elapsed_ms = (time.time() - start_time) * 1000
                logger.info(
                    f"WAREHOUSE: Updated metadata uuid='{product_uuid}' in {elapsed_ms:.2f}ms"
                )

                return existing
            else:
                # Create new metadata
                new_metadata = ProductMetadataWarehouse(
                    product_uuid=product_uuid,
                    organization_id=organization_id,
                    metadata_data=serialized_metadata_data,
                    schema_data=schema_data,
                    quality=quality,
                    rows=rows,
                    columns=columns,
                    update_frequency=update_frequency,
                    last_synced_at=datetime.now(timezone.utc),
                    sync_status="synced",
                )

                self.session.add(new_metadata)
                await self.session.flush()
                await self.session.refresh(new_metadata)

                elapsed_ms = (time.time() - start_time) * 1000
                logger.info(
                    f"WAREHOUSE: Created metadata uuid='{product_uuid}' in {elapsed_ms:.2f}ms"
                )

                return new_metadata

        except Exception as e:
            logger.error(f"Error upserting metadata for product '{product_uuid}': {e}")
            await self.session.rollback()
            raise

    # ===== Quality Score Operations =====

    async def get_quality_score(
        self, product_uuid: str
    ) -> Optional[ProductQualityScoreWarehouse]:
        """Get quality score by product UUID"""
        start_time = time.time()

        try:
            statement = select(ProductQualityScoreWarehouse).where(
                ProductQualityScoreWarehouse.product_uuid == product_uuid
            )
            result = await self.session.execute(statement)
            quality_score = result.scalar_one_or_none()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"WAREHOUSE: get_quality_score(uuid='{product_uuid}') "
                f"found={'yes' if quality_score else 'no'} in {elapsed_ms:.2f}ms"
            )

            return quality_score

        except Exception as e:
            logger.error(
                f"Error getting quality score for product '{product_uuid}': {e}"
            )
            raise

    async def upsert_quality_score(
        self,
        product_uuid: str,
        organization_id: str,
        quality_score: float,
        quality_data: Optional[Dict[str, Any]] = None,
    ) -> ProductQualityScoreWarehouse:
        """
        Create or update quality score in the warehouse

        Args:
            product_uuid: Product UUID
            organization_id: Organization ID
            quality_score: Quality score value
            quality_data: Optional full quality data dict

        Returns:
            Created or updated quality score
        """
        start_time = time.time()

        try:
            # Check if quality score exists
            statement = select(ProductQualityScoreWarehouse).where(
                ProductQualityScoreWarehouse.product_uuid == product_uuid
            )
            result = await self.session.execute(statement)
            existing = result.scalar_one_or_none()

            # Serialize datetime objects in quality_data
            serialized_quality_data = _serialize_datetime_objects(quality_data) if quality_data else None

            # Extract denormalized fields
            quality_score_percentage = (
                quality_data.get("data_quality_score_percentage")
                if quality_data
                else None
            )
            data_quality_scores_by_dimension = (
                quality_data.get("data_quality_scores_by_dimension")
                if quality_data
                else None
            )

            if existing:
                # Update existing quality score
                existing.organization_id = organization_id
                existing.quality_score = quality_score
                existing.quality_score_percentage = quality_score_percentage
                existing.quality_data = serialized_quality_data
                existing.data_quality_scores_by_dimension = (
                    data_quality_scores_by_dimension
                )
                existing.last_synced_at = datetime.now(timezone.utc)
                existing.sync_status = "synced"
                existing.sync_error = None
                existing.updated_at = datetime.now(timezone.utc)

                await self.session.flush()
                await self.session.refresh(existing)

                elapsed_ms = (time.time() - start_time) * 1000
                logger.info(
                    f"WAREHOUSE: Updated quality score uuid='{product_uuid}' "
                    f"score={quality_score} in {elapsed_ms:.2f}ms"
                )

                return existing
            else:
                # Create new quality score
                new_quality = ProductQualityScoreWarehouse(
                    product_uuid=product_uuid,
                    organization_id=organization_id,
                    quality_score=quality_score,
                    quality_score_percentage=quality_score_percentage,
                    quality_data=serialized_quality_data,
                    data_quality_scores_by_dimension=data_quality_scores_by_dimension,
                    last_synced_at=datetime.now(timezone.utc),
                    sync_status="synced",
                )

                self.session.add(new_quality)
                await self.session.flush()
                await self.session.refresh(new_quality)

                elapsed_ms = (time.time() - start_time) * 1000
                logger.info(
                    f"WAREHOUSE: Created quality score uuid='{product_uuid}' "
                    f"score={quality_score} in {elapsed_ms:.2f}ms"
                )

                return new_quality

        except Exception as e:
            logger.error(
                f"Error upserting quality score for product '{product_uuid}': {e}"
            )
            await self.session.rollback()
            raise

    # ===== Sync Log Operations =====

    async def create_sync_log(
        self, sync_type: str, organization_id: str
    ) -> ProductSyncLog:
        """Create a new sync log entry"""
        try:
            sync_log = ProductSyncLog(
                sync_type=sync_type,
                organization_id=organization_id,
                started_at=datetime.now(timezone.utc),
                status="running",
            )

            self.session.add(sync_log)
            await self.session.flush()
            await self.session.refresh(sync_log)

            logger.info(
                f"SYNC LOG: Created sync log id={sync_log.id} type='{sync_type}' org='{organization_id}'"
            )

            return sync_log

        except Exception as e:
            logger.error(f"Error creating sync log: {e}")
            await self.session.rollback()
            raise

    async def update_sync_log(
        self, sync_log_id: int, updates: Dict[str, Any]
    ) -> ProductSyncLog:
        """Update sync log with results"""
        try:
            statement = select(ProductSyncLog).where(ProductSyncLog.id == sync_log_id)
            result = await self.session.execute(statement)
            sync_log = result.scalar_one()

            # Update fields
            for key, value in updates.items():
                setattr(sync_log, key, value)

            sync_log.updated_at = datetime.now(timezone.utc)

            await self.session.flush()
            await self.session.refresh(sync_log)

            logger.info(f"SYNC LOG: Updated sync log id={sync_log_id} status={sync_log.status}")

            return sync_log

        except Exception as e:
            logger.error(f"Error updating sync log {sync_log_id}: {e}")
            await self.session.rollback()
            raise

    async def get_recent_sync_logs(self, limit: int = 10) -> List[ProductSyncLog]:
        """Get recent sync logs"""
        try:
            statement = (
                select(ProductSyncLog)
                .order_by(ProductSyncLog.started_at.desc())
                .limit(limit)
            )
            result = await self.session.execute(statement)
            logs = result.scalars().all()

            return list(logs)

        except Exception as e:
            logger.error(f"Error getting recent sync logs: {e}")
            raise

    # ===== Statistics =====

    async def get_warehouse_stats(self, organization_id: str) -> Dict[str, Any]:
        """Get warehouse statistics for an organization"""
        try:
            # Count products
            products_statement = select(ProductWarehouse).where(
                ProductWarehouse.organization_id == organization_id
            )
            products_result = await self.session.execute(products_statement)
            products = products_result.scalars().all()

            total_products = len(products)
            active_products = sum(1 for p in products if p.is_active)
            synced_products = sum(1 for p in products if p.sync_status == "synced")
            pending_products = sum(1 for p in products if p.sync_status == "pending")
            error_products = sum(1 for p in products if p.sync_status == "error")

            # Get last sync time
            last_sync = (
                max((p.last_synced_at for p in products), default=None)
                if products
                else None
            )

            return {
                "organization_id": organization_id,
                "total_products": total_products,
                "active_products": active_products,
                "synced_products": synced_products,
                "pending_products": pending_products,
                "error_products": error_products,
                "last_sync_at": last_sync.isoformat() if last_sync else None,
            }

        except Exception as e:
            logger.error(f"Error getting warehouse stats: {e}")
            raise
