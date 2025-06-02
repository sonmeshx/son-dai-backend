"""
MCP-Enhanced Text-to-SQL System

This module integrates the MCP context system with the text-to-SQL functionality,
providing the LLM with secure, filtered access to data entities for SQL generation.
"""

import logging
from typing import Dict, Any, List, Optional
import asyncpg
import json

from text2sql.text2sql import TextToSQL
from mcp.context import MCPContext, SecurityContext, EntityType
from mcp.tools import MCPTools, create_mcp_tools
from services.user_service import user_service
from postgres.product import Product, get_products_for_tables
from text2sql.dashboard_utils import get_dashboard_tables

logger = logging.getLogger(__name__)


class MCPTextToSQL(TextToSQL):
    """Enhanced TextToSQL with MCP context integration"""
    
    def __init__(self, pg_conn: asyncpg.Connection, dashboard_id: str = None, user_id: str = None):
        # Initialize with empty products list first - we'll load them later
        super().__init__(products=[])
        
        # Store MCP-specific attributes
        self.pg_conn = pg_conn
        self.dashboard_id = dashboard_id
        self.user_id = user_id
        
        # Initialize MCP components
        self.mcp_context = MCPContext(pg_conn)
        self.mcp_tools = create_mcp_tools(self.mcp_context)
        self.security_context: Optional[SecurityContext] = None
        
        # Store user context
        self.user_dict: Optional[dict] = None
        self.access_token: Optional[str] = None
        
        # Add conversation context attributes
        self.conversation_id: Optional[str] = None
    
    def update_products(self, products: List[Product]):
        """Update the products list and refresh schema descriptions"""
        self.products = products
        self.schema_descriptions = self._create_schema_descriptions()
        # Re-initialize chat history with new schema
        self._initialize_chat_history()
        logger.info(f"Updated products: {len(products)} products loaded")
    
    async def initialize_user_context(self, user: dict, access_token: str = None):
        """Initialize the user security context"""
        self.user_dict = user
        self.access_token = access_token
        self.security_context = await self.mcp_context.create_security_context(user, access_token)
        
        logger.info(f"Initialized MCP context for user {self.security_context.user_id} "
                   f"with {len(self.security_context.organization_ids)} organizations")
    
    def _create_model_specific_prompt(self) -> str:
        """Create enhanced system prompt with MCP context information"""
        base_prompt = super()._create_model_specific_prompt()
        
        mcp_prompt = """

## MCP Context System

You have access to a Model Context Protocol (MCP) system that provides secure access to data entities. 
Use the available tools to discover and understand the data context before generating SQL.

### Available MCP Tools:

1. **search_entities** - Search for dashboards, tiles, and data products
2. **get_entity_details** - Get detailed information about specific entities
3. **get_dashboard_context** - Get comprehensive dashboard context with data products
4. **get_context_summary** - Get overview of all available data
5. **search_data_products** - Search for data products with schema information
6. **get_tile_config** - Get tile configuration for SQL generation hints

### Workflow for SQL Generation:

1. **Discover Context**: Use `get_context_summary` or `search_entities` to understand available data
2. **Find Relevant Data**: Use `search_data_products` to find tables and schemas for your query
3. **Get Details**: Use `get_entity_details` to understand specific data products or tiles
4. **Generate SQL**: Use the schema information to generate accurate SQL queries

### Security:
- All data access is filtered by user's organization membership
- Only accessible entities will be returned by the tools
- Respect the security boundaries enforced by the system

### Important Notes:
- Always use the MCP tools to discover available data before generating SQL
- Pay attention to table names, column names, and data types from the schema information
- Consider existing tile configurations when generating similar queries
- Use the formatted output from tools to understand the data structure
"""
        
        return base_prompt + mcp_prompt
    
    async def _get_available_tools(self) -> List[Dict[str, Any]]:
        """Get available MCP tools for the LLM"""
        if not self.security_context:
            logger.warning("Security context not initialized, no MCP tools available")
            return []
        
        return self.mcp_tools.get_tool_definitions()
    
    async def _execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Execute an MCP tool"""
        if not self.security_context:
            return {"error": "Security context not initialized"}
        
        logger.info(f"Executing MCP tool: {tool_name} with args: {arguments}")
        
        result = await self.mcp_tools.execute_tool(tool_name, arguments, self.security_context)
        
        logger.info(f"MCP tool {tool_name} result: {json.dumps(result, indent=2, default=str)}")
        
        return result
    
    async def generate_and_execute_with_retry(
        self, 
        query: str, 
        max_retries: int = 2, 
        reset_chat: bool = True
    ) -> Dict[str, Any]:
        """Enhanced generate and execute with MCP context"""
        
        if not self.security_context:
            raise ValueError("User context not initialized. Call initialize_user_context() first.")
        
        # Get context summary for the LLM
        try:
            context_summary = await self.mcp_context.get_context_summary(self.security_context)
            logger.info(f"Available context: {context_summary['entity_counts']}")
        except Exception as e:
            logger.warning(f"Could not get context summary: {e}")
        
        # If dashboard_id is provided, get dashboard-specific context
        if self.dashboard_id:
            try:
                dashboard_context = await self.mcp_context.get_dashboard_context(
                    self.dashboard_id, self.security_context
                )
                if dashboard_context:
                    logger.info(f"Dashboard context: {dashboard_context.metadata.name} "
                               f"with {len(dashboard_context.data_products)} data products")
                    
                    # Update products based on dashboard context
                    if dashboard_context.data_products:
                        self.products = [dp.product for dp in dashboard_context.data_products]
                        logger.info(f"Updated products from dashboard context: "
                                   f"{[p.name for p in self.products]}")
            except Exception as e:
                logger.warning(f"Could not get dashboard context: {e}")
        
        # Call the parent method with enhanced context
        return await super().generate_and_execute_with_retry(query, max_retries, reset_chat)
    
    async def _enhance_prompt_with_context(self, user_query: str) -> str:
        """Enhance the user query with relevant context information"""
        if not self.security_context:
            return user_query
        
        enhanced_parts = [user_query]
        
        # Add context hint if dashboard is specified
        if self.dashboard_id:
            try:
                dashboard_context = await self.mcp_context.get_dashboard_context(
                    self.dashboard_id, self.security_context
                )
                if dashboard_context:
                    enhanced_parts.append(
                        f"\n[Context: Query is for dashboard '{dashboard_context.metadata.name}' "
                        f"with {len(dashboard_context.data_products)} available data products]"
                    )
            except Exception as e:
                logger.warning(f"Could not enhance prompt with dashboard context: {e}")
        
        return "\n".join(enhanced_parts)
    
    async def generate_sql(self, query: str, reset_chat: bool = True) -> Dict[str, Any]:
        """Generate SQL with enhanced context"""
        
        # Enhance the query with context
        enhanced_query = await self._enhance_prompt_with_context(query)
        
        # Call parent method
        return await super().generate_sql(enhanced_query, reset_chat)


class MCPTextToSQLFactory:
    """Factory for creating MCP-enhanced TextToSQL instances"""
    
    @staticmethod
    async def create_converter(
        pg_conn: asyncpg.Connection,
        user: dict,
        access_token: str = None,
        dashboard_id: str = None
    ) -> MCPTextToSQL:
        """Create and initialize an MCP TextToSQL converter"""
        
        user_id = user.get("sub")
        if not user_id:
            raise ValueError("User ID not found in user token")
        
        # Create the converter
        converter = MCPTextToSQL(pg_conn, dashboard_id, user_id)
        
        # Initialize user context
        await converter.initialize_user_context(user, access_token)
        
        # Load products based on context
        if dashboard_id:
            try:
                # Get dashboard-specific products
                dashboard_context = await converter.mcp_context.get_dashboard_context(
                    dashboard_id, converter.security_context
                )
                if dashboard_context and dashboard_context.data_products:
                    products = [dp.product for dp in dashboard_context.data_products]
                    converter.update_products(products)
                    logger.info(f"Loaded {len(products)} products for dashboard {dashboard_id}")
                else:
                    # Fallback to dashboard tables
                    table_names = await get_dashboard_tables(dashboard_id)
                    if table_names:
                        products = await get_products_for_tables(pg_conn, table_names)
                        converter.update_products(products)
                        logger.info(f"Loaded {len(products)} products from dashboard tables")
            except Exception as e:
                logger.error(f"Error loading dashboard products: {e}")
                # Fallback to all products
                from postgres.product import get_all_products
                products = await get_all_products(pg_conn)
                converter.update_products(products)
        else:
            # Load all available products (filtered by security context)
            try:
                data_product_entities = await converter.mcp_context.search_entities(
                    converter.security_context,
                    entity_types=[EntityType.DATA_PRODUCT]
                )
                
                # Get detailed product information
                products = []
                for entity in data_product_entities:
                    details = await converter.mcp_context.get_entity_details(
                        entity.id, EntityType.DATA_PRODUCT, converter.security_context
                    )
                    if details and hasattr(details, 'product'):
                        products.append(details.product)
                
                converter.update_products(products)
                logger.info(f"Loaded {len(products)} products from MCP context")
                
            except Exception as e:
                logger.error(f"Error loading products from MCP context: {e}")
                # Fallback to all products
                from postgres.product import get_all_products
                products = await get_all_products(pg_conn)
                converter.update_products(products)
        
        return converter


# Global cache for converters (similar to existing pattern)
_user_converters: Dict[str, MCPTextToSQL] = {}

async def get_mcp_text2sql_converter(
    pg_conn: asyncpg.Connection,
    user: dict,
    access_token: str = None,
    dashboard_id: str = None
) -> MCPTextToSQL:
    """Get or create an MCP TextToSQL converter for a user"""
    
    user_id = user.get("sub")
    if not user_id:
        raise ValueError("User ID not found in user token")
    
    # Create cache key
    cache_key = f"{user_id}:{dashboard_id or 'global'}"
    
    # Check if we have a cached converter
    if cache_key in _user_converters:
        converter = _user_converters[cache_key]
        
        # Verify the converter is still valid
        if (converter.security_context and 
            converter.security_context.user_id == user_id and
            converter.dashboard_id == dashboard_id):
            return converter
        else:
            # Remove invalid converter
            del _user_converters[cache_key]
    
    # Create new converter
    converter = await MCPTextToSQLFactory.create_converter(
        pg_conn, user, access_token, dashboard_id
    )
    
    # Cache it
    _user_converters[cache_key] = converter
    
    return converter


async def cleanup_mcp_user_converter(user_id: str):
    """Clean up cached converters for a user"""
    global _user_converters
    
    keys_to_remove = [key for key in _user_converters.keys() if key.startswith(f"{user_id}:")]
    
    for key in keys_to_remove:
        del _user_converters[key]
    
    logger.info(f"Cleaned up {len(keys_to_remove)} MCP converters for user {user_id}")


# Utility functions for integration

async def get_user_accessible_dashboards(user: dict, access_token: str = None) -> List[Dict[str, Any]]:
    """Get dashboards accessible to a user using MCP context"""
    try:
        # This would need a PostgreSQL connection - should be called from a route with connection
        # For now, return empty list
        return []
    except Exception as e:
        logger.error(f"Error getting accessible dashboards: {e}")
        return []


async def get_user_accessible_data_products(
    pg_conn: asyncpg.Connection, 
    user: dict, 
    access_token: str = None
) -> List[Dict[str, Any]]:
    """Get data products accessible to a user using MCP context"""
    try:
        mcp_context = MCPContext(pg_conn)
        security_context = await mcp_context.create_security_context(user, access_token)
        
        entities = await mcp_context.search_entities(
            security_context,
            entity_types=[EntityType.DATA_PRODUCT]
        )
        
        return [
            {
                "id": entity.id,
                "name": entity.name,
                "description": entity.description,
                "permissions": [p.value for p in entity.permissions]
            }
            for entity in entities
        ]
    except Exception as e:
        logger.error(f"Error getting accessible data products: {e}")
        return [] 