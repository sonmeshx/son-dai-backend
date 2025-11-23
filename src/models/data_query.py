from typing import Optional
from pydantic import Field
from sqlmodel import SQLModel


class CacheStats(SQLModel):
    """Response containing cache statistics"""

    total_entries: int = Field(description="Total number of cache entries")
    valid_entries: int = Field(
        description="Number of valid (non-expired) cache entries"
    )
    expired_entries: int = Field(description="Number of expired cache entries")
    cleanup_needed: bool = Field(description="Whether cleanup is needed")


class DataQueryRequest(SQLModel):
    """Request for querying data"""

    metric_id: Optional[int] = Field(default=None, description="The metric ID to query")
    sql_query: str = Field(description="The SQL query to execute")
    cached: bool = Field(default=True, description="Whether to use cached results")
