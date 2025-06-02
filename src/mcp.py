"""
Machine Communication Protocol (MCP) Python Interface

This module provides direct Python access to MCP functionality without HTTP overhead.
It exposes the core services (dashboard, data product, LLM query) directly.
"""

import logging
from typing import List, Dict, Any, Optional, Union
from datetime import datetime
from bson import ObjectId
from bson.errors import InvalidId

from services.dashboard_service import DashboardService
from services.data_product_service import DataProductService
from services.llm_query_service import LLMQueryService
from models.dashboard_models import Dashboard, Tile, PopulatedDashboard
from models.data import Product, SchemaField
from text2sql.text2sql import get_text2sql_converter, TextToSQL
from auth import MCP_SERVICE_API_KEY

# Set up logging
logger = logging.getLogger(__name__)

class MCP:
    """
    Machine Communication Protocol (MCP) Python Interface
    
    This class provides direct access to the core functionality
    without going through HTTP endpoints.
    """
    
    def __init__(
        self, 
        dashboard_service: DashboardService,
        data_product_service: DataProductService,
        api_key: str = None
    ):
        """
        Initialize the MCP interface
        
        Args:
            dashboard_service: Dashboard service instance
            data_product_service: Data product service instance
            api_key: Optional API key for authentication
        """
        self.dashboard_service = dashboard_service
        self.data_product_service = data_product_service
        self.llm_query_service = LLMQueryService(dashboard_service, data_product_service)
        self.api_key = api_key
        
    def _validate_api_key(self) -> bool:
        """
        Validate the API key if one is required
        
        Returns:
            True if valid, raises ValueError otherwise
        """
        if MCP_SERVICE_API_KEY and (not self.api_key or self.api_key != MCP_SERVICE_API_KEY):
            raise ValueError("Invalid or missing API key")
        return True
    
    async def search(
        self, 
        query: str,
        limit: int = 10,
        organization_ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Perform semantic search over dashboards, tiles, and data products
        
        Args:
            query: Search query
            limit: Maximum number of results per category
            organization_ids: Optional list of organization IDs to filter by
            
        Returns:
            Dictionary with results for dashboards, tiles, and data products
        """
        self._validate_api_key()
        
        try:
            # Search in all three domains
            dashboard_results = await self.llm_query_service.search_dashboards(
                query, 
                organization_ids=organization_ids
            )
            
            tile_results = await self.llm_query_service.search_tiles(
                query,
                organization_ids=organization_ids
            )
            
            product_results = await self.llm_query_service.search_data_products(
                query,
                organization_ids=organization_ids
            )
            
            # Limit results if needed
            dashboard_results = dashboard_results[:limit]
            tile_results = tile_results[:limit]
            product_results = product_results[:limit]
            
            # Combine results
            return {
                "query": query,
                "results": {
                    "dashboards": dashboard_results,
                    "tiles": tile_results,
                    "data_products": product_results
                },
                "timestamp": datetime.now()
            }
        except Exception as e:
            logger.error(f"Error processing semantic search: {str(e)}")
            raise
    
    async def search_dashboards(
        self, 
        query: str,
        limit: int = 10,
        organization_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search dashboards based on natural language query
        
        Args:
            query: Search query
            limit: Maximum number of results
            organization_ids: Optional list of organization IDs to filter by
            
        Returns:
            List of matching dashboard objects
        """
        self._validate_api_key()
        
        try:
            results = await self.llm_query_service.search_dashboards(
                query, 
                organization_ids=organization_ids
            )
            return results[:limit]
        except Exception as e:
            logger.error(f"Error searching dashboards: {str(e)}")
            raise
    
    async def search_tiles(
        self, 
        query: str,
        limit: int = 10,
        organization_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search tiles based on natural language query
        
        Args:
            query: Search query
            limit: Maximum number of results
            organization_ids: Optional list of organization IDs to filter by
            
        Returns:
            List of matching tile objects
        """
        self._validate_api_key()
        
        try:
            results = await self.llm_query_service.search_tiles(
                query,
                organization_ids=organization_ids
            )
            return results[:limit]
        except Exception as e:
            logger.error(f"Error searching tiles: {str(e)}")
            raise
    
    async def search_data_products(
        self, 
        query: str,
        limit: int = 10,
        organization_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search data products based on natural language query
        
        Args:
            query: Search query
            limit: Maximum number of results
            organization_ids: Optional list of organization IDs to filter by
            
        Returns:
            List of matching data product objects
        """
        self._validate_api_key()
        
        try:
            results = await self.llm_query_service.search_data_products(
                query,
                organization_ids=organization_ids
            )
            return results[:limit]
        except Exception as e:
            logger.error(f"Error searching data products: {str(e)}")
            raise
    
    async def get_dashboards(
        self,
        organization_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Get all dashboards (summarized)
        
        Args:
            organization_ids: Optional list of organization IDs to filter by
            
        Returns:
            List of dashboard summaries
        """
        self._validate_api_key()
        
        try:
            dashboards = await self.dashboard_service.get_all_dashboards(organization_ids=organization_ids)
            
            dashboard_data = [
                {
                    "id": str(dashboard.id),
                    "name": dashboard.name,
                    "description": dashboard.description,
                    "tile_count": len(dashboard.tile_ids),
                    "tags": dashboard.tags or [],
                    "organization_id": dashboard.organization_id
                }
                for dashboard in dashboards
            ]
            
            return dashboard_data
        except Exception as e:
            logger.error(f"Error getting dashboards: {str(e)}")
            raise
    
    async def get_dashboard(
        self,
        dashboard_id: str,
        organization_ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Get a specific dashboard with populated tiles
        
        Args:
            dashboard_id: The ID of the dashboard to retrieve
            organization_ids: Optional list of organization IDs to verify access
            
        Returns:
            Populated dashboard object
        """
        self._validate_api_key()
        
        try:
            from async_mongo_client import engine
            dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
            
            if not dashboard:
                raise ValueError("Dashboard not found")
                
            # Check organization ID access if provided
            if organization_ids and dashboard.organization_id:
                if dashboard.organization_id not in organization_ids:
                    raise ValueError(f"Access denied - dashboard belongs to organization {dashboard.organization_id}")
            
            # Get populated dashboard with tiles
            populated_dashboard = await self.dashboard_service.populate_dashboard(dashboard)
            
            return populated_dashboard.model_dump()
        except (InvalidId, ValueError) as e:
            logger.error(f"Error getting dashboard {dashboard_id}: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Error getting dashboard {dashboard_id}: {str(e)}")
            raise
    
    async def generate_sql(
        self,
        query: str,
        context: Optional[Dict[str, Any]] = None,
        dashboard_id: Optional[str] = None,
        user_id: Optional[str] = None,
        max_retries: int = 2,
        organization_ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Generate SQL from natural language query
        
        Args:
            query: Natural language query
            context: Optional dictionary of context information
            dashboard_id: Optional dashboard ID for context
            user_id: Optional user ID for tracking
            max_retries: Maximum number of retries for SQL generation
            organization_ids: Optional list of organization IDs to verify access
            
        Returns:
            Dictionary with SQL, explanation, and execution results
        """
        self._validate_api_key()
        
        try:
            logger.info(f"MCP Text2SQL request: {query}")
            
            # Get converter with dashboard_id and user_id from parameters
            converter = await get_text2sql_converter(
                dashboard_id=dashboard_id, 
                user_id=user_id or "mcp-service"
            )
            
            # Add context if provided
            enhanced_query = query
            if context:
                # If context is provided as a dict, use it to enhance the query
                context_str = ""
                for key, value in context.items():
                    if key in ["dashboards", "tiles", "tables", "products"] and value:
                        context_str += f"{key}: {value}\n"
                
                if context_str:
                    enhanced_query = f"Context:\n{context_str}\n\nQuery: {query}"
                    logger.info(f"Enhanced query with context: {enhanced_query}")
            
            # Generate SQL with auto-retry
            result = await converter.generate_and_execute_with_retry(
                enhanced_query, 
                max_retries=max_retries,
                reset_chat=True,
                organization_ids=organization_ids
            )
            
            # Create response
            return {
                "sql": result.get("sql", ""),
                "explanation": result.get("explanation", ""),
                "execution_result": result.get("execution_result", {}),
                "retries": result.get("retries", 0),
                "conversation_id": "mcp-integration",  # No conversation is saved
                "message_id": "mcp-message"  # No message is saved
            }
        
        except Exception as e:
            logger.error(f"Error processing MCP text2sql request: {str(e)}")
            raise
    
    async def collect_schemas(
        self,
        dashboard_id: Optional[str] = None,
        table_names: Optional[List[str]] = None,
        product_names: Optional[List[str]] = None,
        organization_ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Collect schemas for tables from a dashboard or specified table/product names
        
        Args:
            dashboard_id: Optional dashboard ID to collect schemas from
            table_names: Optional list of table names to collect schemas for
            product_names: Optional list of product names to collect schemas for
            organization_ids: Optional list of organization IDs to verify access
            
        Returns:
            Dictionary with table schemas
        """
        self._validate_api_key()
        
        try:
            schemas = {}
            table_schemas = []
            
            # If dashboard_id is provided, get tables from tiles in the dashboard
            if dashboard_id:
                logger.info(f"MCP collecting schemas for dashboard: {dashboard_id}")
                from async_mongo_client import engine
                dashboard = await engine.find_one(Dashboard, Dashboard.id == ObjectId(dashboard_id))
                
                if not dashboard:
                    raise ValueError("Dashboard not found")
                
                # Check organization access if provided
                if organization_ids and dashboard.organization_id:
                    if dashboard.organization_id not in organization_ids:
                        raise ValueError(f"Access denied - dashboard belongs to organization {dashboard.organization_id}")
                
                # Get all tiles for the dashboard
                table_names_set = set()
                for tile_id in dashboard.tile_ids:
                    tile = await self.dashboard_service.get_tile(tile_id)
                    if tile and hasattr(tile, "config") and tile.config:
                        table_name = tile.config.get("table_name")
                        if table_name:
                            table_names_set.add(table_name)
                
                # For each table, get the schema
                for table_name in table_names_set:
                    product = await self.data_product_service.get_product_by_table(table_name)
                    if product:
                        schema_fields = [field.model_dump() for field in product.data_schema]
                        table_schemas.append({
                            "table_name": table_name,
                            "product_name": product.name,
                            "schema": schema_fields
                        })
            
            # If table_names provided, get their schemas
            elif table_names:
                logger.info(f"MCP collecting schemas for tables: {table_names}")
                for table_name in table_names:
                    product = await self.data_product_service.get_product_by_table(table_name)
                    if product:
                        schema_fields = [field.model_dump() for field in product.data_schema]
                        table_schemas.append({
                            "table_name": table_name,
                            "product_name": product.name,
                            "schema": schema_fields
                        })
            
            # If product_names provided, get all tables for those products
            elif product_names:
                logger.info(f"MCP collecting schemas for products: {product_names}")
                for product_name in product_names:
                    product = await self.data_product_service.get_product(product_name)
                    if product:
                        schema_fields = [field.model_dump() for field in product.data_schema]
                        table_schemas.append({
                            "table_name": product.table_name,
                            "product_name": product.name,
                            "schema": schema_fields
                        })
            
            schemas["tables"] = table_schemas
            return schemas
        
        except Exception as e:
            logger.error(f"Error collecting schemas: {str(e)}")
            raise
    
    async def get_products(
        self,
        organization_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Get all data products (summarized)
        
        Args:
            organization_ids: Optional list of organization IDs to filter by (not used yet)
            
        Returns:
            List of data product summaries
        """
        self._validate_api_key()
        
        try:
            products = await self.data_product_service.get_all_products()
            
            # Filter by organization IDs if needed (not implemented yet)
            
            # Convert to response format
            product_data = [
                {
                    "name": product.name,
                    "description": product.description,
                    "table_name": product.table_name,
                    "tags": product.tags or []
                }
                for product in products
            ]
            
            return product_data
        
        except Exception as e:
            logger.error(f"Error getting products: {str(e)}")
            raise
    
    async def get_product(
        self,
        product_name: str
    ) -> Dict[str, Any]:
        """
        Get a specific data product with schema information
        
        Args:
            product_name: Name of the product to retrieve
            
        Returns:
            Data product object with schema
        """
        self._validate_api_key()
        
        try:
            product = await self.data_product_service.get_product(product_name)
            
            if not product:
                raise ValueError("Product not found")
            
            # Convert schema fields to dict for output
            schema_fields = [field.model_dump() for field in product.data_schema]
            
            # Create response
            return {
                "name": product.name,
                "description": product.description,
                "table_name": product.table_name,
                "tags": product.tags or [],
                "schema": schema_fields
            }
        
        except Exception as e:
            logger.error(f"Error getting product {product_name}: {str(e)}")
            raise

# Factory function to create an MCP instance
def get_mcp(api_key: Optional[str] = None) -> MCP:
    """
    Get an instance of the MCP class with required services
    
    Args:
        api_key: Optional API key for authentication
        
    Returns:
        MCP instance
    """
    from services.dashboard_service import DashboardService
    from services.data_product_service import DataProductService
    
    dashboard_service = DashboardService()
    data_product_service = DataProductService()
    
    return MCP(dashboard_service, data_product_service, api_key) 