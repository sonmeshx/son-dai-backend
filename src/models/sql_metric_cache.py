from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlmodel import JSON, Column, Field, SQLModel

from .common import TimestampMixin


class MetricCache(SQLModel, TimestampMixin, table=True):
    """Cache for generic data with user isolation"""

    __tablename__ = "metric_cache"

    id: Optional[int] = Field(default=None, primary_key=True)
    cache_key: str = Field(index=True, description="Unique cache key for the data")
    user_id: int = Field(
        foreign_key="users.id", description="ID of the user who owns this cache entry"
    )
    query_hash: str = Field(
        index=True, description="Hash of the cached data for integrity"
    )
    result_data: Dict[str, Any] = Field(
        sa_column=Column(JSON), description="Cached data blob"
    )
    expires_at: datetime = Field(index=True, description="When the cache entry expires")
    last_accessed: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="When the cache entry was last accessed",
    )
    access_count: int = Field(
        default=0, description="Number of times this cache entry was accessed"
    )


class MetricCacheCreate(SQLModel):
    """Model for creating a new cache entry"""

    cache_key: str
    user_id: int
    query_hash: str
    result_data: Dict[str, Any]
    expires_at: datetime


class MetricCacheUpdate(SQLModel):
    """Model for updating a cache entry"""

    last_accessed: Optional[datetime] = None
    access_count: Optional[int] = None


class MetricCacheResponse(SQLModel):
    """Model for cache entry API responses"""

    id: int
    cache_key: str
    user_id: int
    query_hash: str
    result_data: Dict[str, Any]
    created_at: datetime
    expires_at: datetime
    last_accessed: datetime
    access_count: int
