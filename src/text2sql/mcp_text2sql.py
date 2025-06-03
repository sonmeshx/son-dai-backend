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
from mcp.context import MCPContext, SecurityContext, EntityType, EntityMetadata
from mcp.tools import MCPTools, create_mcp_tools
from services.user_service import user_service
from postgres.product import Product, get_products_for_tables
from text2sql.dashboard_utils import get_dashboard_tables

logger = logging.getLogger(__name__)


class MCPTextToSQL(TextToSQL):
    """Enhanced TextToSQL with MCP context integration"""
    
    def __init__(self, pg_conn: asyncpg.Connection, dashboard_id: str = None, user_id: str = None):
        # Initialize with empty products list first - we'll load them later
        logger.info(f"🔧 Initializing MCPTextToSQL for user {user_id}")
        super().__init__(products=[])
        
        # Store MCP-specific attributes
        self.pg_conn = pg_conn
        self.dashboard_id = dashboard_id
        self.user_id = user_id
        
        # Initialize MCP components
        logger.info("🔄 Creating MCP context...")
        self.mcp_context = MCPContext(pg_conn)
        logger.info("✅ MCP context created")
        
        logger.info("🔄 Creating MCP tools...")
        self.mcp_tools = create_mcp_tools(self.mcp_context)
        logger.info("✅ MCP tools created")
        
        self.security_context: Optional[SecurityContext] = None
        
        # Store user context
        self.user_dict: Optional[dict] = None
        self.access_token: Optional[str] = None
        
        # Add conversation context attributes
        self.conversation_id: Optional[str] = None
        
        # Store available product entities for lazy loading
        self._available_product_entities: Optional[List[EntityMetadata]] = None
        self._products_loaded: bool = False
        
        logger.info("✅ MCPTextToSQL initialization completed")
    
    def update_products(self, products: List[Product]):
        """Update the products list and refresh schema descriptions"""
        logger.info(f"🔄 Updating products: {len(products)} products")
        self.products = products
        self.schema_descriptions = self._create_schema_descriptions()
        # Re-initialize chat history with new schema
        self._initialize_chat_history()
        logger.info(f"✅ Updated products: {len(products)} products loaded")
    
    async def initialize_user_context(self, user: dict, access_token: str = None):
        """Initialize the user security context"""
        logger.info("🔄 Initializing user security context...")
        self.user_dict = user
        self.access_token = access_token
        
        logger.info("🔄 Creating security context...")
        self.security_context = await self.mcp_context.create_security_context(user, access_token)
        logger.info("✅ Security context created")
        
        logger.info(f"✅ Initialized MCP context for user {self.security_context.user_id} "
                   f"with {len(self.security_context.organization_ids)} organizations")
    
    def _create_model_specific_prompt(self) -> str:
        """Create enhanced system prompt with MCP context information"""
        base_prompt = super()._create_model_specific_prompt()
        
        mcp_prompt = """

## MCP Context System

You have access to a Model Context Protocol (MCP) system that provides secure access to data entities. 
Use the available tools to discover and understand the data context before generating SQL.

### IMPORTANT: Entity Types
- **Dashboards**: UI containers with visualizations/tiles (NOT data sources)
- **Data Products**: Actual data sources/tables with schemas (USE THESE for SQL)
- **Tiles**: Individual visualizations within dashboards

### Available MCP Tools:

1. **search_entities** - Search for dashboards, tiles, and data products
   - Parameters: entity_types=["dashboard"|"data_product"|"tile"], query="search text"
   - Returns: List of entities with id, name, type, description

2. **get_entity_details** - Get detailed information about specific entities
   - Parameters: entity_id="entity_id_from_search", entity_type="dashboard"|"data_product"|"tile"
   - Use the exact ID returned from search_entities

3. **get_dashboard_context** - Get comprehensive dashboard context with data products
   - Parameters: dashboard_id="dashboard_id_from_search"
   - IMPORTANT: Use dashboard_id parameter (NOT entity_id) with the exact ID from search results

4. **get_context_summary** - Get overview of all available data
   - Parameters: (none)

5. **search_data_products** - Search for data products with schema information
   - Parameters: query="search text", include_schema=true|false

6. **get_tile_config** - Get tile configuration for SQL generation hints
   - Parameters: tile_id="tile_id_from_search"

### Workflow for Different Query Types:

**For "what dashboards are available":**
1. Use `search_entities` with entity_types=["dashboard"]
2. Return information about UI dashboards (containers with visualizations)

**For "what tiles are in a dashboard":**
1. First use `search_entities` with entity_types=["dashboard"] to get dashboard ID
2. Then use `get_dashboard_context` with dashboard_id="exact_id_from_search"
3. CRITICAL: Use the exact ID from search results, not the dashboard name

**For "what data is available" or SQL generation:**
1. Use `search_data_products` to find actual data sources/tables
2. Use `get_entity_details` with entity_type="data_product" for schema info
3. Generate SQL using the data product schemas, NOT dashboard info

**For dashboard-specific queries:**
1. Use `get_dashboard_context` to see what data sources are in a dashboard
2. Use the associated data products for SQL generation

### CRITICAL Parameter Usage:
- get_dashboard_context: Use dashboard_id="exact_id" (NOT entity_id, NOT dashboard_name)
- get_entity_details: Use entity_id="exact_id" AND entity_type="type"
- Always use the exact ID values returned from search_entities results

### Security:
- All data access is filtered by user's organization membership
- Only accessible entities will be returned by the tools
- Respect the security boundaries enforced by the system

### Critical Notes:
- NEVER confuse dashboards (UI containers) with data products (data sources)
- For SQL generation, ALWAYS use data products, not dashboards
- Dashboards contain visualizations; data products contain actual data
- Always use the MCP tools to discover available data before generating SQL
- Pay attention to table names, column names, and data types from the schema information
- Consider existing tile configurations when generating similar queries
- ALWAYS use exact IDs from search results, never use names as IDs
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
        
        # Fix common parameter mapping issues
        if tool_name == "get_dashboard_context":
            # If LLM used entity_id instead of dashboard_id, map it
            if "entity_id" in arguments and "dashboard_id" not in arguments:
                arguments["dashboard_id"] = arguments.pop("entity_id")
                logger.info(f"Mapped entity_id to dashboard_id for get_dashboard_context: {arguments}")
        
        result = await self.mcp_tools.execute_tool(tool_name, arguments, self.security_context)
        
        logger.info(f"MCP tool {tool_name} result: {json.dumps(result, indent=2, default=str)}")
        
        return result
    
    async def generate_and_execute_with_retry(
        self, 
        query: str, 
        max_retries: int = 2, 
        reset_chat: bool = True,
        query_building_steps: list = None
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
        return await super().generate_and_execute_with_retry(query, max_retries, reset_chat, query_building_steps)
    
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
    
    async def generate_sql(self, query: str, reset_chat: bool = True, query_building_steps: list = None) -> Dict[str, Any]:
        """Generate SQL with enhanced context and tool execution"""
        
        # Enhance the query with context
        enhanced_query = await self._enhance_prompt_with_context(query)
        
        # Check if this is a dashboard-related query that needs MCP tools
        query_lower = query.lower()
        needs_dashboard_search = any(keyword in query_lower for keyword in [
            "dashboard", "dashboards", "available dashboard", "what dashboard", 
            "show dashboard", "list dashboard", "dashboard available"
        ])
        
        needs_data_product_search = any(keyword in query_lower for keyword in [
            "data available", "what data", "data product", "data source", 
            "table available", "what table", "show data"
        ])
        
        # Proactively execute MCP tools if needed
        tool_results = []
        if self.security_context and (needs_dashboard_search or needs_data_product_search):
            logger.info(f"🔍 Detected query needs MCP tools: dashboard_search={needs_dashboard_search}, data_search={needs_data_product_search}")
            
            if needs_dashboard_search:
                try:
                    logger.info("🔄 Proactively searching for dashboards...")
                    dashboard_entities = await self.mcp_context.search_entities(
                        self.security_context,
                        entity_types=[EntityType.DASHBOARD]
                    )
                    tool_results.append({
                        "tool": "search_entities",
                        "arguments": {"entity_types": ["dashboard"]},
                        "result": {"entities": [
                            {
                                "id": e.id,
                                "name": e.name,
                                "type": e.entity_type.value,
                                "description": e.description
                            } for e in dashboard_entities
                        ]}
                    })
                    logger.info(f"✅ Found {len(dashboard_entities)} dashboards")
                except Exception as e:
                    logger.error(f"❌ Error searching for dashboards: {e}")
                    tool_results.append({
                        "tool": "search_entities",
                        "arguments": {"entity_types": ["dashboard"]},
                        "error": str(e)
                    })
            
            if needs_data_product_search:
                try:
                    logger.info("🔄 Proactively searching for data products...")
                    data_product_entities = await self.mcp_context.search_entities(
                        self.security_context,
                        entity_types=[EntityType.DATA_PRODUCT]
                    )
                    tool_results.append({
                        "tool": "search_entities", 
                        "arguments": {"entity_types": ["data_product"]},
                        "result": {"entities": [
                            {
                                "id": e.id,
                                "name": e.name,
                                "type": e.entity_type.value,
                                "description": e.description
                            } for e in data_product_entities
                        ]}
                    })
                    logger.info(f"✅ Found {len(data_product_entities)} data products")
                except Exception as e:
                    logger.error(f"❌ Error searching for data products: {e}")
                    tool_results.append({
                        "tool": "search_entities",
                        "arguments": {"entity_types": ["data_product"]},
                        "error": str(e)
                    })
        
        # If we have tool results, create an enhanced prompt with the results
        if tool_results:
            tool_results_text = self._format_tool_results(tool_results)
            
            enhanced_query_with_tools = f"""{enhanced_query}

## Available Context Information

I've searched your available entities and found the following:

{tool_results_text}

Please provide a complete answer based on this actual data from your environment."""
            
            # Generate response with the tool results included
            result = await super().generate_sql(enhanced_query_with_tools, reset_chat, query_building_steps)
            logger.info("✅ Generated response with proactive MCP tool results")
            return result
        
        # No proactive tools needed, try the original approach
        # Check if this query might need SQL generation (load products if needed)
        needs_sql_generation = not (needs_dashboard_search and not needs_data_product_search)
        if needs_sql_generation:
            await self._ensure_products_loaded()
        
        # Call parent method to get initial response
        initial_result = await super().generate_sql(enhanced_query, reset_chat, query_building_steps)
        
        # Check if the response contains tool calls that need to be executed (fallback)
        response_text = initial_result.get("explanation", "")
        
        # Look for tool calls in the response (e.g., search_entities(...))
        tool_calls = self._extract_tool_calls(response_text)
        
        if tool_calls and self.security_context:
            logger.info(f"Found {len(tool_calls)} tool calls in LLM response")
            
            # Execute the tools and collect results
            fallback_tool_results = []
            for tool_call in tool_calls:
                try:
                    result = await self._execute_tool(tool_call["name"], tool_call["arguments"])
                    fallback_tool_results.append({
                        "tool": tool_call["name"],
                        "arguments": tool_call["arguments"],
                        "result": result
                    })
                except Exception as e:
                    logger.error(f"Error executing tool {tool_call['name']}: {e}")
                    fallback_tool_results.append({
                        "tool": tool_call["name"],
                        "arguments": tool_call["arguments"],
                        "error": str(e)
                    })
            
            # If we executed tools, send the results back to the LLM for a final response
            if fallback_tool_results:
                tool_results_text = self._format_tool_results(fallback_tool_results)
                
                # Create a follow-up prompt with the tool results
                follow_up_query = f"""Based on the tool execution results below, please provide a complete answer to the original query: "{query}"

Tool Results:
{tool_results_text}

Please provide a clear, informative response based on these results."""
                
                # Get final response from LLM
                final_result = await super().generate_sql(follow_up_query, False, query_building_steps)
                
                # Update token usage
                final_result["tokens_used"] = initial_result.get("tokens_used", 0) + final_result.get("tokens_used", 0)
                
                return final_result
        
        # No tool calls found or no security context, return original result
        return initial_result
    
    def _extract_tool_calls(self, response_text: str) -> List[Dict[str, Any]]:
        """Extract tool calls from LLM response text"""
        import re
        
        tool_calls = []
        
        # Look for patterns like: search_entities(entity_types=["dashboard"])
        # This is a simple regex-based approach - could be made more sophisticated
        patterns = [
            r'search_entities\s*\(\s*([^)]+)\s*\)',
            r'get_entity_details\s*\(\s*([^)]+)\s*\)',
            r'get_dashboard_context\s*\(\s*([^)]+)\s*\)',
            r'get_context_summary\s*\(\s*([^)]*)\s*\)',
            r'search_data_products\s*\(\s*([^)]+)\s*\)',
            r'get_tile_config\s*\(\s*([^)]+)\s*\)'
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, response_text, re.IGNORECASE)
            for match in matches:
                tool_name = match.group(0).split('(')[0].strip()
                args_str = match.group(1)
                
                try:
                    # Parse the arguments - this is a simple approach
                    # For entity_types=["dashboard"], extract the list
                    arguments = self._parse_tool_arguments(args_str)
                    
                    tool_calls.append({
                        "name": tool_name,
                        "arguments": arguments
                    })
                except Exception as e:
                    logger.warning(f"Could not parse tool arguments for {tool_name}: {args_str}, error: {e}")
        
        return tool_calls
    
    def _parse_tool_arguments(self, args_str: str) -> Dict[str, Any]:
        """Parse tool arguments from string format"""
        arguments = {}
        
        # Handle entity_types=["dashboard"] format
        if 'entity_types=' in args_str:
            import re
            match = re.search(r'entity_types\s*=\s*\[([^\]]+)\]', args_str)
            if match:
                # Extract the list items and clean them
                items_str = match.group(1)
                items = [item.strip().strip('"\'') for item in items_str.split(',')]
                arguments['entity_types'] = items
        
        # Handle entity_id="..." format
        if 'entity_id=' in args_str:
            import re
            match = re.search(r'entity_id\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments['entity_id'] = match.group(1)
        
        # Handle entity_type="..." format
        if 'entity_type=' in args_str:
            import re
            match = re.search(r'entity_type\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments['entity_type'] = match.group(1)
        
        # Handle query="..." format
        if 'query=' in args_str:
            import re
            match = re.search(r'query\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments['query'] = match.group(1)
        
        # Handle dashboard_id="..." format
        if 'dashboard_id=' in args_str:
            import re
            match = re.search(r'dashboard_id\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments['dashboard_id'] = match.group(1)
        
        # Handle tile_id="..." format
        if 'tile_id=' in args_str:
            import re
            match = re.search(r'tile_id\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments['tile_id'] = match.group(1)
        
        return arguments
    
    def _format_tool_results(self, tool_results: List[Dict[str, Any]]) -> str:
        """Format tool execution results for the LLM"""
        formatted_results = []
        
        for result in tool_results:
            if "error" in result:
                formatted_results.append(f"Tool: {result['tool']}\nArguments: {result['arguments']}\nError: {result['error']}\n")
            else:
                # Format the result nicely
                result_data = result['result']
                if isinstance(result_data, dict):
                    if 'entities' in result_data:
                        # Format entity search results
                        entities = result_data['entities']
                        if entities:
                            entity_list = []
                            for entity in entities:
                                entity_list.append(f"- {entity.get('name', 'Unknown')} ({entity.get('type', 'unknown')}): {entity.get('description', 'No description')}")
                            formatted_results.append(f"Tool: {result['tool']}\nFound {len(entities)} entities:\n" + "\n".join(entity_list) + "\n")
                        else:
                            formatted_results.append(f"Tool: {result['tool']}\nNo entities found.\n")
                    else:
                        # Generic formatting
                        formatted_results.append(f"Tool: {result['tool']}\nResult: {json.dumps(result_data, indent=2, default=str)}\n")
                else:
                    formatted_results.append(f"Tool: {result['tool']}\nResult: {str(result_data)}\n")
        
        return "\n".join(formatted_results)
    
    async def _ensure_products_loaded(self):
        """Ensure products are loaded for SQL generation (lazy loading)"""
        if self._products_loaded or not self._available_product_entities:
            return
        
        logger.info("🔄 Lazy loading detailed product information for SQL generation...")
        
        try:
            products = []
            for entity in self._available_product_entities:
                details = await self.mcp_context.get_entity_details(
                    entity.id, EntityType.DATA_PRODUCT, self.security_context
                )
                if details and hasattr(details, 'product'):
                    products.append(details.product)
            
            self.update_products(products)
            self._products_loaded = True
            logger.info(f"✅ Lazy loaded {len(products)} products for SQL generation")
            
        except Exception as e:
            logger.error(f"❌ Error lazy loading products: {e}")
            # Fallback to all products
            logger.info("🔄 Falling back to all products...")
            from postgres.product import get_all_products_by_mesh_id
            products = await get_all_products_by_mesh_id(self.pg_conn)
            self.update_products(products)
            self._products_loaded = True
            logger.info(f"✅ Loaded {len(products)} fallback products")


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
        
        logger.info(f"🏭 Creating MCP converter for user {user_id}")
        
        # Create the converter
        logger.info("🔄 Instantiating MCPTextToSQL...")
        converter = MCPTextToSQL(pg_conn, dashboard_id, user_id)
        logger.info("✅ MCPTextToSQL instantiated")
        
        # Initialize user context
        logger.info("🔄 Initializing user context...")
        await converter.initialize_user_context(user, access_token)
        logger.info("✅ User context initialized")
        
        # Load products based on context
        if dashboard_id:
            logger.info(f"🔄 Loading products for dashboard {dashboard_id}...")
            try:
                # Get dashboard-specific products
                logger.info("🔄 Getting dashboard context...")
                dashboard_context = await converter.mcp_context.get_dashboard_context(
                    dashboard_id, converter.security_context
                )
                logger.info("✅ Dashboard context retrieved")
                
                if dashboard_context and dashboard_context.data_products:
                    products = [dp.product for dp in dashboard_context.data_products]
                    converter.update_products(products)
                    logger.info(f"✅ Loaded {len(products)} products for dashboard {dashboard_id}")
                else:
                    logger.info("🔄 No dashboard context, trying dashboard tables...")
                    # Fallback to dashboard tables
                    table_names = await get_dashboard_tables(dashboard_id)
                    if table_names:
                        products = await get_products_for_tables(pg_conn, table_names)
                        converter.update_products(products)
                        logger.info(f"✅ Loaded {len(products)} products from dashboard tables")
            except Exception as e:
                logger.error(f"❌ Error loading dashboard products: {e}")
                # Fallback to all products
                logger.info("🔄 Falling back to all products...")
                from postgres.product import get_all_products_by_mesh_id
                products = await get_all_products_by_mesh_id(pg_conn)
                converter.update_products(products)
                logger.info(f"✅ Loaded {len(products)} fallback products")
        else:
            logger.info("🔄 Loading basic product entities from MCP context...")
            # Load only basic product entities (no detailed schemas yet)
            try:
                logger.info("🔄 Searching for data product entities...")
                data_product_entities = await converter.mcp_context.search_entities(
                    converter.security_context,
                    entity_types=[EntityType.DATA_PRODUCT]
                )
                logger.info(f"✅ Found {len(data_product_entities)} data product entities")
                
                # Store entity metadata for later use, but don't load detailed schemas yet
                # This avoids the expensive get_entity_details calls during initialization
                converter._available_product_entities = data_product_entities
                logger.info(f"✅ Stored {len(data_product_entities)} product entities for lazy loading")
                
            except Exception as e:
                logger.error(f"❌ Error loading product entities from MCP context: {e}")
                # Fallback to all products only if really needed
                logger.info("🔄 Falling back to all products...")
                from postgres.product import get_all_products_by_mesh_id
                products = await get_all_products_by_mesh_id(pg_conn)
                converter.update_products(products)
                logger.info(f"✅ Loaded {len(products)} fallback products")
        
        logger.info("🎉 MCP converter creation completed")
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
    
    logger.info(f"🔄 Getting MCP converter for user {user_id}, dashboard {dashboard_id}")
    
    # Create cache key
    cache_key = f"{user_id}:{dashboard_id or 'global'}"
    logger.info(f"📋 Cache key: {cache_key}")
    
    # Check if we have a cached converter
    if cache_key in _user_converters:
        logger.info("🔍 Found cached converter, validating...")
        converter = _user_converters[cache_key]
        
        # Verify the converter is still valid
        if (converter.security_context and 
            converter.security_context.user_id == user_id and
            converter.dashboard_id == dashboard_id):
            logger.info("✅ Using valid cached converter")
            return converter
        else:
            # Remove invalid converter
            logger.info("🗑️ Removing invalid cached converter")
            del _user_converters[cache_key]
    
    # Create new converter
    logger.info("🔄 Creating new MCP converter...")
    converter = await MCPTextToSQLFactory.create_converter(
        pg_conn, user, access_token, dashboard_id
    )
    logger.info("✅ New MCP converter created")
    
    # Cache it
    logger.info("💾 Caching converter...")
    _user_converters[cache_key] = converter
    logger.info("✅ Converter cached")
    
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