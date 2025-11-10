import logging
import time
from typing import List, Optional

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.sql_metrics import Metric, MetricCreate, MetricUpdate

logger = logging.getLogger(__name__)


class MetricService:
    """Service for managing metrics"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, metric_data: MetricCreate) -> Metric:
        """Create a new metric"""
        try:
            metric = Metric(**metric_data.model_dump())
            self.session.add(metric)
            await self.session.commit()
            await self.session.refresh(metric)
            logger.info(f"Created metric {metric.id} for owner {metric.owner_id}")
            return metric
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to create metric: {e}")
            raise

    async def get_by_id(self, metric_id: int) -> Optional[Metric]:
        """Get a metric by ID with relationships loaded"""
        start_time = time.time()
        try:
            statement = (
                select(Metric)
                .options(
                    selectinload(Metric.owner),  # type: ignore
                    selectinload(Metric.tiles),  # type: ignore
                )
                .where(Metric.id == metric_id)  # type: ignore
            )
            result = await self.session.execute(statement)
            metric = result.scalar_one_or_none()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"get_by_id(metric_id={metric_id}) took {elapsed_ms:.2f}ms, "
                f"found={'yes' if metric else 'no'}"
            )
            return metric
        except Exception as e:
            logger.error(f"Failed to get metric {metric_id}: {e}")
            raise

    async def get_by_owner(
        self, owner_id: int, skip: int = 0, limit: int = 100
    ) -> List[Metric]:
        """Get metrics by owner with pagination"""
        start_time = time.time()
        try:
            statement = (
                select(Metric)
                .options(
                    selectinload(Metric.owner),  # type: ignore
                    selectinload(Metric.tiles),  # type: ignore
                )
                .where(Metric.owner_id == owner_id)  # type: ignore
                .offset(skip)
                .limit(limit)
                .order_by(Metric.created_at.desc())  # type: ignore
            )
            result = await self.session.execute(statement)
            metrics = list(result.scalars().all())

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"get_by_owner(owner_id={owner_id}, skip={skip}, limit={limit}) "
                f"took {elapsed_ms:.2f}ms, returned {len(metrics)} metrics"
            )
            return metrics
        except Exception as e:
            logger.error(f"Failed to get metrics for owner {owner_id}: {e}")
            raise

    async def count_by_owner(self, owner_id: int) -> int:
        """Count metrics for an owner"""
        start_time = time.time()
        try:
            statement = select(func.count(Metric.id)).where(
                Metric.owner_id == owner_id  # type: ignore
            )
            result = await self.session.execute(statement)
            count = result.scalar_one()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(
                f"count_by_owner(owner_id={owner_id}) took {elapsed_ms:.2f}ms, count={count}"
            )
            return count
        except Exception as e:
            logger.error(f"Failed to count metrics for owner {owner_id}: {e}")
            raise

    async def update(
        self, metric_id: int, metric_data: MetricUpdate
    ) -> Optional[Metric]:
        """Update a metric"""
        try:
            # Get only the fields that are not None
            update_data = {
                k: v for k, v in metric_data.model_dump().items() if v is not None
            }

            if not update_data:
                logger.warning(f"No fields to update for metric {metric_id}")
                return await self.get_by_id(metric_id)

            statement = (
                update(Metric)
                .where(Metric.id == metric_id)  # type: ignore
                .values(**update_data)
                .returning(Metric)
            )
            result = await self.session.execute(statement)
            updated_metric = result.scalar_one_or_none()

            if updated_metric:
                await self.session.commit()
                logger.info(f"Updated metric {metric_id}")
                return await self.get_by_id(metric_id)
            else:
                logger.warning(f"Metric {metric_id} not found for update")
                return None
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to update metric {metric_id}: {e}")
            raise

    async def delete(self, metric_id: int) -> bool:
        """Delete a metric"""
        try:
            metric = await self.get_by_id(metric_id)
            if not metric:
                logger.warning(f"Metric {metric_id} not found for deletion")
                return False

            await self.session.delete(metric)
            await self.session.commit()
            logger.info(f"Deleted metric {metric_id}")
            return True
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to delete metric {metric_id}: {e}")
            raise

    async def get_all(self, skip: int = 0, limit: int = 100) -> List[Metric]:
        """Get all metrics with pagination"""
        try:
            statement = (
                select(Metric)
                .options(
                    selectinload(Metric.owner),  # type: ignore
                    selectinload(Metric.tiles),  # type: ignore
                )
                .offset(skip)
                .limit(limit)
                .order_by(Metric.created_at.desc())  # type: ignore
            )
            result = await self.session.execute(statement)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"Failed to get all metrics: {e}")
            raise

    async def count_all(self) -> int:
        """Count all metrics"""
        start_time = time.time()
        try:
            statement = select(func.count(Metric.id))
            result = await self.session.execute(statement)
            count = result.scalar_one()

            elapsed_ms = (time.time() - start_time) * 1000
            logger.info(f"count_all() took {elapsed_ms:.2f}ms, count={count}")
            return count
        except Exception as e:
            logger.error(f"Failed to count all metrics: {e}")
            raise

    async def find_by_name(
        self, name: str, owner_id: Optional[int] = None
    ) -> List[Metric]:
        """Find metrics by name, optionally filtered by owner"""
        try:
            statement = select(Metric).where(
                Metric.name.ilike(f"%{name}%")  # type: ignore
            )
            if owner_id:
                statement = statement.where(Metric.owner_id == owner_id)  # type: ignore

            result = await self.session.execute(statement)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"Failed to find metrics by name {name}: {e}")
            raise

    async def find_by_type(
        self, metric_type: str, owner_id: Optional[int] = None
    ) -> List[Metric]:
        """Find metrics by type, optionally filtered by owner"""
        try:
            statement = select(Metric).where(Metric.type == metric_type)  # type: ignore
            if owner_id:
                statement = statement.where(Metric.owner_id == owner_id)  # type: ignore

            result = await self.session.execute(statement)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"Failed to find metrics by type {metric_type}: {e}")
            raise
