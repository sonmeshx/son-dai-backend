from foundation.models.dataproductentitywithowner import DataProductEntityWithOwner
from pydantic import BaseModel
from sqlmodel import Field

from src.models.common import PaginationInfo


class Product(DataProductEntityWithOwner):
    pass


# Specific paginated response model for OpenAPI generation
class ProductPaginatedResponse(BaseModel):
    """Paginated response for products"""

    data: list["Product"] = Field(description="List of products for the current page")
    pagination: PaginationInfo = Field(description="Pagination information")

    @classmethod
    def create(
        cls,
        data: list["Product"],
        page: int,
        page_size: int,
        total_count: int,
    ) -> "ProductPaginatedResponse":
        """Create a ProductPaginatedResponse instance with computed pagination"""
        pagination = PaginationInfo.create(page, page_size, total_count)
        return cls(data=data, pagination=pagination)
