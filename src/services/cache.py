from typing import Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
import asyncio
import logging
from models.dashboard import MetricConfig

logger = logging.getLogger(__name__)

class MetricCache:
    """Cache for storing aggregated metric values"""
    
    def __init__(self):
        self._cache: Dict[str, Tuple[float, datetime]] = {}
        self._lock = asyncio.Lock()
    
    def _get_cache_key(self, config: MetricConfig, date: datetime) -> str:
        """Generate a unique cache key for the metric configuration and date"""
        date_str = date.strftime("%Y-%m-%d")
        table_name = config.table_config.table_name
        filters = "&".join([f"{k}={v}" for k, v in config.table_config.filters.items()]) if config.table_config.filters else ""
        
        return (
            f"{table_name}:{config.table_config.value_column}:"
            f"{config.table_config.aggregation.value}:{config.time_resolution.value}:"
            f"{date_str}:{filters}"
        )
    
    async def get(self, config: MetricConfig, date: datetime) -> Optional[float]:
        """Get a value from the cache, return None if not found or expired"""
        cache_key = self._get_cache_key(config, date)
        
        async with self._lock:
            if cache_key not in self._cache:
                return None
            
            value, expiry = self._cache[cache_key]
            
            # Check if value is expired
            if expiry < datetime.now():
                logger.debug(f"Cache expired for key: {cache_key}")
                del self._cache[cache_key]
                return None
            
            logger.debug(f"Cache hit for key: {cache_key}")
            return value
    
    async def set(self, config: MetricConfig, date: datetime, value: float, ttl_seconds: int = 3600) -> None:
        """Store a value in the cache with an expiration time"""
        cache_key = self._get_cache_key(config, date)
        expiry = datetime.now() + timedelta(seconds=ttl_seconds)
        
        async with self._lock:
            self._cache[cache_key] = (value, expiry)
            logger.debug(f"Cached value for key: {cache_key}, expires in {ttl_seconds}s")
    
    async def clear(self) -> None:
        """Clear all cached values"""
        async with self._lock:
            self._cache.clear()
            logger.info("Cache cleared")
    
    async def clear_expired(self) -> int:
        """Clear expired cache entries and return the number of entries removed"""
        now = datetime.now()
        removed = 0
        
        async with self._lock:
            # Get keys to remove (can't modify dict during iteration)
            keys_to_remove = [
                key for key, (_, expiry) in self._cache.items() 
                if expiry < now
            ]
            
            # Remove expired keys
            for key in keys_to_remove:
                del self._cache[key]
                removed += 1
        
        if removed > 0:
            logger.info(f"Cleared {removed} expired cache entries")
        
        return removed

# Global cache instance
metric_cache = MetricCache() 