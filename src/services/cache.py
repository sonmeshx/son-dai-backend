from typing import Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
import asyncio
import logging
from models.dashboard_models import TileConfig, TimeResolution, Filter, FilterOperator
import pickle
import json

logger = logging.getLogger(__name__)

class MetricCache:
    """Cache for storing aggregated metric values"""
    
    def __init__(self):
        self._cache: Dict[str, Tuple[Any, datetime]] = {}
        self._lock = asyncio.Lock()
    
    def _generate_cache_key(self, config: TileConfig, date: datetime) -> str:
        """Generate a cache key for a metric configuration and date"""
        # Get the basic components
        table = config.table_name
        column = config.value_column
        agg = config.aggregation
        resolution = config.time_resolution
        
        # Format filters into a stable string
        filters = []
        for column_name, filter_obj in sorted(config.filters.items()):
            filters.append(f"{column_name}:{filter_obj.operator}:{filter_obj.value}")
        filters_str = "&".join(filters) if filters else ""
        
        # Format date based on resolution
        if resolution == TimeResolution.DAY:
            date_str = date.strftime("%Y-%m-%d")
        elif resolution == TimeResolution.WEEK:
            # Get the start of the week
            start_of_week = date - timedelta(days=date.weekday())
            date_str = start_of_week.strftime("%Y-%m-%d")
        else:  # MONTH
            date_str = date.strftime("%Y-%m")
        
        # Combine all parts into a key
        key_parts = [
            table,
            column,
            str(agg),
            str(resolution),
            filters_str,
            date_str
        ]
        
        return ":".join(key_parts)
    
    async def get(self, config: TileConfig, date: datetime) -> Optional[Tuple[float, Optional[float]]]:
        """Get a value and quality score from the cache, return None if not found or expired"""
        cache_key = self._generate_cache_key(config, date)
        
        async with self._lock:
            if cache_key not in self._cache:
                return None
            
            value_tuple, expiry = self._cache[cache_key]
            
            # Check if value is expired
            if expiry < datetime.now():
                logger.debug(f"Cache expired for key: {cache_key}")
                del self._cache[cache_key]
                return None
            
            logger.debug(f"Cache hit for key: {cache_key}")
            return value_tuple
    
    async def set(self, config: TileConfig, date: datetime, value_tuple: Tuple[float, Optional[float]], ttl_seconds: int = 3600):
        """Set a value and quality score in the cache with expiry"""
        cache_key = self._generate_cache_key(config, date)
        expiry = datetime.now() + timedelta(seconds=ttl_seconds)
        
        async with self._lock:
            self._cache[cache_key] = (value_tuple, expiry)
            logger.debug(f"Cache set for key: {cache_key}, expires in {ttl_seconds} seconds")
    
    async def get_raw(self, key: str) -> Optional[Any]:
        """Get a raw value from the cache using an explicit key"""
        async with self._lock:
            if key not in self._cache:
                return None
            
            value, expiry = self._cache[key]
            
            # Check if value is expired
            if expiry < datetime.now():
                logger.debug(f"Cache expired for raw key: {key}")
                del self._cache[key]
                return None
            
            logger.debug(f"Cache hit for raw key: {key}")
            return value
    
    async def set_raw(self, key: str, value: Any, ttl_seconds: int = 3600):
        """Set a raw value in the cache with expiry using an explicit key"""
        expiry = datetime.now() + timedelta(seconds=ttl_seconds)
        
        async with self._lock:
            self._cache[key] = (value, expiry)
            logger.debug(f"Cache set for raw key: {key}, expires in {ttl_seconds} seconds")
    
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