from datetime import datetime, UTC
from typing import Generic, List, Optional, TypeVar

from pydantic import Field, field_serializer
from sqlmodel import SQLModel

from src.utils.utils import serialize_datetime

T = TypeVar("T")


def get_current_datetime() -> datetime:
    """Get current datetime for default values (UTC timezone-naive for DB compatibility)"""
    return datetime.now(UTC).replace(tzinfo=None)


class TimestampMixin:
    """Mixin for timestamp fields with serialization"""

    created_at: datetime = Field(default_factory=get_current_datetime)
    updated_at: datetime = Field(
        default_factory=get_current_datetime,
        # sa_column_kwargs={"onupdate": get_current_datetime},
    )

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return serialize_datetime(value)

    @field_serializer("updated_at")
    def serialize_updated_at(self, value: datetime) -> str:
        return serialize_datetime(value)


class OrganizationMixin:
    """Mixin for organization-related fields"""

    organization_id: int = Field(foreign_key="organization.id")


class OwnerMixin:
    """Mixin for owner-related fields"""

    owner_id: int = Field(foreign_key="user.id")


class IDMixin:
    """Mixin for ID fields"""

    id: int = Field(primary_key=True)


class PaginationInfo(SQLModel):
    """Standard pagination information for API responses"""

    page: int = Field(ge=1, description="Current page number (1-based)")
    page_size: int = Field(ge=1, le=1000, description="Number of items per page")
    total_pages: int = Field(ge=0, description="Total number of pages")
    total_count: int = Field(ge=0, description="Total number of items across all pages")
    has_next: bool = Field(description="Whether there is a next page")
    has_previous: bool = Field(description="Whether there is a previous page")
    next_page: Optional[int] = Field(
        None, ge=1, description="Next page number if available"
    )
    previous_page: Optional[int] = Field(
        None, ge=1, description="Previous page number if available"
    )

    start_index: int = Field(
        description="Index of the first item on the current page (0-based)"
    )
    end_index: int = Field(
        description="Index of the last item on the current page (0-based)"
    )

    @classmethod
    def create(
        cls,
        page: int,
        page_size: int,
        total_count: int,
    ) -> "PaginationInfo":
        """Create a PaginationInfo instance with computed fields"""
        total_pages = (
            (total_count + page_size - 1) // page_size if total_count > 0 else 0
        )
        has_next = page < total_pages
        has_previous = page > 1
        next_page = page + 1 if has_next else None
        previous_page = page - 1 if has_previous else None

        start_index = (page - 1) * page_size
        end_index = min(start_index + page_size, total_count)

        return cls(
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            total_count=total_count,
            has_next=has_next,
            has_previous=has_previous,
            next_page=next_page,
            previous_page=previous_page,
            start_index=start_index,
            end_index=end_index,
        )


class PaginatedResponse(SQLModel, Generic[T]):
    """Generic paginated response wrapper for any data type"""

    data: List[T] = Field(description="List of items for the current page")
    pagination: PaginationInfo = Field(description="Pagination information")

    @classmethod
    def create(
        cls,
        data: List[T],
        page: int,
        page_size: int,
        total_count: int,
    ) -> "PaginatedResponse[T]":
        """Create a PaginatedResponse instance with computed pagination"""
        pagination = PaginationInfo.create(page, page_size, total_count)
        return cls(data=data, pagination=pagination)
