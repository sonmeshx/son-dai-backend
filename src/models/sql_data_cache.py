from datetime import datetime
from typing import Any, Dict, Optional

from sqlmodel import JSON, Column, Field, SQLModel

from src.models.common import TimestampMixin


class DataCache(SQLModel, TimestampMixin, table=True):
    """Cache for generic data with user isolation"""

    __tablename__ = "metric_cache"

    id: Optional[int] = Field(default=None, primary_key=True)
    cache_key: str = Field(index=True, description="Unique cache key for the data")
    user_id: int = Field(
        foreign_key="user.id", description="ID of the user who owns this cache entry"
    )
    query_hash: str = Field(
        index=True, description="Hash of the cached data for integrity"
    )
    result_data: Dict[str, Any] = Field(
        sa_column=Column(JSON), description="Cached data blob"
    )
    expires_at: datetime = Field(index=True, description="When the cache entry expires")
    last_accessed: datetime = Field(
        default_factory=datetime.now,
        description="When the cache entry was last accessed",
    )
    updated_at: datetime = Field(
        default_factory=datetime.now,
        description="When the cache entry was last updated",
    )
    access_count: int = Field(
        default=0, description="Number of times this cache entry was accessed"
    )


class DataCacheCreate(SQLModel):
    """Model for creating a new cache entry"""

    cache_key: str
    user_id: int
    query_hash: str
    result_data: Dict[str, Any]
    expires_at: datetime


class DataCacheUpdate(SQLModel):
    """Model for updating a cache entry"""

    last_accessed: Optional[datetime] = None
    access_count: Optional[int] = None


class DataCacheResponse(SQLModel):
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
