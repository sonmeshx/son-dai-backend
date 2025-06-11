"""
MCP-Enhanced Text-to-SQL System

This module integrates the MCP context system with the text-to-SQL functionality,
providing the LLM with secure, filtered access to data entities for SQL generation.
"""

import logging
from typing import Dict, Any, List, Optional, Set
from dataclasses import dataclass
from enum import Enum
import asyncpg
import json
import asyncio
import re

from text2sql.text2sql import TextToSQL
from mcp.context import MCPContext, SecurityContext, EntityType, EntityMetadata
from mcp.tools import MCPTools, create_mcp_tools
from services.user_service import user_service
from postgres.product import Product, get_products_for_tables
from text2sql.dashboard_utils import get_dashboard_tables
from text2sql.conversation_utils import generate_conversation_title, create_conversation_metadata

logger = logging.getLogger(__name__)


class AnchorType(Enum):
    """Types of objects that can be anchored"""
    DASHBOARD = "dashboard"
    TILE = "tile"
    DATA_PRODUCT = "data_product"
    USER = "user"
    ORGANIZATION = "organization"


@dataclass(frozen=True)
class Anchor:
    """Anchor structure for referencing objects in the system"""
    id: str
    type: AnchorType
    name: str
    
    def to_dict(self) -> Dict[str, str]:
        """Convert anchor to dictionary for API response"""
        return {
            "id": self.id,
            "type": self.type.value,
            "name": self.name
        }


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
        
        # Add entity caching to avoid redundant queries
        self._cached_dashboards: Optional[List[EntityMetadata]] = None
        self._cached_tiles: Optional[List[EntityMetadata]] = None
        self._cached_data_products: Optional[List[EntityMetadata]] = None
        self._cache_loaded: bool = False
        
        # Anchor tracking
        self._mentioned_anchors: Set[Anchor] = set()
        
        logger.info("✅ MCPTextToSQL initialization completed")
    
    def add_anchor(self, anchor: Anchor):
        """Add an anchor to the mentioned objects set"""
        self._mentioned_anchors.add(anchor)
        logger.debug(f"📎 Added anchor: {anchor.type.value} '{anchor.name}' ({anchor.id})")
    
    def add_anchor_from_entity(self, entity_id: str, entity_type: EntityType, entity_name: str):
        """Add an anchor from entity information"""
        anchor_type_map = {
            EntityType.DASHBOARD: AnchorType.DASHBOARD,
            EntityType.TILE: AnchorType.TILE,
            EntityType.DATA_PRODUCT: AnchorType.DATA_PRODUCT
        }
        
        if entity_type in anchor_type_map:
            anchor = Anchor(
                id=entity_id,
                type=anchor_type_map[entity_type],
                name=entity_name
            )
            self.add_anchor(anchor)
    
    def get_anchors(self) -> List[Dict[str, str]]:
        """Get all mentioned anchors as dictionaries for API response"""
        return [anchor.to_dict() for anchor in self._mentioned_anchors]
    
    def clear_anchors(self):
        """Clear all tracked anchors (useful for new queries)"""
        self._mentioned_anchors.clear()
        logger.debug("📎 Cleared all anchors")
    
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
        
        # Create a much more compact MCP prompt to reduce token usage
        mcp_prompt = """

## MCP Data Context & Dashboard Cache Integration

### Query Types & Approach:
1. **Dashboard Queries** ("dashboard 1", "summarize dashboard 2", "dashboard performance")
   - Use CACHED dashboard data from dashboard service
   - No SQL generation needed - work with pre-computed tile values

2. **Data Queries** ("show me sales data", "query user table", "get average revenue")
   - Use SQL generation with data products/schemas
   - Generate Trino/SQL queries against raw data tables

### Tools Available:
Use available tools to discover data, analyze dashboards, get schemas, and execute SQL as needed.

### Workflow:
- Dashboard queries → Use dashboard service cache → Analyze tile values/trends
- Data queries → Use schema discovery → Generate SQL → Execute against tables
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
            
            # If dashboard_id looks like a name instead of an ID, try to resolve it
            dashboard_id = arguments.get("dashboard_id")
            if dashboard_id and not self._looks_like_id(dashboard_id):
                logger.info(f"Dashboard ID looks like a name, trying to resolve: {dashboard_id}")
                resolved_id = await self._resolve_dashboard_name_to_id(dashboard_id)
                if resolved_id:
                    arguments["dashboard_id"] = resolved_id
                    logger.info(f"Resolved dashboard name '{dashboard_id}' to ID: {resolved_id}")
                else:
                    logger.warning(f"Could not resolve dashboard name to ID: {dashboard_id}")
        
        elif tool_name == "get_entity_details":
            # If entity_id looks like a name, try to resolve it based on entity_type
            entity_id = arguments.get("entity_id")
            entity_type = arguments.get("entity_type")
            if entity_id and entity_type and not self._looks_like_id(entity_id):
                logger.info(f"Entity ID looks like a name, trying to resolve: {entity_id} (type: {entity_type})")
                if entity_type == "dashboard":
                    resolved_id = await self._resolve_dashboard_name_to_id(entity_id)
                    if resolved_id:
                        arguments["entity_id"] = resolved_id
                        logger.info(f"Resolved dashboard name '{entity_id}' to ID: {resolved_id}")
        
        result = await self.mcp_tools.execute_tool(tool_name, arguments, self.security_context)
        
        # TRACK ACCESSED ENTITIES: Add anchors for entities that were accessed by this tool
        try:
            self._add_anchors_from_tool_result(tool_name, result)
        except Exception as e:
            logger.warning(f"Could not add anchors from tool result: {e}")
        
        logger.info(f"MCP tool {tool_name} result: {json.dumps(result, indent=2, default=str)}")
        
        return result
    
    def _add_anchors_from_tool_result(self, tool_name: str, result: Dict[str, Any]):
        """Add anchors for entities accessed by MCP tools"""
        
        if tool_name == "search_entities":
            # For search_entities, add anchors for all returned entities
            entities = result.get("entities", [])
            for entity in entities:
                entity_id = entity.get("id")
                entity_name = entity.get("name", "Unknown")
                entity_type = entity.get("type")
                
                if entity_id and entity_type:
                    # Map string type to EntityType enum
                    type_mapping = {
                        "dashboard": EntityType.DASHBOARD,
                        "tile": EntityType.TILE,
                        "data_product": EntityType.DATA_PRODUCT
                    }
                    
                    if entity_type in type_mapping:
                        self.add_anchor_from_entity(entity_id, type_mapping[entity_type], entity_name)
                        logger.debug(f"📎 Added anchor for {entity_type}: {entity_name}")
        
        elif tool_name == "get_dashboard_context":
            # For dashboard context, add anchor for the dashboard
            dashboard = result.get("dashboard", {})
            dashboard_id = dashboard.get("id")
            dashboard_name = dashboard.get("name", "Unknown")
            
            if dashboard_id:
                self.add_anchor_from_entity(dashboard_id, EntityType.DASHBOARD, dashboard_name)
                logger.debug(f"📎 Added anchor for dashboard: {dashboard_name}")
        
        elif tool_name == "get_dashboard_data":
            # For dashboard data, add anchor for the dashboard
            dashboard = result.get("dashboard", {})
            dashboard_id = dashboard.get("id")
            dashboard_name = dashboard.get("name", "Unknown")
            
            if dashboard_id:
                self.add_anchor_from_entity(dashboard_id, EntityType.DASHBOARD, dashboard_name)
                logger.debug(f"📎 Added anchor for dashboard: {dashboard_name}")
        
        elif tool_name == "get_entity_details":
            # For entity details, add anchor for the specific entity
            entity_type = result.get("entity_type")
            details = result.get("details", {})
            entity_id = details.get("id")
            entity_name = details.get("name", "Unknown")
            
            if entity_id and entity_type:
                type_mapping = {
                    "dashboard": EntityType.DASHBOARD,
                    "tile": EntityType.TILE,
                    "data_product": EntityType.DATA_PRODUCT
                }
                
                if entity_type in type_mapping:
                    self.add_anchor_from_entity(entity_id, type_mapping[entity_type], entity_name)
                    logger.debug(f"📎 Added anchor for {entity_type}: {entity_name}")
        
        # Note: Other tools like execute_sql, get_table_schema don't return entities to anchor
    
    def _looks_like_id(self, value: str) -> bool:
        """Check if a value looks like an ID (ObjectId or UUID) rather than a human-readable name"""
        import re
        
        # Check for MongoDB ObjectId (24 hex characters)
        if re.match(r'^[0-9a-fA-F]{24}$', value):
            return True
        
        # Check for UUID format
        if re.match(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$', value):
            return True
        
        # If it contains spaces or special characters, it's likely a name
        if ' ' in value or '(' in value or ')' in value:
            return False
        
        return False
    
    async def _resolve_dashboard_name_to_id(self, dashboard_name: str) -> Optional[str]:
        """Try to resolve a dashboard name to its ID by searching using MCP tools"""
        try:
            # Use MCP search_entities tool instead of cached entities
            dashboards = await self.mcp_context.search_entities(
                self.security_context,
                entity_types=[EntityType.DASHBOARD]
            )
            
            # Look for exact name match
            for dashboard in dashboards:
                if dashboard.name == dashboard_name:
                    return dashboard.id
            
            # If no exact match, look for partial match
            for dashboard in dashboards:
                if dashboard_name.lower() in dashboard.name.lower():
                    logger.info(f"Found partial match: '{dashboard.name}' for query '{dashboard_name}'")
                    return dashboard.id
            
            return None
        except Exception as e:
            logger.error(f"Error resolving dashboard name to ID: {e}")
            return None
    
    async def _resolve_positional_dashboard_reference(self, dashboard_num: str) -> Optional[str]:
        """Resolve positional dashboard reference (1, 2, 3) to actual dashboard ID using MCP tools"""
        try:
            # Convert to integer position (1-based)
            position = int(dashboard_num)
            if position < 1:
                return None
            
            logger.info(f"🔍 Resolving positional reference: dashboard {position}")
            
            # Use MCP search_entities tool instead of cached entities
            dashboards = await self.mcp_context.search_entities(
                self.security_context,
                entity_types=[EntityType.DASHBOARD]
            )
            
            # Log available dashboards for better debugging
            dashboard_names = [d.name for d in dashboards]
            logger.info(f"🔍 Available dashboards ({len(dashboards)}): {dashboard_names}")
            
            # Check if position is valid
            if position > len(dashboards):
                logger.warning(f"❌ Position {position} exceeds available dashboards ({len(dashboards)})")
                if len(dashboards) > 0:
                    logger.info(f"💡 Available positions: 1-{len(dashboards)}")
                    logger.info(f"💡 Dashboard list: {', '.join(f'{i+1}. {d.name}' for i, d in enumerate(dashboards))}")
                return None
            
            # Get dashboard at position (convert to 0-based index)
            target_dashboard = dashboards[position - 1]
            logger.info(f"✅ Resolved dashboard {position} to: {target_dashboard.name} (ID: {target_dashboard.id})")
            return target_dashboard.id
            
        except (ValueError, IndexError) as e:
            logger.error(f"❌ Error resolving positional dashboard reference {dashboard_num}: {e}")
            return None
    
    async def generate_and_execute_with_retry(self, query: str, reset_chat: bool = False, max_retries: int = 3, query_building_steps: list = None) -> Dict[str, Any]:
        """Generate and execute SQL with retry logic and tool support"""
        
        # First check if this is a tool information query
        if self._is_tool_information_query(query):
            logger.info("🔧 Detected tool information query - handling directly")
            return self._handle_tool_information_query(query)
        
        # Check if this is a dashboard availability query
        if self._is_dashboard_availability_query(query):
            logger.info("📊 Detected dashboard availability query - handling directly")
            return await self._handle_dashboard_availability_query(query)
        
        # Check if this is a tile/metric availability query
        if self._is_tile_availability_query(query):
            logger.info("📈 Detected tile/metric availability query - handling directly")
            return await self._handle_tile_availability_query(query)
        
        # For all other queries, proceed with the normal MCP flow
        if query_building_steps is None:
            query_building_steps = []
        
        # Add context if we have security context
        if self.security_context:
            # DON'T populate cache here - let tools handle entity discovery on-demand
            logger.info("🔑 Security context available - using MCP tool-based approach")
        
        return await self._generate_sql_with_mcp_tools(query, reset_chat, query_building_steps)
    
    async def _enhance_prompt_with_context(self, user_query: str) -> str:
        """Create minimal enhanced prompt to reduce token usage"""
        
        # Get basic context summary efficiently
        try:
            context_summary = await self.mcp_context.get_context_summary(self.security_context)
            dashboard_count = context_summary.get('entity_counts', {}).get('dashboard', 0)
            data_product_count = context_summary.get('entity_counts', {}).get('data_product', 0)
            
            # Create very minimal context
            context_info = f"Available: {dashboard_count} dashboards, {data_product_count} data sources"
            
        except Exception as e:
            logger.warning(f"Could not get context summary: {e}")
            context_info = "Context available via MCP tools"
        
        # Return minimal enhanced query
        return f"{user_query}\n\nContext: {context_info}"
    
    async def generate_conversation_title(self, user_query: str) -> str:
        """Generate a conversation title based on the user query"""
        return generate_conversation_title(user_query)
    
    async def create_conversation_metadata(self, user_query: str) -> Dict[str, Any]:
        """Create conversation metadata based on the user query"""
        if not self.security_context:
            raise ValueError("User context not initialized. Call initialize_user_context() first.")
        
        return create_conversation_metadata(
            user_query=user_query,
            user_id=self.security_context.user_id,
            dashboard_id=self.dashboard_id
        )
    
    async def _analyze_query_intent(self, query: str) -> Dict[str, Any]:
        """Analyze query intent using simple patterns first, then LLM if needed"""
        
        # Try simple keyword analysis first (much faster, no tokens)
        simple_result = self._simple_query_analysis(query)
        if simple_result:
            logger.info(f"🚀 FAST PATH: Used simple analysis - {simple_result['query_type']}")
            return simple_result
        
        # Fall back to LLM analysis for complex queries
        logger.info("🧠 Analyzing query intent with LLM...")
        analysis_prompt = f"""Analyze the following user query and extract key information:

Query: "{query}"

Please provide a JSON response with the following structure:
{{
    "needs_dashboard_search": boolean,
    "needs_dashboard_data": boolean,
    "needs_data_product_search": boolean,
    "extracted_dashboard_name": string or null,
    "query_type": "dashboard_list" | "dashboard_analysis" | "dashboard_tiles" | "data_query" | "general",
    "intent_summary": "brief description of what the user wants"
}}

Guidelines:
- needs_dashboard_search: true if asking about available dashboards or dashboard lists
- needs_dashboard_data: true if asking for analysis, summary, performance, behavior, recent changes, or current state of a specific dashboard
- needs_data_product_search: true if asking about available data or tables for SQL generation
- extracted_dashboard_name: extract any dashboard name mentioned (e.g., "Construction Demo", "Sales Dashboard")
- query_type: categorize the main intent
- intent_summary: one sentence describing what the user wants

Key indicators for needs_dashboard_data (prioritize dashboard analysis over SQL):
- Summary requests: "summarize", "summary", "overview", "insights"
- Behavior analysis: "behavior", "behaviour", "trends", "performance", "how is", "status"
- Recent changes: "recent changes", "what changed", "latest", "recent activity"
- Current state: "current state", "what's happening", "how are things"
- Health/metrics: "health", "kpi", "metrics", "alerts", "issues", "problems"

Examples:
- "what dashboards are available" → needs_dashboard_search: true, query_type: "dashboard_list"
- "summarize the Construction Demo dashboard" → needs_dashboard_data: true, extracted_dashboard_name: "Construction Demo", query_type: "dashboard_analysis"
- "recent changes in Construction Demo" → needs_dashboard_data: true, extracted_dashboard_name: "Construction Demo", query_type: "dashboard_analysis"
- "how is the Sales Dashboard performing" → needs_dashboard_data: true, extracted_dashboard_name: "Sales Dashboard", query_type: "dashboard_analysis"
- "what tiles are in the Sales Dashboard" → needs_dashboard_search: true, extracted_dashboard_name: "Sales Dashboard", query_type: "dashboard_tiles"
- "show me sales data for last month" → needs_data_product_search: true, query_type: "data_query"

Respond with only the JSON object, no additional text."""

        try:
            result = await self.llm_provider.generate_response([
                {"role": "user", "content": analysis_prompt}
            ])
            
            analysis_text = result.get('response', '').strip()
            
            # Parse JSON response
            import json
            analysis = json.loads(analysis_text)
            
            logger.info(f"🧠 LLM query analysis: {analysis}")
            return analysis
            
        except Exception as e:
            logger.error(f"❌ Error analyzing query intent: {e}")
            # Fallback to keyword analysis
            return self._fallback_keyword_analysis(query)
    
    def _fallback_keyword_analysis(self, query: str) -> Dict[str, Any]:
        """Fallback keyword-based analysis if LLM analysis fails"""
        query_lower = query.lower()
        
        # Dashboard list queries - handle both singular and plural forms
        dashboard_list_patterns = [
            "what dashboard", "what dashboards", "which dashboard", "which dashboards", 
            "show me dashboard", "show me dashboards", "list dashboard", "list dashboards", 
            "available dashboard", "available dashboards", "dashboard i have", "dashboards i have",
            "dashboard do i have", "dashboards do i have", "my dashboard", "my dashboards", 
            "dashboard are available", "dashboards are available", "are available dashboard", 
            "are available dashboards", "dashboard available", "dashboards available"
        ]
        
        if any(pattern in query_lower for pattern in dashboard_list_patterns):
            return {
                "needs_dashboard_search": True,
                "needs_dashboard_data": False,
                "needs_data_product_search": False,
                "extracted_dashboard_name": None,
                "query_type": "dashboard_list",
                "intent_summary": "User wants to know what dashboards they have access to",
                "simple_analysis": True
            }
        
        # Data/SQL queries
        data_query_patterns = [
            "select ", "show me data", "what data", "get data", "find data",
            "sql", "query", "table", "schema", "average", "count", "sum"
        ]
        
        if any(pattern in query_lower for pattern in data_query_patterns):
            return {
                "needs_dashboard_search": False,
                "needs_dashboard_data": False, 
                "needs_data_product_search": True,
                "extracted_dashboard_name": None,
                "query_type": "data_query",
                "intent_summary": "User wants to query data",
                "simple_analysis": True
            }
        
        # Dashboard analysis queries
        analysis_patterns = [
            "summarize", "summary", "how is", "performance", "behavior",
            "recent changes", "what changed", "status", "health", "analysis"
        ]
        
        if any(pattern in query_lower for pattern in analysis_patterns):
            # Extract dashboard name if mentioned
            dashboard_name = None
            for word in ["construction", "demo", "sales", "finance", "marketing"]:
                if word in query_lower:
                    dashboard_name = word
                    break
                    
            return {
                "needs_dashboard_search": False,
                "needs_dashboard_data": True,
                "needs_data_product_search": False,
                "extracted_dashboard_name": dashboard_name,
                "query_type": "dashboard_analysis", 
                "intent_summary": "User wants dashboard analysis",
                "simple_analysis": True
            }
        
        # If no pattern matches, fall back to LLM analysis
        return None

    async def generate_sql(self, query: str, reset_chat: bool = True, query_building_steps: list = None) -> Dict[str, Any]:
        """Generate SQL with enhanced context and tool execution - INTEGRATED WITH PROPER TOOL CALLING"""
        
        # Clear anchors from any previous queries
        self.clear_anchors()
        
        logger.info(f"🎯 Processing query: {query}")
        
        # LIGHTWEIGHT APPROACH: Handle tool information queries without MCP system
        if self._is_tool_information_query(query):
            logger.info("🎯 TOOL INFORMATION QUERY: Bypassing MCP system")
            return self._handle_tool_information_query(query)
        
        # SIMPLE APPROACH: Check if this is a dashboard query first
        dashboard_number = self._extract_dashboard_number(query)
        if dashboard_number:
            logger.info(f"🎯 DASHBOARD QUERY DETECTED: Dashboard {dashboard_number}")
            return await self._handle_dashboard_query(query, dashboard_number, reset_chat, query_building_steps)
        
        # Check if this is a dashboard listing query (what dashboards are available, etc.)
        query_analysis = self._simple_query_analysis(query)
        if query_analysis and query_analysis.get("query_type") == "dashboard_list":
            logger.info(f"🎯 DASHBOARD LISTING QUERY DETECTED")
            return await self._handle_dashboard_listing_query(query, reset_chat, query_building_steps)
        
        # For regular queries, use the MCP tool-calling system
        logger.info("🔄 REGULAR QUERY: Using MCP tool-calling system")
        return await self._generate_sql_with_mcp_tools(query, reset_chat, query_building_steps)
    
    def _extract_dashboard_number(self, query: str) -> Optional[str]:
        """Simple extraction of dashboard number from query"""
        query_lower = query.lower()
        
        # Look for dashboard references
        if 'dashboard' not in query_lower:
            return None
        
        # Extract number
        numeric_match = re.search(r'dashboard\s+(\d+)', query, re.IGNORECASE)
        if numeric_match:
            return numeric_match.group(1)
        
        # Extract ordinals
        ordinal_patterns = {
            'first': '1', 'second': '2', 'third': '3', '1st': '1', '2nd': '2', '3rd': '3'
        }
        for ordinal, number in ordinal_patterns.items():
            if re.search(rf'\b{ordinal}\s+dashboard\b', query, re.IGNORECASE):
                return number
        
        return None
    
    async def _handle_dashboard_query(self, query: str, dashboard_number: str, reset_chat: bool, query_building_steps: list) -> Dict[str, Any]:
        """Handle dashboard-specific queries using cached dashboard data - NO CUSTOM SQL"""
        
        logger.info(f"🎯 Handling dashboard {dashboard_number} query using CACHED DATA")
        
        # Step 1: Resolve dashboard number to actual dashboard
        try:
            dashboard_id = await self._resolve_positional_dashboard_reference(dashboard_number)
            if not dashboard_id:
                return {
                    "sql": "",
                    "explanation": f"Dashboard {dashboard_number} not found. You may not have access to this dashboard or it may not exist.",
                    "execution_result": {"result_type": "error", "value": "Dashboard not found", "success": False},
                    "anchors": self.get_anchors()
                }
            
            logger.info(f"✅ Resolved dashboard {dashboard_number} to ID: {dashboard_id}")
            
        except Exception as e:
            logger.error(f"❌ Error resolving dashboard {dashboard_number}: {e}")
            return {
                "sql": "",
                "explanation": f"Error finding dashboard {dashboard_number}: {str(e)}",
                "execution_result": {"result_type": "error", "value": str(e), "success": False},
                "anchors": self.get_anchors()
            }
        
        # Step 2: Get CACHED dashboard data (not just context)
        try:
            logger.info(f"🔄 Getting CACHED dashboard data for dashboard {dashboard_id}")
            dashboard_data = await self.mcp_context.get_dashboard_data(dashboard_id, use_cache=True, security_ctx=self.security_context)
            
            if not dashboard_data:
                return {
                    "sql": "",
                    "explanation": f"Could not access dashboard {dashboard_number} data. You may not have permission to view this dashboard.",
                    "execution_result": {"result_type": "error", "value": "Access denied", "success": False},
                    "anchors": self.get_anchors()
                }
            
            logger.info(f"✅ Got CACHED dashboard data: {dashboard_data['name']} with {len(dashboard_data['tiles'])} tiles")
            
            # Add dashboard anchor
            self.add_anchor_from_entity(dashboard_id, EntityType.DASHBOARD, dashboard_data['name'])
            
        except Exception as e:
            logger.error(f"❌ Error getting cached dashboard data: {e}")
            return {
                "sql": "",
                "explanation": f"Error accessing dashboard {dashboard_number} data: {str(e)}",
                "execution_result": {"result_type": "error", "value": str(e), "success": False},
                "anchors": self.get_anchors()
            }
        
        # Step 3: Format cached data for LLM (focusing on actual data, not schemas)
        dashboard_info = self._format_cached_dashboard_data_for_llm(dashboard_data)
        
        # Step 4: Create enhanced query with ACTUAL DATA CONTEXT (not SQL schemas)
        enhanced_query = f"""User query: {query}

DASHBOARD DATA (CACHED):
{dashboard_info}

Based on the CURRENT DASHBOARD DATA above, provide insights about the dashboard's performance, tile values, trends, and any analysis requested. This is REAL DATA from the dashboard cache - use it to answer questions about current state, changes, performance, and insights.

DO NOT generate SQL queries - use the provided dashboard data to answer the question."""
        
        # Step 5: Call LLM with cached data context
        logger.info("🔄 Calling LLM with CACHED dashboard data (no SQL generation)")
        result = await super().generate_sql(enhanced_query, reset_chat=True, query_building_steps=query_building_steps)
        
        # Override SQL generation - this should be explanatory only
        result["sql"] = ""  # No SQL needed when using cached data
        result["execution_result"] = {
            "result_type": "dashboard_data", 
            "value": "Data retrieved from dashboard cache", 
            "success": True,
            "dashboard_data": dashboard_data
        }
        
        # Add anchors
        result["anchors"] = self.get_anchors()
        
        logger.info("✅ Dashboard query completed using CACHED DATA (no SQL execution)")
        return result
    
    def _format_cached_dashboard_data_for_llm(self, dashboard_data: Dict[str, Any]) -> str:
        """Format ACTUAL cached dashboard data for LLM analysis"""
        
        info_parts = [
            f"🎯 DASHBOARD: {dashboard_data['name']}",
            f"📝 Description: {dashboard_data.get('description', 'No description')}",
            f"📊 Total Tiles: {dashboard_data['tile_count']}"
        ]
        
        # Add current tile VALUES and performance data
        if dashboard_data.get('tiles'):
            info_parts.append(f"\n💡 CURRENT TILE DATA ({len(dashboard_data['tiles'])} tiles):")
            
            for i, tile in enumerate(dashboard_data['tiles'][:15], 1):  # Show more tiles since this is actual data
                tile_name = tile.get("name", "Unknown")
                current_value = tile.get("current_value")
                quality_score = tile.get("quality_score")
                error = tile.get("error")
                last_updated = tile.get("last_updated")
                
                # Format value display
                value_display = "No data"
                if error:
                    value_display = f"❌ Error: {error}"
                elif current_value is not None:
                    value_display = f"📈 {current_value}"
                    if quality_score is not None:
                        value_display += f" (quality: {quality_score:.1f}%)"
                
                # Format time information
                time_info = ""
                if last_updated:
                    time_info = f" | Updated: {last_updated}"
                
                info_parts.append(f"{i:2d}. {tile_name}: {value_display}{time_info}")
                
                # Add reference metrics if available
                ref_metrics = tile.get("reference_metrics")
                if ref_metrics:
                    trends = []
                    for ref_name, ref_data in ref_metrics.items():
                        if ref_data.get("value") is not None:
                            trends.append(f"{ref_name}: {ref_data['value']}")
                    if trends:
                        info_parts.append(f"     📊 Trends: {', '.join(trends)}")
                
                # Add tile anchor
                if tile.get("tile_id"):
                    self.add_anchor_from_entity(tile["tile_id"], EntityType.TILE, tile_name)
        
        # Add summary statistics
        if dashboard_data.get('tiles'):
            tiles = dashboard_data['tiles']
            tiles_with_data = sum(1 for t in tiles if t.get('current_value') is not None and t.get('error') is None)
            tiles_with_errors = sum(1 for t in tiles if t.get('error') is not None)
            total_tiles = len(tiles)
            
            info_parts.append(f"\n📊 DASHBOARD HEALTH:")
            info_parts.append(f"   ✅ Tiles with data: {tiles_with_data}/{total_tiles} ({tiles_with_data/total_tiles*100:.1f}%)")
            if tiles_with_errors > 0:
                info_parts.append(f"   ❌ Tiles with errors: {tiles_with_errors}")
            
            # Calculate quality average
            quality_scores = [t.get('quality_score') for t in tiles if t.get('quality_score') is not None]
            if quality_scores:
                avg_quality = sum(quality_scores) / len(quality_scores)
                info_parts.append(f"   📈 Average quality: {avg_quality:.1f}%")
        
        return "\n".join(info_parts)
    
    def _extract_tool_calls(self, response_text: str) -> List[Dict[str, Any]]:
        """Extract tool calls from LLM response text"""
        import re
        import json
        
        tool_calls = []
        
        # Pattern 1: Function call syntax - get_dashboard_context(dashboard_id="value")
        function_patterns = [
            r'search_entities\s*\(\s*([^)]+)\s*\)',
            r'get_entity_details\s*\(\s*([^)]+)\s*\)',
            r'get_dashboard_context\s*\(\s*([^)]+)\s*\)',
            r'get_context_summary\s*\(\s*([^)]*)?\s*\)',
            r'search_data_products\s*\(\s*([^)]+)\s*\)',
            r'get_tile_config\s*\(\s*([^)]+)\s*\)',
            r'get_dashboard_data\s*\(\s*([^)]+)\s*\)',
            r'get_tile_data\s*\(\s*([^)]+)\s*\)',
            r'get_dashboard_metrics\s*\(\s*([^)]+)\s*\)',
            r'get_dashboard_analysis\s*\(\s*([^)]+)\s*\)',
            r'get_distinct_values\s*\(\s*([^)]+)\s*\)',
            r'get_table_schema\s*\(\s*([^)]+)\s*\)',
            r'compare_dashboard_periods\s*\(\s*([^)]+)\s*\)',
            r'execute_sql\s*\(\s*([^)]+)\s*\)'
        ]
        
        for pattern in function_patterns:
            matches = re.finditer(pattern, response_text, re.IGNORECASE)
            for match in matches:
                tool_name = match.group(0).split('(')[0].strip()
                args_str = match.group(1)
                
                try:
                    arguments = self._parse_tool_arguments(args_str)
                    tool_calls.append({
                        "name": tool_name,
                        "arguments": arguments
                    })
                except Exception as e:
                    logger.warning(f"Could not parse function call arguments for {tool_name}: {args_str}, error: {e}")
        
        # Pattern 2: Tool/Parameters format - Tool: get_dashboard_context\nParameters: {"dashboard_id": "value"}
        # Use a more robust pattern that can handle nested JSON objects
        tool_param_pattern = r'Tool:\s*(\w+)\s*\n\s*Parameters:\s*(\{.*?\}(?:\s*\n|$))'
        matches = re.finditer(tool_param_pattern, response_text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        
        for match in matches:
            tool_name = match.group(1).strip()
            params_str = match.group(2).strip()
            
            # Try to find the complete JSON object by counting braces
            json_start = params_str.find('{')
            if json_start == -1:
                logger.warning(f"No opening brace found in parameters: {params_str}")
                continue
                
            # Find the matching closing brace
            brace_count = 0
            json_end = -1
            for i, char in enumerate(params_str[json_start:], json_start):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        json_end = i + 1
                        break
            
            if json_end == -1:
                logger.warning(f"No matching closing brace found in parameters: {params_str}")
                continue
                
            json_str = params_str[json_start:json_end]
            
            try:
                # Parse JSON parameters
                arguments = json.loads(json_str)
                tool_calls.append({
                    "name": tool_name,
                    "arguments": arguments
                })
                logger.info(f"Extracted tool call: {tool_name} with args: {arguments}")
            except json.JSONDecodeError as e:
                logger.warning(f"Could not parse JSON parameters for {tool_name}: {json_str}, error: {e}")
        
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
        
        # Handle boolean parameters
        for bool_param in ['use_cache', 'include_history', 'include_trends']:
            if f'{bool_param}=' in args_str:
                import re
                match = re.search(rf'{bool_param}\s*=\s*(true|false)', args_str, re.IGNORECASE)
                if match:
                    arguments[bool_param] = match.group(1).lower() == 'true'
        
        # Handle integer parameters
        for int_param in ['days_historical', 'limit']:
            if f'{int_param}=' in args_str:
                import re
                match = re.search(rf'{int_param}\s*=\s*(\d+)', args_str)
                if match:
                    arguments[int_param] = int(match.group(1))
        
        # Handle period parameters for dashboard comparison
        for period_param in ['current_period', 'comparison_period']:
            if f'{period_param}=' in args_str:
                import re
                match = re.search(rf'{period_param}\s*=\s*["\']([^"\']+)["\']', args_str)
                if match:
                    arguments[period_param] = match.group(1)
        
        # Handle table_name parameter for schema tools
        if 'table_name=' in args_str:
            import re
            match = re.search(r'table_name\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments['table_name'] = match.group(1)
        
        # Handle column_name parameter for distinct values
        if 'column_name=' in args_str:
            import re
            match = re.search(r'column_name\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments['column_name'] = match.group(1)
        
        # Handle sql parameter for execute_sql tool
        if 'sql=' in args_str:
            import re
            # Use a more flexible pattern to handle multiline SQL
            match = re.search(r'sql\s*=\s*["\']([^"\']+)["\']', args_str, re.DOTALL)
            if match:
                arguments['sql'] = match.group(1)
        
        # Handle description parameter for execute_sql tool
        if 'description=' in args_str:
            import re
            match = re.search(r'description\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments['description'] = match.group(1)
        
        return arguments
    
    def _format_tool_results(self, tool_results: List[Dict[str, Any]]) -> str:
        """Format tool execution results for LLM consumption"""
        if not tool_results:
            return "No tool results available."
        
        formatted_results = []
        for result in tool_results:
            tool_name = result.get("tool", "unknown")
            arguments = result.get("arguments", {})
            tool_result = result.get("result", {})
            error = result.get("error")
            
            if error:
                formatted_results.append(f"Tool: {tool_name}\nError: {error}")
                continue
            
            # Format results more concisely to reduce token usage
            if tool_name == "search_entities":
                entities = tool_result.get("entities", [])
                
                # Separate entities by type for clearer presentation
                dashboards = [e for e in entities if e.get('type') == 'dashboard']
                tiles = [e for e in entities if e.get('type') == 'tile']  
                data_products = [e for e in entities if e.get('type') == 'data_product']
                
                result_parts = []
                
                # Format dashboards prominently
                if dashboards:
                    dashboard_lines = []
                    for dashboard in dashboards[:5]:  # Limit for tokens
                        name = dashboard.get('name', 'Unknown')
                        desc = dashboard.get('description', 'No description')[:100]
                        dashboard_lines.append(f"📊 {name}: {desc}")
                    
                    result_parts.append(f"🎯 DASHBOARDS FOUND ({len(dashboards)}):\n" + "\n".join(dashboard_lines))
                    if len(dashboards) > 5:
                        result_parts[-1] += f"\n... and {len(dashboards) - 5} more dashboards"
                
                # Format tiles if present
                if tiles:
                    tile_lines = []
                    for tile in tiles[:5]:  # Limit for tokens
                        name = tile.get('name', 'Unknown')
                        desc = tile.get('description', 'No description')[:80]
                        tile_lines.append(f"📈 {name}: {desc}")
                    
                    result_parts.append(f"📊 DASHBOARD TILES ({len(tiles)}):\n" + "\n".join(tile_lines))
                    if len(tiles) > 5:
                        result_parts[-1] += f"\n... and {len(tiles) - 5} more tiles"
                
                # Format data products if present  
                if data_products:
                    dp_lines = []
                    for dp in data_products[:5]:  # Limit for tokens
                        name = dp.get('name', 'Unknown')
                        desc = dp.get('description', 'No description')[:80]
                        dp_lines.append(f"🗄️ {name}: {desc}")
                    
                    result_parts.append(f"📋 DATA PRODUCTS ({len(data_products)}):\n" + "\n".join(dp_lines))
                    if len(data_products) > 5:
                        result_parts[-1] += f"\n... and {len(data_products) - 5} more data products"
                
                # Combine all parts
                if result_parts:
                    formatted_results.append(f"Tool: {tool_name}\n" + "\n\n".join(result_parts))
                else:
                    formatted_results.append(f"Tool: {tool_name}\nNo entities found")
            
            elif tool_name == "get_entity_details":
                entity_type = tool_result.get("entity_type", "unknown")
                details = tool_result.get("details", {})
                
                if entity_type == "data_product":
                    tables = details.get("tables", [])
                    schema = details.get("schema", {})
                    formatted_results.append(f"Tool: {tool_name}\nData Product: {details.get('name', 'Unknown')}\nTables: {', '.join(tables[:3])}...\nFields: {len(schema.get('fields', []))}")
                else:
                    formatted_results.append(f"Tool: {tool_name}\nEntity: {details.get('name', 'Unknown')} ({entity_type})")
            
            elif tool_name == "get_table_schema":
                schema = tool_result.get("table_schema", {})
                fields = schema.get("fields", [])
                field_names = [f.get("name", "unknown") for f in fields[:10]]
                formatted_results.append(f"Tool: {tool_name}\nSchema fields: {', '.join(field_names)}..." if len(fields) > 10 else f"Tool: {tool_name}\nSchema fields: {', '.join(field_names)}")
            
            elif tool_name == "get_distinct_values":
                values = tool_result.get("distinct_values", [])
                formatted_results.append(f"Tool: {tool_name}\nValues: {', '.join(str(v) for v in values[:10])}..." if len(values) > 10 else f"Tool: {tool_name}\nValues: {', '.join(str(v) for v in values)}")
            
            elif tool_name == "get_dashboard_context":
                context = tool_result.get("dashboard", {})
                tiles = tool_result.get("tiles", [])
                data_products = tool_result.get("data_products", [])
                tile_count = context.get("tile_count", 0)
                
                dashboard_name = context.get('name', 'Unknown Dashboard')
                dashboard_desc = context.get('description', 'No description')
                
                # Create comprehensive dashboard summary
                summary_parts = [
                    f"🎯 DASHBOARD: {dashboard_name}",
                    f"📝 Description: {dashboard_desc}",
                    f"📊 Total Tiles: {tile_count}"
                ]
                
                # Add tile details if available
                if tiles:
                    tile_lines = []
                    for tile in tiles[:8]:  # Show more tiles since this is dashboard-specific
                        tile_name = tile.get("name", "Unknown")
                        tile_desc = tile.get("description", "No description")[:100]
                        tile_lines.append(f"  📈 {tile_name}: {tile_desc}")
                    
                    summary_parts.append(f"🔍 DASHBOARD TILES:")
                    summary_parts.extend(tile_lines)
                    if len(tiles) > 8:
                        summary_parts.append(f"  ... and {len(tiles) - 8} more tiles")
                
                # Add data source information
                if data_products:
                    dp_lines = []
                    for dp in data_products[:3]:  # Limit data products to save tokens
                        dp_name = dp.get("name", "Unknown")
                        tables = dp.get("tables", [])
                        table_info = f" (tables: {', '.join(tables[:2])}{'...' if len(tables) > 2 else ''})" if tables else ""
                        dp_lines.append(f"  🗄️ {dp_name}{table_info}")
                    
                    summary_parts.append(f"📋 DATA SOURCES ({len(data_products)}):")
                    summary_parts.extend(dp_lines)
                    if len(data_products) > 3:
                        summary_parts.append(f"  ... and {len(data_products) - 3} more data sources")
                
                formatted_results.append(f"Tool: {tool_name}\n" + "\n".join(summary_parts))
            
            elif tool_name == "get_dashboard_data":
                dashboard = tool_result.get("dashboard", {})
                tiles = tool_result.get("tiles", [])
                
                if tiles:
                    tile_list = []
                    for tile in tiles[:5]:  # Fewer tiles for data to save tokens
                        tile_name = tile.get("name", "Unknown")
                        tile_value = tile.get("current_value", "N/A")
                        tile_list.append(f"  • {tile_name}: {tile_value}")
                    
                    formatted_results.append(f"Tool: {tool_name}\nDashboard: {dashboard.get('name', 'Unknown')}\nTile Data:\n" + "\n".join(tile_list))
                    if len(tiles) > 5:
                        formatted_results[-1] += f"\n  ... and {len(tiles) - 5} more tiles"
                else:
                    formatted_results.append(f"Tool: {tool_name}\nDashboard: {dashboard.get('name', 'Unknown')} (no tile data)")
            
            elif tool_name == "get_dashboard_analysis":
                health_score = tool_result.get("health_score", "N/A")
                summary = tool_result.get("summary", "No summary available")[:200]
                formatted_results.append(f"Tool: {tool_name}\nHealth Score: {health_score}\nSummary: {summary}...")
            
            elif tool_name == "execute_sql":
                # Handle SQL execution results
                if tool_result.get("execution_summary"):
                    sql_summary = tool_result.get("execution_summary", "")
                    row_count = tool_result.get("row_count", 0)
                    columns = tool_result.get("columns", [])
                    
                    result_text = f"Tool: {tool_name}\n{sql_summary}\nColumns: {', '.join(columns)}"
                    
                    # Add sample data if available
                    if tool_result.get("sample_data") and row_count > 0:
                        result_text += f"\nSample data ({min(5, row_count)} of {row_count} rows):"
                        for i, row in enumerate(tool_result["sample_data"][:3], 1):  # Show fewer rows in summary
                            row_str = " | ".join(str(val) if val is not None else "NULL" for val in row)
                            result_text += f"\n  {i}. {row_str}"
                        if row_count > 3:
                            result_text += f"\n  ... and {row_count - 3} more rows"
                    
                    formatted_results.append(result_text)
                else:
                    # Handle error case
                    error_msg = tool_result.get("error", "Unknown error")
                    formatted_results.append(f"Tool: {tool_name}\nSQL Execution Error: {error_msg}")
            
            else:
                # For other tools, provide a brief summary
                formatted_results.append(f"Tool: {tool_name}\nResult: Available (use for detailed analysis)")
        
        return "\n\n".join(formatted_results)
    
    async def _ensure_products_loaded(self):
        """Ensure products are loaded for SQL generation (lazy loading from cache)"""
        if self._products_loaded:
            return
        
        logger.info("🔄 Lazy loading detailed product information for SQL generation...")
        
        try:
            # Get data products from cache instead of re-querying
            data_product_entities = await self.get_cached_entities([EntityType.DATA_PRODUCT])
            
            products = []
            for entity in data_product_entities:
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

    def _simple_query_analysis(self, query: str) -> Dict[str, Any]:
        """Fast keyword-based analysis for common query patterns to avoid LLM calls"""
        query_lower = query.lower().strip()
        
        # Dashboard list queries - handle both singular and plural forms
        dashboard_list_patterns = [
            "what dashboard", "what dashboards", "which dashboard", "which dashboards", 
            "show me dashboard", "show me dashboards", "list dashboard", "list dashboards", 
            "available dashboard", "available dashboards", "dashboard i have", "dashboards i have",
            "dashboard do i have", "dashboards do i have", "my dashboard", "my dashboards", 
            "dashboard are available", "dashboards are available", "are available dashboard", 
            "are available dashboards", "dashboard available", "dashboards available"
        ]
        
        if any(pattern in query_lower for pattern in dashboard_list_patterns):
            return {
                "needs_dashboard_search": True,
                "needs_dashboard_data": False,
                "needs_data_product_search": False,
                "extracted_dashboard_name": None,
                "query_type": "dashboard_list",
                "intent_summary": "User wants to know what dashboards they have access to",
                "simple_analysis": True
            }
        
        # Data/SQL queries
        data_query_patterns = [
            "select ", "show me data", "what data", "get data", "find data",
            "sql", "query", "table", "schema", "average", "count", "sum"
        ]
        
        if any(pattern in query_lower for pattern in data_query_patterns):
            return {
                "needs_dashboard_search": False,
                "needs_dashboard_data": False, 
                "needs_data_product_search": True,
                "extracted_dashboard_name": None,
                "query_type": "data_query",
                "intent_summary": "User wants to query data",
                "simple_analysis": True
            }
        
        # Dashboard analysis queries
        analysis_patterns = [
            "summarize", "summary", "how is", "performance", "behavior",
            "recent changes", "what changed", "status", "health", "analysis"
        ]
        
        if any(pattern in query_lower for pattern in analysis_patterns):
            # Extract dashboard name if mentioned
            dashboard_name = None
            for word in ["construction", "demo", "sales", "finance", "marketing"]:
                if word in query_lower:
                    dashboard_name = word
                    break
                    
            return {
                "needs_dashboard_search": False,
                "needs_dashboard_data": True,
                "needs_data_product_search": False,
                "extracted_dashboard_name": dashboard_name,
                "query_type": "dashboard_analysis", 
                "intent_summary": "User wants dashboard analysis",
                "simple_analysis": True
            }
        
        # If no pattern matches, fall back to LLM analysis
        return None

    async def _handle_dashboard_listing_query(self, query: str, reset_chat: bool, query_building_steps: list) -> Dict[str, Any]:
        """Handle dashboard listing queries using MCP tools instead of upfront loading"""
        
        logger.info("🎯 Handling dashboard listing query - using MCP tools")
        
        # Use the proper MCP tool-calling approach instead of loading all entities upfront
        return await self._generate_sql_with_mcp_tools(query, reset_chat, query_building_steps)

    async def get_cached_entities(self, entity_types: List[EntityType] = None) -> List[EntityMetadata]:
        """Get entities from cache, loading them once if not already cached"""
        
        if not self._cache_loaded:
            logger.info("🔄 Loading and caching entities for the first time...")
            
            # Load all entity types at once for efficiency
            try:
                all_entities = await self.mcp_context.search_entities(
                    self.security_context,
                    entity_types=None  # Get all types
                )
                
                # Separate by type for caching
                self._cached_dashboards = [e for e in all_entities if e.entity_type == EntityType.DASHBOARD]
                self._cached_tiles = [e for e in all_entities if e.entity_type == EntityType.TILE] 
                self._cached_data_products = [e for e in all_entities if e.entity_type == EntityType.DATA_PRODUCT]
                
                self._cache_loaded = True
                
                logger.info(f"✅ Cached entities: {len(self._cached_dashboards)} dashboards, "
                           f"{len(self._cached_tiles)} tiles, {len(self._cached_data_products)} data products")
                
            except Exception as e:
                logger.error(f"❌ Error caching entities: {e}")
                return []
        
        # Return requested entity types from cache
        if entity_types is None:
            entity_types = list(EntityType)
        
        result = []
        for entity_type in entity_types:
            if entity_type == EntityType.DASHBOARD and self._cached_dashboards:
                result.extend(self._cached_dashboards)
            elif entity_type == EntityType.TILE and self._cached_tiles:
                result.extend(self._cached_tiles)
            elif entity_type == EntityType.DATA_PRODUCT and self._cached_data_products:
                result.extend(self._cached_data_products)
        
        logger.info(f"📋 Retrieved {len(result)} entities from cache for types: {[et.value for et in entity_types]}")
        return result

    async def _generate_sql_with_mcp_tools(self, query: str, reset_chat: bool, query_building_steps: list) -> Dict[str, Any]:
        """Generate SQL using the proper MCP tool-calling system"""
        
        if reset_chat:
            logger.info("Resetting chat history")
            self._initialize_chat_history()
        
        # Get MCP tools in the format expected by call_llm_with_tools
        mcp_tool_definitions = await self._get_available_tools()
        
        # Convert MCP tool definitions to the format expected by call_llm_with_tools
        tools_for_llm = []
        for tool_def in mcp_tool_definitions:
            tools_for_llm.append({
                "type": "function", 
                "function": {
                    "name": tool_def["name"],
                    "description": tool_def["description"],
                    "parameters": tool_def["inputSchema"]
                }
            })
        
        logger.info(f"🔧 Prepared {len(tools_for_llm)} MCP tools for LLM")
        
        # Prepare the user message
        user_message = query
        if len(self.chat_history) <= 1:  # Only system message exists
            # This is the first user message, use the original query
            pass
        else:
            # For subsequent messages, add a reference to the schema
            user_message = f"Using SCHEMA_ID: {self.schema_id}, answer the following: {query}"
        
        # Use a temporary chat history for this specific query
        temp_chat_history = self.chat_history.copy()
        temp_chat_history.append({"role": "user", "content": user_message})
        
        # Call LLM with MCP tools using the proper tool-calling mechanism
        from routes.llm_conversation import call_llm_with_tools, parse_tool_calls, clean_content
        
        try:
            logger.info("🔄 Calling LLM with MCP tools...")
            llm_response = await call_llm_with_tools(temp_chat_history, tools_for_llm, "anthropic")
            
            if "error" in llm_response:
                logger.error(f"❌ LLM error: {llm_response['error']}")
                return {
                    "sql": "",
                    "explanation": f"Error calling LLM: {llm_response['error']}",
                    "execution_result": {"result_type": "error", "value": llm_response['error'], "success": False},
                    "anchors": self.get_anchors()
                }
            
            # Extract content from the correct structure
            response_content = ""
            tokens_used = llm_response.get("tokens_used", 0)
            
            if "choices" in llm_response and llm_response["choices"]:
                choice = llm_response["choices"][0]
                if "message" in choice and "content" in choice["message"]:
                    response_content = choice["message"]["content"]
            
            logger.info(f"✅ Got LLM response with {tokens_used} tokens")
            logger.info(f"🔍 Raw response content length: {len(response_content)}")
            logger.info(f"🔍 Raw response preview: {response_content[:300]}...")
            
            # Parse and execute any tool calls
            tool_calls = parse_tool_calls(response_content)
            
            if tool_calls:
                logger.info(f"🔧 Found {len(tool_calls)} tool calls, executing...")
                
                # Execute tool calls
                tool_results = []
                for tool_call in tool_calls:
                    tool_name = tool_call["function"]["name"]
                    try:
                        arguments = json.loads(tool_call["function"]["arguments"])
                        logger.info(f"🔧 Executing tool: {tool_name} with args: {arguments}")
                        
                        result = await self._execute_tool(tool_name, arguments)
                        tool_results.append({
                            "tool": tool_name,
                            "arguments": arguments,
                            "result": result
                        })
                        
                        logger.info(f"✅ Tool {tool_name} executed successfully")
                        
                    except Exception as e:
                        logger.error(f"❌ Error executing tool {tool_name}: {e}")
                        tool_results.append({
                            "tool": tool_name,
                            "arguments": arguments,
                            "error": str(e)
                        })
                
                # If we executed tools, call LLM again with the results
                if tool_results:
                    logger.info("🔄 Calling LLM again with tool results...")
                    
                    # Format tool results for LLM
                    tool_results_text = self._format_tool_results(tool_results)
                    
                    # Add tool results to chat history
                    temp_chat_history.append({"role": "assistant", "content": response_content})
                    temp_chat_history.append({"role": "user", "content": f"Tool execution results:\n\n{tool_results_text}\n\nBased on these results, please provide your final answer. Be sure to include a clear explanation of what you found."})
                    
                    # Call LLM again without tools (just for final response)
                    from routes.llm_conversation import call_llm_with_provider
                    final_response = await call_llm_with_provider(temp_chat_history, "anthropic")
                    
                    if "error" not in final_response:
                        response_content = final_response.get("response", response_content)
                        tokens_used += final_response.get("tokens_used", 0)
                        logger.info(f"✅ Got final response after tool execution, total tokens: {tokens_used}")
                        logger.info(f"🔍 Final response preview: {response_content[:300]}...")
            
            # Intelligent content cleaning - preserve meaningful content
            cleaned_content = self._intelligent_clean_content(response_content)
            logger.info(f"🔍 After intelligent cleaning - length: {len(cleaned_content)}")
            
            # Check if we have any meaningful content after cleaning
            if not cleaned_content.strip():
                logger.warning("⚠️ Cleaned content is empty, using original response")
                cleaned_content = response_content
            
            # Parse the final response
            result = self._parse_response(cleaned_content)
            result["tokens_used"] = tokens_used
            result["anchors"] = self.get_anchors()
            
            # IMPORTANT: Ensure explanation is not empty for informational responses
            if not result.get("is_sql_response", True) and not result.get("explanation", "").strip():
                logger.warning("⚠️ Informational response has empty explanation, using cleaned content")
                result["explanation"] = cleaned_content.strip()
            
            logger.info(f"🔍 Final result - SQL length: {len(result.get('sql', ''))}, Explanation length: {len(result.get('explanation', ''))}, Is SQL: {result.get('is_sql_response', 'Unknown')}")
            
            # Clean SQL if present
            if result.get("sql"):
                result["sql"] = self._clean_sql_query(result["sql"])
            
            return result
            
        except Exception as e:
            logger.error(f"❌ Error in MCP tool-calling system: {e}")
            return {
                "sql": "",
                "explanation": f"Error in MCP system: {str(e)}",
                "execution_result": {"result_type": "error", "value": str(e), "success": False},
                "anchors": self.get_anchors()
            }

    def _intelligent_clean_content(self, content: str) -> str:
        """Intelligently clean content while preserving meaningful text"""
        import re
        
        logger.info(f"🧹 Starting intelligent cleaning of content (length: {len(content)})")
        
        # First, extract any meaningful content that appears OUTSIDE of tool/thinking blocks
        # Split content into sections
        parts = []
        current_pos = 0
        
        # Find all tool and thinking blocks
        pattern = r'(<thinking>.*?</thinking>|<tool>.*?</tool>)'
        matches = list(re.finditer(pattern, content, re.DOTALL | re.IGNORECASE))
        
        for match in matches:
            # Add content before this match
            before_match = content[current_pos:match.start()].strip()
            if before_match:
                parts.append(before_match)
            current_pos = match.end()
        
        # Add content after the last match
        after_last = content[current_pos:].strip()
        if after_last:
            parts.append(after_last)
        
        # Join meaningful parts
        meaningful_content = '\n\n'.join(parts).strip()
        
        # If we have meaningful content, use it
        if meaningful_content:
            logger.info(f"🧹 Found meaningful content outside blocks (length: {len(meaningful_content)})")
            # Still clean up any remaining artifacts
            meaningful_content = re.sub(r'\{\s*"name"\s*:\s*"[^"]*",\s*"parameters"\s*:\s*\{[^}]*\}\s*\}', '', meaningful_content, flags=re.DOTALL)
            meaningful_content = re.sub(r'^Tool:\s*\w+\s*$', '', meaningful_content, flags=re.MULTILINE)
            meaningful_content = re.sub(r'^Parameters:\s*\{.*?\}', '', meaningful_content, flags=re.MULTILINE | re.DOTALL)
            meaningful_content = re.sub(r'\n\s*\n', '\n\n', meaningful_content)
            meaningful_content = re.sub(r'\n{3,}', '\n\n', meaningful_content)
            return meaningful_content.strip()
        
        # If no meaningful content found outside blocks, try to extract from cleaned version
        logger.info("🧹 No meaningful content found outside blocks, trying full clean")
        cleaned = clean_content(content)
        
        if cleaned.strip():
            logger.info(f"🧹 Full clean produced content (length: {len(cleaned)})")
            return cleaned
        
        # Last resort: try to find any text that looks like natural language
        logger.info("🧹 Last resort: looking for natural language patterns")
        sentences = re.findall(r'[A-Z][^.!?]*[.!?]', content)
        if sentences:
            natural_text = ' '.join(sentences[:3])  # Take first 3 sentences
            logger.info(f"🧹 Found natural language (length: {len(natural_text)})")
            return natural_text
        
        logger.warning("🧹 No meaningful content could be extracted")
        return ""

    def _parse_response(self, response: str) -> Dict:
        """Enhanced parse response with better handling for informational content"""
        logger.info(f"🔍 Parsing response - length: {len(response)}")
        
        # First check what we received
        if not response or not response.strip():
            logger.warning("⚠️ Empty response received in _parse_response")
            return {
                "sql": "",
                "explanation": "No response received from the LLM.",
                "full_response": response,
                "is_sql_response": False
            }
        
        # ADDITIONAL CLEANING: Remove any remaining tool calls or thinking that might have leaked through
        import re
        
        # Remove any remaining <thinking> blocks
        cleaned_response = re.sub(r'<thinking>.*?</thinking>', '', response, flags=re.DOTALL | re.IGNORECASE)
        
        # Remove any remaining <tool> blocks  
        cleaned_response = re.sub(r'<tool>.*?</tool>', '', cleaned_response, flags=re.DOTALL | re.IGNORECASE)
        
        # Remove any JSON tool calls that might be left
        cleaned_response = re.sub(r'\{\s*"name"\s*:\s*"[^"]*",\s*"parameters"\s*:\s*\{[^}]*\}\s*\}', '', cleaned_response, flags=re.DOTALL | re.IGNORECASE)
        
        # Remove any "Tool:" prefixed lines
        cleaned_response = re.sub(r'^Tool:\s*\w+\s*$', '', cleaned_response, flags=re.MULTILINE | re.IGNORECASE)
        
        # Remove any "Parameters:" prefixed lines  
        cleaned_response = re.sub(r'^Parameters:\s*\{.*?\}', '', cleaned_response, flags=re.MULTILINE | re.DOTALL | re.IGNORECASE)
        
        # Clean up extra whitespace
        cleaned_response = re.sub(r'\n\s*\n', '\n\n', cleaned_response)  # Multiple newlines to double newlines
        cleaned_response = cleaned_response.strip()
        
        logger.info(f"🔍 After additional cleaning - length: {len(cleaned_response)}")
        
        # Call parent method with cleaned response
        result = super()._parse_response(cleaned_response)
        
        # Add debugging for the result
        logger.info(f"🔍 Parse result - SQL: {bool(result.get('sql'))}, "
                   f"Explanation length: {len(result.get('explanation', ''))}, "
                   f"Is SQL: {result.get('is_sql_response')}")
        
        # If it's an informational response but explanation is empty, investigate
        if not result.get('is_sql_response', True) and not result.get('explanation', '').strip():
            logger.warning("⚠️ Informational response has empty explanation after cleaning - investigating...")
            logger.info(f"🔍 Original response first 500 chars: '{response[:500]}'")
            logger.info(f"🔍 Cleaned response: '{cleaned_response[:500]}'")
            
            # If we still have no content, provide a fallback message
            if not cleaned_response.strip():
                logger.error("❌ No content remaining after cleaning")
                result["explanation"] = "Response received but content could not be extracted after cleaning tool calls."
            else:
                result["explanation"] = cleaned_response.strip()
        
        return result

    def _is_tool_information_query(self, query: str) -> bool:
        """Detect if query is asking for tool information"""
        query_lower = query.lower().strip()
        
        tool_info_patterns = [
            "what tools", "which tools", "available tools", "list tools",
            "tools are there", "tools available", "what functions", 
            "available functions", "what can you do", "capabilities"
        ]
        
        return any(pattern in query_lower for pattern in tool_info_patterns)
    
    def _handle_tool_information_query(self, query: str) -> Dict[str, Any]:
        """Handle tool information queries without using MCP system"""
        
        tool_info = """I have access to 14 specialized tools organized into three categories:

**🔍 Search and Discovery Tools:**
- `search_entities` - Find dashboards, tiles, or data products
- `get_entity_details` - Get detailed information about a specific item
- `get_dashboard_context` - Get comprehensive dashboard context
- `get_context_summary` - Get overview of all available entities
- `search_data_products` - Find data tables for SQL queries

**📊 Dashboard Analysis Tools:**
- `get_dashboard_data` - Get current dashboard tile values
- `get_tile_data` - Get specific visualization data
- `get_dashboard_metrics` - Get dashboard KPIs and metrics
- `get_dashboard_analysis` - Get intelligent dashboard insights
- `compare_dashboard_periods` - Compare performance over time
- `get_tile_config` - Get visualization configuration

**🗄️ SQL and Data Tools:**
- `get_table_schema` - Get detailed table structure
- `get_distinct_values` - Get unique column values
- `execute_sql` - Execute SQL queries and get results

These tools let me help you analyze dashboards, discover data sources, generate SQL queries, and provide insights. What would you like to explore?"""
        
        return {
            "sql": "",
            "explanation": tool_info,
            "execution_result": {
                "result_type": "information",
                "value": tool_info,
                "success": True
            },
            "retries": 0,
            "tokens_used": 0,  # No LLM call needed
            "is_sql_response": False,
            "anchors": self.get_anchors()
        }

    def _is_dashboard_availability_query(self, query: str) -> bool:
        """
        Check if the query is asking about available dashboards
        
        Args:
            query: The user query
            
        Returns:
            True if this is a dashboard availability query
        """
        query_lower = query.lower().strip()
        
        dashboard_availability_patterns = [
            # Direct dashboard questions
            "what dashboards are available",
            "list all dashboards", 
            "show me dashboards",
            "which dashboards do i have",
            "what dashboards can i access",
            "available dashboards",
            "dashboards available",
            "show dashboards",
            "list dashboards",
            
            # Question format
            "what dashboards",
            "which dashboards",
            "how many dashboards",
            
            # With access/permission context
            "dashboards i can see",
            "dashboards i have access to",
        ]
        
        return any(pattern in query_lower for pattern in dashboard_availability_patterns)
    
    async def _handle_dashboard_availability_query(self, query: str) -> Dict[str, Any]:
        """
        Handle dashboard availability queries by returning actual dashboard data directly
        
        Args:
            query: The user query
            
        Returns:
            Response with actual dashboard information
        """
        try:
            # Use the search_entities tool to get actual dashboards
            dashboard_results = await self._execute_tool("search_entities", {
                "entity_types": ["dashboard"],
                "limit": 50
            })
            
            if "error" in dashboard_results:
                return {
                    "sql": "",
                    "explanation": f"I encountered an error while retrieving dashboard information: {dashboard_results['error']}",
                    "execution_result": {
                        "result_type": "error",
                        "value": dashboard_results['error'],
                        "success": False
                    },
                    "retries": 0,
                    "conversation_id": getattr(self, 'conversation_id', None),
                    "message_id": getattr(self, 'message_id', None),
                    "mcp_context_used": True,
                    "available_entities": []
                }
            
            # Parse the dashboard results - try different possible keys
            dashboards = []
            if "results" in dashboard_results:
                dashboards = dashboard_results["results"]
            elif "entities" in dashboard_results:
                dashboards = dashboard_results["entities"]
            elif "dashboards" in dashboard_results:
                dashboards = dashboard_results["dashboards"]
            else:
                # Log the actual structure to debug
                logger.warning(f"Unexpected search_entities response structure: {list(dashboard_results.keys())}")
                # Try to find any list of dictionaries that might be the results
                for key, value in dashboard_results.items():
                    if isinstance(value, list) and value and isinstance(value[0], dict):
                        if "name" in value[0] or "id" in value[0]:
                            dashboards = value
                            logger.info(f"Found dashboards in key '{key}': {len(dashboards)} items")
                            break
            
            logger.info(f"🔍 Found {len(dashboards)} dashboards in search results")
            
            if not dashboards:
                explanation = "No dashboards are currently available in your organization."
            elif len(dashboards) == 1:
                dashboard = dashboards[0]
                explanation = f"There is 1 dashboard available:\n\n**{dashboard['name']}**"
                if dashboard.get('description'):
                    explanation += f" - {dashboard['description']}"
                explanation += f"\n\nYou can ask me to show data from this dashboard or ask questions about its metrics."
            else:
                explanation = f"There are {len(dashboards)} dashboards available:\n\n"
                for i, dashboard in enumerate(dashboards, 1):
                    explanation += f"{i}. **{dashboard['name']}**"
                    if dashboard.get('description'):
                        explanation += f" - {dashboard['description']}"
                    explanation += "\n"
                explanation += "\nYou can ask me to show data from any of these dashboards or ask questions about their metrics."
            
            # Convert dashboard results to available_entities format
            available_entities = []
            for dashboard in dashboards:
                available_entities.append({
                    "id": dashboard.get("id"),
                    "type": "dashboard", 
                    "name": dashboard.get("name")
                })
            
            return {
                "sql": "",
                "explanation": explanation,
                "execution_result": {
                    "result_type": "information",
                    "value": explanation,
                    "success": True
                },
                "retries": 0,
                "conversation_id": getattr(self, 'conversation_id', None),
                "message_id": getattr(self, 'message_id', None),
                "mcp_context_used": True,
                "available_entities": available_entities
            }
            
        except Exception as e:
            logger.error(f"Error handling dashboard availability query: {e}")
            return {
                "sql": "",
                "explanation": f"I encountered an error while retrieving dashboard information. Please try again.",
                "execution_result": {
                    "result_type": "error", 
                    "value": str(e),
                    "success": False
                },
                "retries": 0,
                "conversation_id": getattr(self, 'conversation_id', None),
                "message_id": getattr(self, 'message_id', None),
                "mcp_context_used": True,
                "available_entities": []
            }

    def _is_tile_availability_query(self, query: str) -> bool:
        """
        Check if the query is asking about available tiles/metrics
        
        Args:
            query: The user query
            
        Returns:
            True if this is a tile/metric availability query
        """
        query_lower = query.lower().strip()
        
        tile_availability_patterns = [
            # Direct tile questions
            "what tiles are available",
            "list all tiles",
            "show me tiles", 
            "which tiles do i have",
            "available tiles",
            "tiles available",
            "show tiles",
            "list tiles",
            
            # Metric questions
            "what metrics are available",
            "list all metrics",
            "show me metrics",
            "available metrics", 
            "metrics available",
            "show metrics",
            "list metrics",
            
            # Question format
            "what tiles",
            "which tiles",
            "how many tiles",
            "what metrics",
            "which metrics", 
            "how many metrics",
        ]
        
        return any(pattern in query_lower for pattern in tile_availability_patterns)
    
    async def _handle_tile_availability_query(self, query: str) -> Dict[str, Any]:
        """
        Handle tile/metric availability queries by returning actual tile data directly
        
        Args:
            query: The user query
            
        Returns:
            Response with actual tile information
        """
        try:
            # Use the search_entities tool to get actual tiles
            tile_results = await self._execute_tool("search_entities", {
                "entity_types": ["tile"],
                "limit": 50
            })
            
            if "error" in tile_results:
                return {
                    "sql": "",
                    "explanation": f"I encountered an error while retrieving tile information: {tile_results['error']}",
                    "execution_result": {
                        "result_type": "error",
                        "value": tile_results['error'],
                        "success": False
                    },
                    "retries": 0,
                    "conversation_id": getattr(self, 'conversation_id', None),
                    "message_id": getattr(self, 'message_id', None),
                    "mcp_context_used": True,
                    "available_entities": []
                }
            
            # Parse the tile results - try different possible keys
            tiles = []
            if "results" in tile_results:
                tiles = tile_results["results"]
            elif "entities" in tile_results:
                tiles = tile_results["entities"]
            elif "tiles" in tile_results:
                tiles = tile_results["tiles"]
            else:
                # Log the actual structure to debug
                logger.warning(f"Unexpected search_entities response structure: {list(tile_results.keys())}")
                # Try to find any list of dictionaries that might be the results
                for key, value in tile_results.items():
                    if isinstance(value, list) and value and isinstance(value[0], dict):
                        if "name" in value[0] or "id" in value[0]:
                            tiles = value
                            logger.info(f"Found tiles in key '{key}': {len(tiles)} items")
                            break
            
            logger.info(f"🔍 Found {len(tiles)} tiles in search results")
            
            if not tiles:
                explanation = "No tiles/metrics are currently available in your organization."
            elif len(tiles) == 1:
                tile = tiles[0]
                explanation = f"There is 1 tile/metric available:\n\n**{tile['name']}**"
                if tile.get('description'):
                    explanation += f" - {tile['description']}"
                explanation += f"\n\nYou can ask me questions about this metric or request to see its current value."
            else:
                explanation = f"There are {len(tiles)} tiles/metrics available:\n\n"
                for i, tile in enumerate(tiles, 1):
                    explanation += f"{i}. **{tile['name']}**"
                    if tile.get('description'):
                        explanation += f" - {tile['description']}"
                    explanation += "\n"
                explanation += "\nYou can ask me questions about any of these metrics or request to see their current values."
            
            # Convert tile results to available_entities format
            available_entities = []
            for tile in tiles:
                available_entities.append({
                    "id": tile.get("id"),
                    "type": "tile",
                    "name": tile.get("name")
                })
            
            return {
                "sql": "",
                "explanation": explanation,
                "execution_result": {
                    "result_type": "information",
                    "value": explanation,
                    "success": True
                },
                "retries": 0,
                "conversation_id": getattr(self, 'conversation_id', None),
                "message_id": getattr(self, 'message_id', None),
                "mcp_context_used": True,
                "available_entities": available_entities
            }
            
        except Exception as e:
            logger.error(f"Error handling tile availability query: {e}")
            return {
                "sql": "",
                "explanation": f"I encountered an error while retrieving tile information. Please try again.",
                "execution_result": {
                    "result_type": "error",
                    "value": str(e),
                    "success": False
                },
                "retries": 0,
                "conversation_id": getattr(self, 'conversation_id', None),
                "message_id": getattr(self, 'message_id', None),
                "mcp_context_used": True,
                "available_entities": []
            }


class MCPTextToSQLFactory:
    """Factory for creating MCP-enhanced TextToSQL instances"""
    
    @staticmethod
    async def create_converter(
        pg_conn: asyncpg.Connection,
        user: dict,
        access_token: str = None,
        dashboard_id: str = None
    ) -> MCPTextToSQL:
        """Create and initialize an MCP TextToSQL converter with minimal upfront loading"""
        
        user_id = user.get("sub")
        if not user_id:
            raise ValueError("User ID not found in user token")
        
        logger.info(f"🏭 Creating lightweight MCP converter for user {user_id}")
        
        # Create the converter
        logger.info("🔄 Instantiating MCPTextToSQL...")
        converter = MCPTextToSQL(pg_conn, dashboard_id, user_id)
        logger.info("✅ MCPTextToSQL instantiated")
        
        # Initialize user context (lightweight - just security context)
        logger.info("🔄 Initializing user security context...")
        await converter.initialize_user_context(user, access_token)
        logger.info("✅ User security context initialized")
        
        # DO NOT load products/schemas upfront - defer until actually needed
        logger.info("✅ MCP converter creation completed (lightweight initialization)")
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


async def generate_query_conversation_title(user_query: str) -> str:
    """
    Utility function to generate a conversation title from a user query.
    This can be used by API endpoints without needing a full MCP converter.
    
    Args:
        user_query: The user's query string
        
    Returns:
        A concise, descriptive conversation title
    """
    return generate_conversation_title(user_query)


async def create_query_conversation_metadata(
    user_query: str, 
    user_id: str, 
    dashboard_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Utility function to create conversation metadata from a user query.
    This can be used by API endpoints without needing a full MCP converter.
    
    Args:
        user_query: The user's query string
        user_id: ID of the user making the query
        dashboard_id: Optional dashboard ID if query is dashboard-specific
        
    Returns:
        Dictionary containing conversation metadata
    """
    return create_conversation_metadata(user_query, user_id, dashboard_id) 