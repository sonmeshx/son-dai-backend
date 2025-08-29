from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, Optional

from sqlmodel import JSON, Column, Field, Relationship, SQLModel

if TYPE_CHECKING:
    from .sql_metrics import Metric


class MetricCache(SQLModel, table=True):
    """Cache for metric query results"""

    __tablename__ = "metric_cache"

    id: Optional[int] = Field(default=None, primary_key=True)
    cache_key: str = Field(
        unique=True, index=True, description="Unique cache key for the query"
    )
    metric_id: int = Field(
        foreign_key="metric.id", description="ID of the cached metric"
    )
    query_hash: str = Field(
        index=True, description="Hash of query parameters for cache lookup"
    )
    result_data: Dict[str, Any] = Field(
        sa_column=Column(JSON), description="Cached result data"
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow, description="When the cache entry was created"
    )
    expires_at: datetime = Field(index=True, description="When the cache entry expires")
    last_accessed: datetime = Field(
        default_factory=datetime.utcnow,
        description="When the cache entry was last accessed",
    )
    access_count: int = Field(
        default=0, description="Number of times this cache entry was accessed"
    )

    # Relationships
    metric: Optional["Metric"] = Relationship(
        back_populates="cache_entries",
        sa_relationship_kwargs={"foreign_keys": [metric_id]},
    )


class MetricCacheCreate(SQLModel):
    """Model for creating a new cache entry"""

    cache_key: str
    metric_id: int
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
    metric_id: int
    query_hash: str
    result_data: Dict[str, Any]
    created_at: datetime
    expires_at: datetime
    last_accessed: datetime
    access_count: int
