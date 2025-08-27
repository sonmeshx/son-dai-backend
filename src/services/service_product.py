from typing import List

from sqlalchemy.ext.asyncio import AsyncSession

from ..db.database import BaseRepository
from ..models.sql_product import Product


class ProductService(BaseRepository):
    """Repository for Product-specific database operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def get_products_by_organization(self, organization_id: int) -> List[Product]:
        """Get all products for a specific organization"""
        products = await self.find_by(Product, organization_id=organization_id)
        return [product for product in products if isinstance(product, Product)]

    async def get_product_by_id(self, product_id: int) -> Product | None:
        """Get a product by its ID"""
        products = await self.find_by(Product, id=product_id)
        product = products[0] if products else None
        return product if isinstance(product, Product) else None

    async def create_product(self, product: Product) -> Product:
        """Create a new product"""
        result = await self.add(product)
        return result if isinstance(result, Product) else product

    async def update_product(self, product: Product) -> Product:
        """Update an existing product"""
        result = await self.update(product)
        return result if isinstance(result, Product) else product

    async def delete_product(self, product_id: int) -> bool:
        """Delete a product by ID"""
        product = await self.get_product_by_id(product_id)
        if product:
            await self.delete(product)
            return True
        return False
