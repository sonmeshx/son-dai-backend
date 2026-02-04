import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.sql_data_cache import DataCache
from ..models.sql_metric_value import MetricValue

logger = logging.getLogger(__name__)


class CacheService:
    """Service for managing generic data caching with user isolation.

    This service provides a simple interface for caching data blobs:
    - Store data with user_id, key, and data blob
    - Retrieve data by user_id and key
    - Automatic TTL and expiration handling
    - User isolation (users can only access their own cached data)
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.default_ttl = 3600  # 1 hour default TTL

    def _generate_cache_key(self, user_id: int, key: str) -> str:
        """Generate a cache key that includes user_id for isolation"""
        return f"user_{user_id}_{key}"

    def _serialize_data(self, data: Any) -> Any:
        """Serialize data for JSON storage, handling MetricValue objects"""
        if isinstance(data, MetricValue):
            return data.to_dict()
        elif isinstance(data, dict):
            # Recursively serialize dict values that might contain MetricValue objects
            return {k: self._serialize_data(v) for k, v in data.items()}
        elif isinstance(data, list):
            # Recursively serialize list items that might contain MetricValue objects
            return [self._serialize_data(item) for item in data]
        else:
            return data

    def _deserialize_data(self, data: Any) -> Any:
        """Deserialize data from JSON storage, handling MetricValue objects"""
        if isinstance(data, dict) and "value" in data and len(data) == 1:
            # This looks like a serialized MetricValue
            try:
                return MetricValue.from_dict(data)
            except Exception:
                # If it fails to deserialize as MetricValue, return as dict
                return data
        elif isinstance(data, dict):
            # Recursively deserialize dict values
            return {k: self._deserialize_data(v) for k, v in data.items()}
        elif isinstance(data, list):
            # Recursively deserialize list items
            return [self._deserialize_data(item) for item in data]
        else:
            return data

    async def get_cached_data(self, user_id: int, key: str) -> Optional[Any]:
        """Get cached data for a user and key"""
        try:
            cache_key = self._generate_cache_key(user_id, key)
            current_time = datetime.now(timezone.utc)

            # Check if cache entry exists and is not expired
            statement = select(DataCache).where(
                DataCache.cache_key == cache_key,
                DataCache.user_id == user_id,
                DataCache.expires_at > current_time,
            )

            result = await self.session.execute(statement)
            cache_entry = result.scalar_one_or_none()

            if cache_entry and cache_entry.id is not None:
                # Update access statistics
                await self._update_cache_access(cache_entry.id)
                logger.info(f"Cache hit for user {user_id}, key {key}")
                # Deserialize the data before returning
                return self._deserialize_data(cache_entry.result_data)
            else:
                logger.info(f"Cache miss for user {user_id}, key {key}")
                return None

        except Exception as e:
            logger.error(
                f"Error getting cached data for user {user_id}, key {key}: {e}"
            )
            return None

    async def set_cached_data(
        self,
        user_id: int,
        key: str,
        data: Any,
        ttl: Optional[int] = None,
    ) -> bool:
        """Cache data for a user with a specific key"""
        try:
            if ttl is None:
                ttl = self.default_ttl

            cache_key = self._generate_cache_key(user_id, key)
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)

            # Serialize data before storing
            serialized_data = self._serialize_data(data)

            # First, try to update existing entry
            existing_statement = select(DataCache).where(
                DataCache.cache_key == cache_key,
                DataCache.user_id == user_id,
            )
            existing_result = await self.session.execute(existing_statement)
            existing_entry = existing_result.scalar_one_or_none()

            if existing_entry:
                # Update existing entry
                update_statement = (
                    update(DataCache)
                    .where(DataCache.id == existing_entry.id)
                    .values(
                        result_data=serialized_data,
                        expires_at=expires_at,
                        last_accessed=datetime.now(timezone.utc),
                    )
                )
                await self.session.execute(update_statement)
                cache_entry = existing_entry
            else:
                # Create new entry
                cache_entry = DataCache(
                    cache_key=cache_key,
                    user_id=user_id,
                    result_data=serialized_data,
                    expires_at=expires_at,
                )
                self.session.add(cache_entry)

            await self.session.commit()
            await self.session.refresh(cache_entry)
            logger.info(f"Cached data for user {user_id}, key {key} with TTL {ttl}s")
            return True

        except Exception as e:
            logger.error(f"Error caching data for user {user_id}, key {key}: {e}")
            await self.session.rollback()
            raise Exception(f"Error caching data for user {user_id}, key {key}: {e}")

    async def _update_cache_access(self, cache_id: int) -> None:
        """Update cache access statistics"""
        try:
            current_time = datetime.now(timezone.utc)
            statement = (
                update(DataCache)
                .where(DataCache.id == cache_id)
                .values(
                    last_accessed=current_time,
                    access_count=DataCache.access_count + 1,
                )
            )
            await self.session.execute(statement)
            await self.session.commit()

        except Exception as e:
            raise e

    async def invalidate_user_cache(
        self, user_id: int, key: Optional[str] = None
    ) -> bool:
        """Invalidate cache entries for a user, optionally for a specific key"""
        try:
            if key:
                cache_key = self._generate_cache_key(user_id, key)
                statement = delete(DataCache).where(
                    DataCache.cache_key == cache_key,
                    DataCache.user_id == user_id,
                )
            else:
                statement = delete(DataCache).where(DataCache.user_id == user_id)

            result = await self.session.execute(statement)
            await self.session.commit()

            deleted_count = result.rowcount
            logger.info(
                f"Invalidated {deleted_count} cache entries for user {user_id}"
                + (f", key {key}" if key else "")
            )
            return True

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error invalidating cache for user {user_id}: {e}")
            return False

    async def cleanup_expired_cache(self) -> int:
        """Clean up expired cache entries"""
        try:
            current_time = datetime.now(timezone.utc)
            statement = delete(DataCache).where(DataCache.expires_at <= current_time)
            result = await self.session.execute(statement)
            await self.session.commit()

            deleted_count = result.rowcount
            logger.info(f"Cleaned up {deleted_count} expired cache entries")
            return deleted_count

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error cleaning up expired cache: {e}")
            return 0

    async def get_cache_stats(self, user_id: Optional[int] = None) -> Dict[str, Any]:
        """Get cache statistics, optionally filtered by user"""
        try:
            current_time = datetime.now(timezone.utc)

            # Base query
            base_statement = select(DataCache)
            if user_id:
                base_statement = base_statement.where(DataCache.user_id == user_id)

            # Count total entries
            total_result = await self.session.execute(base_statement)
            total_entries = len(total_result.scalars().all())

            # Count expired entries
            expired_statement = base_statement.where(
                DataCache.expires_at <= current_time
            )
            expired_result = await self.session.execute(expired_statement)
            expired_entries = len(expired_result.scalars().all())

            # Count valid entries
            valid_entries = total_entries - expired_entries

            return {
                "total_entries": total_entries,
                "valid_entries": valid_entries,
                "expired_entries": expired_entries,
                "cleanup_needed": expired_entries > 0,
                "user_id": user_id,
            }

        except Exception as e:
            logger.error(f"Error getting cache stats: {e}")
            return {}
