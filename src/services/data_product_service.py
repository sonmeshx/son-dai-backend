import logging
from typing import List, Optional
from postgres.product import get_all_products_by_mesh_id, get_products_for_tables
from services.postgres_service import postgres_service
from models.data import Product

logger = logging.getLogger(__name__)

class DataProductService:
    """Service for retrieving and managing data products"""
    
    async def get_all_products(self) -> List[Product]:
        """
        Get all data products
        
        Returns:
            List of Product objects
        """
        # Get the pool with proper initialization
        pool = await postgres_service.pool
        
        async with pool.acquire() as conn:
            try:
                products = await get_all_products_by_mesh_id(conn)
                return products
            except Exception as e:
                logger.error(f"Error getting all products: {e}")
                return []
    
    async def get_product_by_name(self, product_name: str) -> Optional[Product]:
        """
        Get a data product by name
        
        Args:
            product_name: Name of the product
            
        Returns:
            Product object if found, None otherwise
        """
        products = await self.get_all_products()
        
        # Try exact match first
        for product in products:
            if product.name == product_name:
                return product
                
        # Try case-insensitive match
        for product in products:
            if product.name.lower() == product_name.lower():
                return product
        
        # Try partial match
        for product in products:
            if product_name.lower() in product.name.lower():
                return product
                
        return None
    
    async def get_product_by_table(self, table_name: str) -> Optional[Product]:
        """
        Get a data product by table name
        
        Args:
            table_name: Name of the table
            
        Returns:
            Product object if found, None otherwise
        """
        # Get the pool with proper initialization
        pool = await postgres_service.pool
        
        async with pool.acquire() as conn:
            try:
                products = await get_products_for_tables(conn, [table_name])
                return products[0] if products else None
            except Exception as e:
                logger.error(f"Error getting product for table {table_name}: {e}")
                return None
    
    async def get_products_by_tags(self, tags: List[str]) -> List[Product]:
        """
        Get data products by tags
        
        Args:
            tags: List of tags to match
            
        Returns:
            List of Product objects with matching tags
        """
        products = await self.get_all_products()
        
        # Filter products by tags (product must have at least one matching tag)
        filtered_products = [
            product for product in products 
            if any(tag in product.tags for tag in tags)
        ]
        
        return filtered_products
        
    async def text_search_products(self, query: str, organization_ids: Optional[List[str]] = None) -> List[Product]:
        """
        Search for products using text search
        
        Args:
            query: The search query
            organization_ids: Optional list of organization IDs to filter by
            
        Returns:
            List of matching Product objects
        """
        try:
            # Get all products since they're stored in Postgres
            products = await self.get_all_products()
            
            # Filter by organization_ids if implemented for products
            if organization_ids and hasattr(Product, 'organization_id'):
                products = [p for p in products if not p.organization_id or p.organization_id in organization_ids]
            
            # Since products are stored in Postgres and not MongoDB, we'll use a simpler text matching approach
            # but optimize it to be more efficient
            
            # Preprocess query for matching
            query_lower = query.lower()
            query_terms = query_lower.split()
            
            # Score products using a more efficient approach
            scored_products = []
            
            for product in products:
                score = 0
                
                # Fields to search in
                searchable_text = [
                    product.name or "",
                    product.description or "",
                    product.table_name or ""
                ]
                
                # Convert all to lowercase for case-insensitive matching
                searchable_text_lower = [t.lower() for t in searchable_text]
                
                # Check for full query matches first (higher score)
                for text in searchable_text_lower:
                    if query_lower in text:
                        score += 10
                        break
                
                # If no full match, try individual terms with decreasing weights
                if score == 0:
                    for term in query_terms:
                        term_found = False
                        # Check each field
                        for text in searchable_text_lower:
                            if term in text:
                                score += 5
                                term_found = True
                                break
                        
                        # Extra points if all terms are found
                        if term_found:
                            score += 1
                
                # Check tags
                if hasattr(product, 'tags') and product.tags:
                    for tag in product.tags:
                        if query_lower in tag.lower():
                            score += 3
                
                # Check schema fields
                if hasattr(product, 'data_schema'):
                    for field in product.data_schema:
                        if query_lower in field.name.lower():
                            score += 2
                        if field.description and query_lower in field.description.lower():
                            score += 1
                
                if score > 0:
                    scored_products.append((product, score))
            
            # Sort by score descending
            scored_products.sort(key=lambda x: x[1], reverse=True)
            
            # Return only the products, not scores
            return [p[0] for p in scored_products]
            
        except Exception as e:
            logger.error(f"Error performing text search on products: {e}")
            return []

    async def get_product(self, product_name: str) -> Optional[Product]:
        """
        Get a data product by name (alias for get_product_by_name for API consistency)
        
        Args:
            product_name: Name of the product
            
        Returns:
            Product object if found, None otherwise
        """
        return await self.get_product_by_name(product_name)

data_product_service = DataProductService() 