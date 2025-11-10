import logging
import time
from typing import List, Optional

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.sql_metrics_tile import MetricTile
from ..models.sql_tiles import Tile, TileCreate, TileUpdate
from .service_cache import CacheService

logger = logging.getLogger(__name__)


class TileService:
    """Service for managing tiles"""

    def __init__(self, session: AsyncSession, enable_cache: bool = True):
        self.session = session
        self.cache_service = CacheService(session) if enable_cache else None
        # Cache TTL in seconds
        self.tile_cache_ttl = 300  # 5 minutes for individual tiles
        self.list_cache_ttl = 180  # 3 minutes for lists

    async def create(self, tile_data: TileCreate) -> Tile:
        """Create a new tile"""
        try:
            tile = Tile(**tile_data.model_dump())
            self.session.add(tile)
            await self.session.commit()
            await self.session.refresh(tile)
            logger.info(
                f"Created tile {tile.id} in organization {tile.organization_id}"
            )
            return tile
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to create tile: {e}")
            raise

    async def get_by_id(self, tile_id: int) -> Optional[Tile]:
        """Get a tile by ID with relationships loaded"""
        try:
            statement = (
                select(Tile)
                .options(
                    selectinload(Tile.organization),
                    selectinload(Tile.owner),
                    selectinload(Tile.dashboards),
                )
                .where(Tile.id == tile_id)
            )
            result = await self.session.execute(statement)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get tile {tile_id}: {e}")
            raise

    async def get_by_organization(
        self, organization_id: int, skip: int = 0, limit: int = 100
    ) -> List[Tile]:
        """Get tiles by organization with pagination"""
        start_time = time.time()
        try:
            statement = (
                select(Tile)
                .options(selectinload(Tile.organization), selectinload(Tile.owner))
                .where(Tile.organization_id == organization_id)
                .offset(skip)
                .limit(limit)
                .order_by(Tile.created_at.desc())
            )
            result = await self.session.execute(statement)
            tiles = result.scalars().all()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"get_by_organization(org_id={organization_id}, skip={skip}, limit={limit}) "
                f"took {elapsed_ms:.2f}ms, returned {len(tiles)} tiles"
            )
            return tiles
        except Exception as e:
            logger.error(f"Failed to get tiles for organization {organization_id}: {e}")
            raise

    async def count_by_organization(self, organization_id: int) -> int:
        """Count tiles in an organization"""
        start_time = time.time()
        try:
            statement = select(func.count(Tile.id)).where(
                Tile.organization_id == organization_id
            )
            result = await self.session.execute(statement)
            count = result.scalar_one()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"count_by_organization(org_id={organization_id}) took {elapsed_ms:.2f}ms, count={count}"
            )
            return count
        except Exception as e:
            logger.error(
                f"Failed to count tiles for organization {organization_id}: {e}"
            )
            raise

    async def update(self, tile_id: int, tile_data: TileUpdate) -> Optional[Tile]:
        """Update a tile"""
        try:
            # Get only the fields that are not None
            update_data = {
                k: v for k, v in tile_data.model_dump().items() if v is not None
            }

            if not update_data:
                logger.warning(f"No fields to update for tile {tile_id}")
                return await self.get_by_id(tile_id)

            statement = (
                update(Tile)
                .where(Tile.id == tile_id)
                .values(**update_data)
                .returning(Tile)
            )
            result = await self.session.execute(statement)
            await self.session.commit()

            updated_tile = result.scalar_one_or_none()
            if updated_tile:
                logger.info(f"Updated tile {tile_id}")
                return await self.get_by_id(tile_id)
            return None
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to update tile {tile_id}: {e}")
            raise

    async def delete(self, tile_id: int) -> bool:
        """Delete a tile"""
        try:
            # First delete all DashboardTile associations for this tile
            from src.models.sql_dashboards_tiles import DashboardTile

            dashboard_tile_statement = delete(DashboardTile).where(
                DashboardTile.tile_id == tile_id
            )
            await self.session.execute(dashboard_tile_statement)
            logger.debug(f"Deleted DashboardTile associations for tile {tile_id}")

            # Then delete MetricTile associations for this tile
            from src.models.sql_metrics_tile import MetricTile

            metric_tile_statement = delete(MetricTile).where(
                MetricTile.tile_id == tile_id
            )
            await self.session.execute(metric_tile_statement)
            logger.debug(f"Deleted MetricTile associations for tile {tile_id}")

            # Finally delete the tile itself
            statement = delete(Tile).where(Tile.id == tile_id)
            result = await self.session.execute(statement)
            await self.session.commit()

            deleted_rows = result.rowcount
            if deleted_rows > 0:
                logger.info(f"Deleted tile {tile_id}")
                return True
            return False
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to delete tile {tile_id}: {e}")
            raise

    async def get_by_owner(self, owner_id: int, organization_id: int) -> List[Tile]:
        """Get tiles by owner in a specific organization"""
        try:
            statement = (
                select(Tile)
                .options(selectinload(Tile.organization), selectinload(Tile.owner))
                .where(
                    Tile.owner_id == owner_id, Tile.organization_id == organization_id
                )
                .order_by(Tile.created_at.desc())
            )
            result = await self.session.execute(statement)
            return result.scalars().all()
        except Exception as e:
            logger.error(
                f"Failed to get tiles for owner {owner_id} in "
                f"organization {organization_id}: {e}"
            )
            raise

    async def search_by_name(
        self, name: str, organization_id: int, skip: int = 0, limit: int = 100
    ) -> List[Tile]:
        """Search tiles by name in an organization"""
        try:
            statement = (
                select(Tile)
                .options(selectinload(Tile.organization), selectinload(Tile.owner))
                .where(
                    Tile.organization_id == organization_id,
                    Tile.name.ilike(f"%{name}%"),
                )
                .offset(skip)
                .limit(limit)
                .order_by(Tile.created_at.desc())
            )
            result = await self.session.execute(statement)
            return result.scalars().all()
        except Exception as e:
            logger.error(
                f"Failed to search tiles by name '{name}' in "
                f"organization {organization_id}: {e}"
            )
            raise

    async def get_by_dashboard_id(self, dashboard_id: int) -> List[Tile]:
        """Get all tiles used in a specific dashboard"""
        try:
            from ..models.sql_dashboards_tiles import DashboardTile

            statement = (
                select(Tile)
                .options(selectinload(Tile.organization), selectinload(Tile.owner))
                .join(DashboardTile, Tile.id == DashboardTile.tile_id)
                .where(DashboardTile.dashboard_id == dashboard_id)
                .order_by(Tile.created_at.desc())
            )
            result = await self.session.execute(statement)
            return result.scalars().all()
        except Exception as e:
            logger.error(f"Failed to get tiles for dashboard {dashboard_id}: {e}")
            raise

    async def get_by_id_with_metrics(
        self, tile_id: int, user_id: Optional[int] = None, use_cache: bool = True
    ) -> Optional[Tile]:
        """Get a tile by ID with metrics loaded, ordered by metric order

        Args:
            tile_id: ID of the tile to retrieve
            user_id: Optional user ID for cache isolation
            use_cache: Whether to use caching (default True)
        """
        start_time = time.time()
        cache_key = f"tile_with_metrics_{tile_id}"

        try:
            # Try cache first if enabled and user_id provided
            if use_cache and self.cache_service and user_id:
                cached_tile = await self.cache_service.get_cached_data(user_id, cache_key)
                if cached_tile:
                    elapsed_ms = (time.time() - start_time) * 1000
                    logger.info(
                        f"get_by_id_with_metrics(tile_id={tile_id}) CACHE HIT in {elapsed_ms:.2f}ms"
                    )
                    return cached_tile

            # Cache miss or disabled - fetch from database
            # First, get the tile with basic relationships
            statement = (
                select(Tile)
                .options(
                    selectinload(Tile.organization),
                    selectinload(Tile.owner),
                    selectinload(Tile.dashboards),
                )
                .where(Tile.id == tile_id)
            )
            result = await self.session.execute(statement)
            tile = result.scalar_one_or_none()

            if tile:
                # Separately load metrics ordered by MetricTile.order using SQL
                metric_tiles_statement = (
                    select(MetricTile)
                    .options(selectinload(MetricTile.metric))
                    .where(MetricTile.tile_id == tile_id)
                    .order_by(MetricTile.order.asc())  # Order in SQL, not Python
                )
                metric_tiles_result = await self.session.execute(metric_tiles_statement)
                metric_tiles_list = list(metric_tiles_result.scalars().all())

                # Use object.__setattr__ to avoid triggering SQLAlchemy's descriptor
                object.__setattr__(tile, 'metrics', metric_tiles_list)

                # Cache the result if enabled and user_id provided
                if use_cache and self.cache_service and user_id:
                    await self.cache_service.set_cached_data(
                        user_id, cache_key, tile, ttl=self.tile_cache_ttl
                    )

            elapsed_ms = (time.time() - start_time) * 1000
            metric_count = len(tile.metrics) if tile and tile.metrics else 0
            cache_status = "MISS" if use_cache else "DISABLED"
            logger.info(
                f"get_by_id_with_metrics(tile_id={tile_id}) {cache_status} took {elapsed_ms:.2f}ms, "
                f"found={'yes' if tile else 'no'}, metrics={metric_count}"
            )
            return tile
        except Exception as e:
            logger.error(f"Failed to get tile {tile_id} with metrics: {e}")
            raise

    async def associate_metric(self, tile_id: int, metric_id: int) -> bool:
        """Associate a metric with a tile"""
        try:
            from ..models.sql_metrics_tile import MetricTile

            # Check if association already exists
            statement = select(MetricTile).where(
                MetricTile.tile_id == tile_id, MetricTile.metric_id == metric_id
            )
            result = await self.session.execute(statement)
            existing_association = result.scalar_one_or_none()

            if existing_association:
                logger.warning(
                    f"Metric {metric_id} already associated with tile {tile_id}"
                )
                return False

            # Get the next order number for this tile
            max_order_stmt = (
                select(MetricTile.order)
                .where(MetricTile.tile_id == tile_id)
                .order_by(MetricTile.order.desc())
                .limit(1)
            )
            max_order_result = await self.session.execute(max_order_stmt)
            max_order = max_order_result.scalar_one_or_none()
            next_order = (max_order + 1) if max_order is not None else 0

            # Create new association with order
            metric_tile = MetricTile(
                tile_id=tile_id, metric_id=metric_id, order=next_order
            )
            self.session.add(metric_tile)
            await self.session.commit()

            logger.info(
                f"Associated metric {metric_id} with tile {tile_id} "
                f"at order {next_order}"
            )
            return True
        except Exception as e:
            await self.session.rollback()
            logger.error(
                f"Failed to associate metric {metric_id} with tile {tile_id}: {e}"
            )
            raise

    async def remove_metric_association(self, tile_id: int, metric_id: int) -> bool:
        """Remove association between a metric and a tile"""
        try:
            from ..models.sql_metrics_tile import MetricTile

            statement = delete(MetricTile).where(
                MetricTile.tile_id == tile_id, MetricTile.metric_id == metric_id
            )
            result = await self.session.execute(statement)
            await self.session.commit()

            deleted_rows = result.rowcount
            if deleted_rows > 0:
                logger.info(
                    f"Removed association between metric {metric_id} and tile {tile_id}"
                )
                return True
            else:
                logger.warning(
                    f"No association found between metric {metric_id} and tile "
                    f"{tile_id}"
                )
                return False
        except Exception as e:
            await self.session.rollback()
            logger.error(
                f"Failed to remove association between metric {metric_id} and tile "
                f"{tile_id}: {e}"
            )
            raise

    async def update_metric_orders(
        self, tile_id: int, metric_orders: List[dict]
    ) -> List[int]:
        """Update the order of metrics in a tile and return ordered IDs"""
        try:
            from ..models.sql_metrics_tile import MetricTile

            # Validate that all metrics belong to the tile
            existing_metrics_stmt = select(MetricTile).where(
                MetricTile.tile_id == tile_id
            )
            result = await self.session.execute(existing_metrics_stmt)
            existing_metrics = result.scalars().all()
            existing_metric_ids = {mt.metric_id for mt in existing_metrics}

            # Check if all provided metric IDs exist in the tile
            provided_metric_ids = {mo["metric_id"] for mo in metric_orders}
            if not provided_metric_ids.issubset(existing_metric_ids):
                invalid_ids = provided_metric_ids - existing_metric_ids
                logger.warning(f"Invalid metric IDs for tile {tile_id}: {invalid_ids}")
                return []

            # Update the orders
            for metric_order in metric_orders:
                metric_id = metric_order["metric_id"]
                new_order = metric_order["order"]

                update_stmt = (
                    update(MetricTile)
                    .where(
                        MetricTile.tile_id == tile_id, MetricTile.metric_id == metric_id
                    )
                    .values(order=new_order)
                )
                await self.session.execute(update_stmt)

            await self.session.commit()

            # Get the final ordered list of metric IDs
            final_order_stmt = (
                select(MetricTile.metric_id)
                .where(MetricTile.tile_id == tile_id)
                .order_by(MetricTile.order.asc())
            )
            final_result = await self.session.execute(final_order_stmt)
            ordered_metric_ids = list(final_result.scalars().all())

            logger.info(f"Updated metric orders for tile {tile_id}")
            return ordered_metric_ids

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to update metric orders for tile {tile_id}: {e}")
            raise
