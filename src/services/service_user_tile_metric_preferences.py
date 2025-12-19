import logging
from typing import Dict, List, Optional, Set

from sqlalchemy import and_, select

from ..db.database import DbSessionDep
from ..models.sql_metrics_tile import MetricTile
from ..models.sql_user_tile_metric_preference import (
    UserTileMetricPreference,
    UserMetricOrderResponse,
)

logger = logging.getLogger(__name__)


class UserTileMetricPreferencesService:
    """Service for managing user-specific metric ordering preferences in tiles"""

    @staticmethod
    async def get_user_metric_preferences(
        session: DbSessionDep, user_id: int, tile_id: int
    ) -> Dict[int, int]:
        """Get user's metric order preferences for a tile.

        Returns a dict mapping metric_id to display_order.
        """
        stmt = select(UserTileMetricPreference).where(
            and_(
                UserTileMetricPreference.user_id == user_id,
                UserTileMetricPreference.tile_id == tile_id,
            )
        )
        result = await session.execute(stmt)
        preferences = result.scalars().all()

        return {pref.metric_id: pref.display_order for pref in preferences}

    @staticmethod
    async def get_tile_metric_ids(
        session: DbSessionDep, tile_id: int
    ) -> Set[int]:
        """Get all metric IDs that belong to a tile."""
        stmt = select(MetricTile.metric_id).where(MetricTile.tile_id == tile_id)
        result = await session.execute(stmt)
        return set(result.scalars().all())

    @staticmethod
    async def update_metric_order(
        session: DbSessionDep,
        user_id: int,
        tile_id: int,
        metric_orders: List[dict],
    ) -> UserMetricOrderResponse:
        """Update user's metric order preferences for a tile.

        Args:
            session: Database session
            user_id: User ID
            tile_id: Tile ID
            metric_orders: List of dicts with metric_id and order keys

        Returns:
            UserMetricOrderResponse with success message and ordered metric IDs

        Raises:
            ValueError: If any metric_id doesn't belong to the tile
        """
        # Validate that all metric IDs belong to the tile
        tile_metric_ids = await UserTileMetricPreferencesService.get_tile_metric_ids(
            session, tile_id
        )
        provided_metric_ids = {mo["metric_id"] for mo in metric_orders}
        invalid_ids = provided_metric_ids - tile_metric_ids

        if invalid_ids:
            raise ValueError(
                f"Metric IDs {invalid_ids} do not belong to tile {tile_id}"
            )

        # Get existing preferences for this user and tile
        stmt = select(UserTileMetricPreference).where(
            and_(
                UserTileMetricPreference.user_id == user_id,
                UserTileMetricPreference.tile_id == tile_id,
            )
        )
        result = await session.execute(stmt)
        existing_prefs = {pref.metric_id: pref for pref in result.scalars().all()}

        # Update or create preferences for each metric
        for metric_order in metric_orders:
            metric_id = metric_order["metric_id"]
            new_order = metric_order["order"]

            if metric_id in existing_prefs:
                # Update existing preference
                pref = existing_prefs[metric_id]
                pref.display_order = new_order
                session.add(pref)
            else:
                # Create new preference
                pref = UserTileMetricPreference(
                    user_id=user_id,
                    tile_id=tile_id,
                    metric_id=metric_id,
                    display_order=new_order,
                )
                session.add(pref)

        await session.commit()

        # Get the final ordered list of metric IDs
        final_stmt = (
            select(UserTileMetricPreference.metric_id)
            .where(
                and_(
                    UserTileMetricPreference.user_id == user_id,
                    UserTileMetricPreference.tile_id == tile_id,
                )
            )
            .order_by(UserTileMetricPreference.display_order.asc())
        )
        final_result = await session.execute(final_stmt)
        ordered_metric_ids = list(final_result.scalars().all())

        logger.info(
            f"Updated metric order preferences for user {user_id}, tile {tile_id}"
        )

        return UserMetricOrderResponse(
            message=f"Successfully updated metric order preferences for tile {tile_id}",
            ordered_metric_ids=ordered_metric_ids,
        )

    @staticmethod
    async def get_ordered_metric_ids(
        session: DbSessionDep, user_id: int, tile_id: int
    ) -> List[int]:
        """Get ordered list of metric IDs for a user's tile view.

        Returns metric IDs sorted by user's display_order preference.
        """
        stmt = (
            select(UserTileMetricPreference.metric_id)
            .where(
                and_(
                    UserTileMetricPreference.user_id == user_id,
                    UserTileMetricPreference.tile_id == tile_id,
                )
            )
            .order_by(UserTileMetricPreference.display_order.asc())
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def delete_user_preferences_for_tile(
        session: DbSessionDep, user_id: int, tile_id: int
    ) -> bool:
        """Delete all user metric preferences for a tile.

        Returns True if any preferences were deleted.
        """
        stmt = select(UserTileMetricPreference).where(
            and_(
                UserTileMetricPreference.user_id == user_id,
                UserTileMetricPreference.tile_id == tile_id,
            )
        )
        result = await session.execute(stmt)
        preferences = result.scalars().all()

        if preferences:
            for pref in preferences:
                await session.delete(pref)
            await session.commit()
            logger.info(
                f"Deleted {len(preferences)} metric preferences for "
                f"user {user_id}, tile {tile_id}"
            )
            return True

        return False
