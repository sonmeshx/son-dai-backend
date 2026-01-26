import logging
import time
from typing import List, Optional

from nats_models import ProductMetadata
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import config
from ..models.sql_product import Product
from ..models.sql_users import AuthenticatedUser
from ..sources.nats import NATSService
from .service_product_warehouse import ProductWarehouseService

logger = logging.getLogger(__name__)


class ProductService:
    """Service for Product operations using Foundation API or Warehouse"""

    def __init__(
        self, nats_service: NATSService, session: Optional[AsyncSession] = None
    ):
        self.nats_service = nats_service
        self.session = session
        self.warehouse_service = (
            ProductWarehouseService(session) if session else None
        )

    async def get_products_by_organization(
        self, user: AuthenticatedUser, organization_id: str, use_warehouse: bool = True
    ) -> List[Product]:
        """
        Get all products for a specific organization

        Args:
            user: Authenticated user
            organization_id: Organization ID
            use_warehouse: If True, query warehouse (default). If False, query NATS.

        Returns:
            List of products
        """
        overall_start = time.time()

        try:
            # Use warehouse if available and enabled
            if use_warehouse and self.warehouse_service:
                logger.info(
                    f"[BENCHMARK] ProductService.get_products_by_organization: "
                    f"Attempting warehouse query for org '{organization_id}'"
                )

                warehouse_start = time.time()
                warehouse_products = (
                    await self.warehouse_service.get_products_by_organization(
                        organization_id=organization_id
                    )
                )
                warehouse_elapsed_ms = (time.time() - warehouse_start) * 1000

                # If warehouse has data, use it
                if warehouse_products:
                    # Convert warehouse products to Product models
                    convert_start = time.time()
                    result = [
                        Product.model_validate(wp.product_data)
                        for wp in warehouse_products
                    ]
                    convert_elapsed_ms = (time.time() - convert_start) * 1000

                    total_elapsed_ms = (time.time() - overall_start) * 1000

                    logger.info(
                        f"[BENCHMARK] ProductService.get_products_by_organization: "
                        f"SUCCESS via WAREHOUSE | "
                        f"org='{organization_id}' | "
                        f"count={len(result)} | "
                        f"warehouse_query={warehouse_elapsed_ms:.2f}ms | "
                        f"model_conversion={convert_elapsed_ms:.2f}ms | "
                        f"total={total_elapsed_ms:.2f}ms"
                    )
                    return result
                else:
                    # Warehouse is empty - fall back to NATS
                    logger.warning(
                        f"[BENCHMARK] ProductService.get_products_by_organization: "
                        f"Warehouse empty for org '{organization_id}', falling back to NATS. "
                        f"warehouse_query={warehouse_elapsed_ms:.2f}ms | "
                        "Run warehouse sync to populate data!"
                    )

            # Fallback to NATS
            logger.info(
                f"[BENCHMARK] ProductService.get_products_by_organization: "
                f"Attempting NATS query for org '{organization_id}' (warehouse not available)"
            )

            nats_start = time.time()
            products = await self.nats_service.get_products_by_organization(
                user, organization_id, timeout=60.0
            )
            nats_elapsed_ms = (time.time() - nats_start) * 1000

            convert_start = time.time()
            result = [
                Product.model_validate(product.model_dump()) for product in products
            ]
            convert_elapsed_ms = (time.time() - convert_start) * 1000

            total_elapsed_ms = (time.time() - overall_start) * 1000

            logger.info(
                f"[BENCHMARK] ProductService.get_products_by_organization: "
                f"SUCCESS via NATS | "
                f"org='{organization_id}' | "
                f"count={len(result)} | "
                f"nats_query={nats_elapsed_ms:.2f}ms | "
                f"model_conversion={convert_elapsed_ms:.2f}ms | "
                f"total={total_elapsed_ms:.2f}ms"
            )
            return result

        except Exception as e:
            total_elapsed_ms = (time.time() - overall_start) * 1000
            logger.error(
                f"[BENCHMARK] ProductService.get_products_by_organization: "
                f"FAILED | "
                f"org='{organization_id}' | "
                f"error={str(e)} | "
                f"total={total_elapsed_ms:.2f}ms"
            )
            raise

    async def search_products_by_name(
        self, user: AuthenticatedUser, name: str, organization_id: str, use_warehouse: bool = True
    ) -> List[Product]:
        """Search products by name"""
        overall_start = time.time()

        try:
            # Use warehouse if available
            if use_warehouse and self.warehouse_service:
                logger.info(
                    f"[BENCHMARK] ProductService.search_products_by_name: "
                    f"Attempting warehouse search for name '{name}'"
                )

                warehouse_start = time.time()
                warehouse_products = await self.warehouse_service.search_products_by_name(
                    organization_id=organization_id, name=name
                )
                warehouse_elapsed_ms = (time.time() - warehouse_start) * 1000

                result = [Product.model_validate(wp.product_data) for wp in warehouse_products]
                total_elapsed_ms = (time.time() - overall_start) * 1000

                logger.info(
                    f"[BENCHMARK] ProductService.search_products_by_name: "
                    f"SUCCESS via WAREHOUSE | "
                    f"name='{name}' | "
                    f"count={len(result)} | "
                    f"warehouse_query={warehouse_elapsed_ms:.2f}ms | "
                    f"total={total_elapsed_ms:.2f}ms"
                )
                return result

            # Fallback to NATS + filter
            logger.info(
                f"[BENCHMARK] ProductService.search_products_by_name: "
                f"Attempting NATS search for name '{name}'"
            )

            nats_start = time.time()
            products = await self.nats_service.get_products_by_organization(
                user, organization_id
            )
            nats_elapsed_ms = (time.time() - nats_start) * 1000

            filter_start = time.time()
            products = [
                product for product in products if name.lower() in product.name.lower()
            ]
            result = [Product.model_validate(product.model_dump()) for product in products]
            filter_elapsed_ms = (time.time() - filter_start) * 1000

            total_elapsed_ms = (time.time() - overall_start) * 1000

            logger.info(
                f"[BENCHMARK] ProductService.search_products_by_name: "
                f"SUCCESS via NATS | "
                f"name='{name}' | "
                f"count={len(result)} | "
                f"nats_query={nats_elapsed_ms:.2f}ms | "
                f"filter_convert={filter_elapsed_ms:.2f}ms | "
                f"total={total_elapsed_ms:.2f}ms"
            )
            return result

        except Exception as e:
            total_elapsed_ms = (time.time() - overall_start) * 1000
            logger.error(
                f"[BENCHMARK] ProductService.search_products_by_name: "
                f"FAILED | "
                f"name='{name}' | "
                f"error={str(e)} | "
                f"total={total_elapsed_ms:.2f}ms"
            )
            raise

    async def get_product_by_urn(
        self, user: AuthenticatedUser, urn: str, organization_id: str, use_warehouse: bool = True
    ) -> Product:
        """Get a single product by exact URN match"""
        overall_start = time.time()

        try:
            # Use warehouse if available
            if use_warehouse and self.warehouse_service:
                logger.info(
                    f"[BENCHMARK] ProductService.get_product_by_urn: "
                    f"Attempting warehouse query for URN '{urn}'"
                )

                warehouse_start = time.time()
                warehouse_product = await self.warehouse_service.get_product_by_urn(urn)
                warehouse_elapsed_ms = (time.time() - warehouse_start) * 1000

                if warehouse_product:
                    result = Product.model_validate(warehouse_product.product_data)
                    total_elapsed_ms = (time.time() - overall_start) * 1000

                    logger.info(
                        f"[BENCHMARK] ProductService.get_product_by_urn: "
                        f"SUCCESS via WAREHOUSE | "
                        f"urn='{urn}' | "
                        f"warehouse_query={warehouse_elapsed_ms:.2f}ms | "
                        f"total={total_elapsed_ms:.2f}ms"
                    )
                    return result

                total_elapsed_ms = (time.time() - overall_start) * 1000
                logger.warning(
                    f"[BENCHMARK] ProductService.get_product_by_urn: "
                    f"NOT FOUND in warehouse | "
                    f"urn='{urn}' | "
                    f"warehouse_query={warehouse_elapsed_ms:.2f}ms | "
                    f"total={total_elapsed_ms:.2f}ms"
                )
                raise ValueError("Product not found")

            # Fallback to NATS + filter
            logger.info(
                f"[BENCHMARK] ProductService.get_product_by_urn: "
                f"Attempting NATS query for URN '{urn}'"
            )

            nats_start = time.time()
            products = await self.nats_service.get_products_by_organization(
                user, organization_id
            )
            nats_elapsed_ms = (time.time() - nats_start) * 1000

            search_start = time.time()
            for product in products:
                if product.urn == urn:
                    result = Product.model_validate(product.model_dump())
                    search_elapsed_ms = (time.time() - search_start) * 1000
                    total_elapsed_ms = (time.time() - overall_start) * 1000

                    logger.info(
                        f"[BENCHMARK] ProductService.get_product_by_urn: "
                        f"SUCCESS via NATS | "
                        f"urn='{urn}' | "
                        f"nats_query={nats_elapsed_ms:.2f}ms | "
                        f"search={search_elapsed_ms:.2f}ms | "
                        f"total={total_elapsed_ms:.2f}ms"
                    )
                    return result

            total_elapsed_ms = (time.time() - overall_start) * 1000
            logger.warning(
                f"[BENCHMARK] ProductService.get_product_by_urn: "
                f"NOT FOUND via NATS | "
                f"urn='{urn}' | "
                f"nats_query={nats_elapsed_ms:.2f}ms | "
                f"total={total_elapsed_ms:.2f}ms"
            )
            raise ValueError("Product not found")

        except ValueError:
            raise
        except Exception as e:
            total_elapsed_ms = (time.time() - overall_start) * 1000
            logger.error(
                f"[BENCHMARK] ProductService.get_product_by_urn: "
                f"FAILED | "
                f"urn='{urn}' | "
                f"error={str(e)} | "
                f"total={total_elapsed_ms:.2f}ms"
            )
            raise

    async def get_product_metadata(
        self, user: AuthenticatedUser, organization_id: str, product_uuid: str, use_warehouse: bool = True
    ) -> ProductMetadata:
        """Get product metadata"""
        overall_start = time.time()

        try:
            # Use warehouse if available
            if use_warehouse and self.warehouse_service:
                logger.info(
                    f"[BENCHMARK] ProductService.get_product_metadata: "
                    f"Attempting warehouse query for uuid '{product_uuid}'"
                )

                warehouse_start = time.time()
                warehouse_metadata = await self.warehouse_service.get_product_metadata(product_uuid)
                warehouse_elapsed_ms = (time.time() - warehouse_start) * 1000

                if warehouse_metadata:
                    result = ProductMetadata.model_validate(warehouse_metadata.metadata_data)
                    total_elapsed_ms = (time.time() - overall_start) * 1000

                    logger.info(
                        f"[BENCHMARK] ProductService.get_product_metadata: "
                        f"SUCCESS via WAREHOUSE | "
                        f"uuid='{product_uuid}' | "
                        f"warehouse_query={warehouse_elapsed_ms:.2f}ms | "
                        f"total={total_elapsed_ms:.2f}ms"
                    )
                    return result

                logger.warning(
                    f"[BENCHMARK] ProductService.get_product_metadata: "
                    f"Metadata not in warehouse, falling back to NATS | "
                    f"uuid='{product_uuid}' | "
                    f"warehouse_query={warehouse_elapsed_ms:.2f}ms"
                )

            # Fallback to NATS
            logger.info(
                f"[BENCHMARK] ProductService.get_product_metadata: "
                f"Attempting NATS query for uuid '{product_uuid}'"
            )

            nats_start = time.time()
            result = await self.nats_service.get_product_metadata(
                user=user, organization_id=organization_id, product_uuid=product_uuid
            )
            nats_elapsed_ms = (time.time() - nats_start) * 1000
            total_elapsed_ms = (time.time() - overall_start) * 1000

            logger.info(
                f"[BENCHMARK] ProductService.get_product_metadata: "
                f"SUCCESS via NATS | "
                f"uuid='{product_uuid}' | "
                f"nats_query={nats_elapsed_ms:.2f}ms | "
                f"total={total_elapsed_ms:.2f}ms"
            )
            return result

        except Exception as e:
            total_elapsed_ms = (time.time() - overall_start) * 1000
            logger.error(
                f"[BENCHMARK] ProductService.get_product_metadata: "
                f"FAILED | "
                f"uuid='{product_uuid}' | "
                f"error={str(e)} | "
                f"total={total_elapsed_ms:.2f}ms"
            )
            raise

    async def get_all_metadata_by_organization(
        self, organization_id: str
    ) -> dict[str, ProductMetadata]:
        """
        Get all product metadata for an organization in one query.

        Args:
            organization_id: Organization ID

        Returns:
            Dict mapping product_uuid to ProductMetadata
        """
        overall_start = time.time()

        try:
            if self.warehouse_service:
                logger.info(
                    f"[BENCHMARK] ProductService.get_all_metadata_by_organization: "
                    f"Fetching all metadata for org '{organization_id}'"
                )

                warehouse_start = time.time()
                metadata_dict = await self.warehouse_service.get_all_metadata_by_organization(
                    organization_id=organization_id
                )
                warehouse_elapsed_ms = (time.time() - warehouse_start) * 1000

                # Convert to ProductMetadata
                convert_start = time.time()
                result = {
                    uuid: ProductMetadata.model_validate(m.metadata_data)
                    for uuid, m in metadata_dict.items()
                }
                convert_elapsed_ms = (time.time() - convert_start) * 1000

                total_elapsed_ms = (time.time() - overall_start) * 1000

                logger.info(
                    f"[BENCHMARK] ProductService.get_all_metadata_by_organization: "
                    f"SUCCESS | org='{organization_id}' | count={len(result)} | "
                    f"warehouse_query={warehouse_elapsed_ms:.2f}ms | "
                    f"model_conversion={convert_elapsed_ms:.2f}ms | "
                    f"total={total_elapsed_ms:.2f}ms"
                )
                return result

            # Fallback: return empty dict if no warehouse
            logger.warning(
                f"[BENCHMARK] ProductService.get_all_metadata_by_organization: "
                f"No warehouse service available for org '{organization_id}'"
            )
            return {}

        except Exception as e:
            total_elapsed_ms = (time.time() - overall_start) * 1000
            logger.error(
                f"[BENCHMARK] ProductService.get_all_metadata_by_organization: "
                f"FAILED | org='{organization_id}' | error={str(e)} | "
                f"total={total_elapsed_ms:.2f}ms"
            )
            raise
