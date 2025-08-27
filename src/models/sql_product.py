from sqlmodel import Field, SQLModel

from ..models.common import PaginationInfo


# TODO: replace with API call to dai-backend
class Product(SQLModel, table=True):
    id: int = Field(primary_key=True)
    organization_id: int
    urn: str
    label: str
    description: str


# Specific paginated response model for OpenAPI generation
class ProductPaginatedResponse(SQLModel):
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
