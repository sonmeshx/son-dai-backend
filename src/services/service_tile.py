import logging
from typing import List, Optional

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.sql_tiles import Tile, TileCreate, TileUpdate

logger = logging.getLogger(__name__)


class TileService:
    """Service for managing tiles"""

    def __init__(self, session: AsyncSession):
        self.session = session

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
            return result.scalars().all()
        except Exception as e:
            logger.error(f"Failed to get tiles for organization {organization_id}: {e}")
            raise

    async def count_by_organization(self, organization_id: int) -> int:
        """Count tiles in an organization"""
        try:
            statement = select(Tile).where(Tile.organization_id == organization_id)
            result = await self.session.execute(statement)
            return len(result.scalars().all())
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
                f"Failed to search tiles by name '{name}' in organization {organization_id}: {e}"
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

    async def get_by_id_with_metrics(self, tile_id: int) -> Optional[Tile]:
        """Get a tile by ID with metrics loaded"""
        try:
            statement = (
                select(Tile)
                .options(
                    selectinload(Tile.organization),
                    selectinload(Tile.owner),
                    selectinload(Tile.dashboards),
                    selectinload(Tile.metrics).selectinload(Tile.metrics.metric),
                )
                .where(Tile.id == tile_id)
            )
            result = await self.session.execute(statement)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get tile {tile_id} with metrics: {e}")
            raise
