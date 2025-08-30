import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.sql_metric_cache import MetricCache, MetricCacheCreate

logger = logging.getLogger(__name__)


class CacheService:
    """Service for managing metric data caching"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.default_ttl = 3600  # 1 hour default TTL

    def _generate_query_hash(self, metric_id: int, params: Dict[str, Any]) -> str:
        """Generate a hash for query parameters"""
        # Create a deterministic string representation of the parameters
        param_str = json.dumps(params, sort_keys=True, default=str)
        query_str = f"{metric_id}:{param_str}"
        return hashlib.sha256(query_str.encode()).hexdigest()

    def _generate_cache_key(self, metric_id: int, params: Dict[str, Any]) -> str:
        """Generate a cache key for the query"""
        query_hash = self._generate_query_hash(metric_id, params)
        return f"metric_{metric_id}_{query_hash}"

    async def get_cached_result(
        self, metric_id: int, params: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Get cached result if valid"""
        try:
            cache_key = self._generate_cache_key(metric_id, params)
            query_hash = self._generate_query_hash(metric_id, params)
            current_time = datetime.now(timezone.utc)

            # Check if cache entry exists and is not expired
            statement = select(MetricCache).where(
                MetricCache.cache_key == cache_key,
                MetricCache.query_hash == query_hash,
                MetricCache.expires_at > current_time,
            )

            result = await self.session.execute(statement)
            cache_entry = result.scalar_one_or_none()

            if cache_entry and cache_entry.id is not None:
                # Update access statistics
                await self._update_cache_access(cache_entry.id)
                logger.info(f"Cache hit for metric {metric_id}")
                return cache_entry.result_data
            else:
                logger.info(f"Cache miss for metric {metric_id}")
                return None

        except Exception as e:
            logger.error(f"Error getting cached result for metric {metric_id}: {e}")
            return None

    async def set_cached_result(
        self,
        metric_id: int,
        params: Dict[str, Any],
        result: Dict[str, Any],
        ttl: Optional[int] = None,
    ) -> bool:
        """Cache result with TTL"""
        try:
            if ttl is None:
                ttl = self.default_ttl

            cache_key = self._generate_cache_key(metric_id, params)
            query_hash = self._generate_query_hash(metric_id, params)
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)

            cache_data = MetricCacheCreate(
                cache_key=cache_key,
                metric_id=metric_id,
                query_hash=query_hash,
                result_data=result,
                expires_at=expires_at,
            )

            cache_entry = MetricCache(**cache_data.model_dump())
            self.session.add(cache_entry)
            await self.session.commit()

            logger.info(f"Cached result for metric {metric_id} with TTL {ttl}s")
            return True

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error caching result for metric {metric_id}: {e}")
            return False

    async def _update_cache_access(self, cache_id: int) -> None:
        """Update cache access statistics"""
        try:
            current_time = datetime.now(timezone.utc)
            statement = (
                update(MetricCache)
                .where(MetricCache.id == cache_id)
                .values(
                    last_accessed=current_time,
                    access_count=MetricCache.access_count + 1,
                )
            )
            await self.session.execute(statement)
            await self.session.commit()

        except Exception as e:
            logger.error(f"Error updating cache access for cache ID {cache_id}: {e}")

    async def invalidate_cache(self, metric_id: int) -> bool:
        """Invalidate all cache entries for a metric"""
        try:
            statement = delete(MetricCache).where(MetricCache.metric_id == metric_id)
            result = await self.session.execute(statement)
            await self.session.commit()

            deleted_count = result.rowcount
            logger.info(
                f"Invalidated {deleted_count} cache entries for metric {metric_id}"
            )
            return True

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error invalidating cache for metric {metric_id}: {e}")
            return False

    async def cleanup_expired_cache(self) -> int:
        """Clean up expired cache entries"""
        try:
            current_time = datetime.now(timezone.utc)
            statement = delete(MetricCache).where(
                MetricCache.expires_at <= current_time
            )
            result = await self.session.execute(statement)
            await self.session.commit()

            deleted_count = result.rowcount
            logger.info(f"Cleaned up {deleted_count} expired cache entries")
            return deleted_count

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Error cleaning up expired cache: {e}")
            return 0

    async def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        try:
            current_time = datetime.now(timezone.utc)

            # Count total entries
            total_statement = select(MetricCache)
            total_result = await self.session.execute(total_statement)
            total_entries = len(total_result.scalars().all())

            # Count expired entries
            expired_statement = select(MetricCache).where(
                MetricCache.expires_at <= current_time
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
            }

        except Exception as e:
            logger.error(f"Error getting cache stats: {e}")
            return {}
