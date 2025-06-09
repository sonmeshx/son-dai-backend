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

## MCP Data Context

### Entity Types:
- **Data Products**: Tables/schemas for SQL generation
- **Dashboards**: UI containers (NOT for SQL)
- **Tiles**: Individual metrics/visualizations

### Core Tools:
- `search_entities` - Find available entities
- `get_entity_details` - Get entity details (use entity_id + entity_type)
- `search_data_products` - Find data tables with schemas
- `get_table_schema` - Get table structure (use full table name)
- `get_distinct_values` - Get column values (use table_name + column_name)

### Tool Format:
Tool: tool_name
Parameters: {"param": "value"}

### Workflow:
1. **SQL queries**: Use `search_data_products` → `get_table_schema` → generate SQL
2. **Schema info**: Use exact table names like `iceberg.foundation."table_name"`
3. **Verify columns**: Use `get_distinct_values` for filter values

### Critical:
- Use data products for SQL, NOT dashboards
- Check actual schemas before generating SQL
- Verify column names and values exist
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
        
        logger.info(f"MCP tool {tool_name} result: {json.dumps(result, indent=2, default=str)}")
        
        return result
    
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
        """Try to resolve a dashboard name to its ID by searching"""
        try:
            # Search for dashboards with this name
            entities = await self.mcp_context.search_entities(
                self.security_context,
                entity_types=[EntityType.DASHBOARD],
                query=dashboard_name
            )
            
            # Look for exact name match
            for entity in entities:
                if entity.name == dashboard_name:
                    return entity.id
            
            # If no exact match, look for partial match
            for entity in entities:
                if dashboard_name.lower() in entity.name.lower():
                    logger.info(f"Found partial match: '{entity.name}' for query '{dashboard_name}'")
                    return entity.id
            
            return None
        except Exception as e:
            logger.error(f"Error resolving dashboard name to ID: {e}")
            return None
    
    async def generate_and_execute_with_retry(
        self, 
        query: str, 
        max_retries: int = 2, 
        reset_chat: bool = True,
        query_building_steps: list = None
    ) -> Dict[str, Any]:
        """Enhanced generate and execute with MCP context and conversation metadata"""
        
        if not self.security_context:
            raise ValueError("User context not initialized. Call initialize_user_context() first.")
        
        # Generate conversation metadata for the query
        try:
            conversation_metadata = await self.create_conversation_metadata(query)
            logger.info(f"📝 Generated conversation title: '{conversation_metadata['title']}'")
        except Exception as e:
            logger.warning(f"Could not generate conversation metadata: {e}")
            conversation_metadata = {
                "title": "Data Query",
                "type": "general",
                "user_id": self.security_context.user_id,
                "dashboard_id": self.dashboard_id
            }
        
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
        result = await super().generate_and_execute_with_retry(query, max_retries, reset_chat, query_building_steps)
        
        # Add conversation metadata to the result
        result["conversation_metadata"] = conversation_metadata
        
        return result
    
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
        """Use LLM to analyze query intent and extract relevant entities"""
        
        # Temporary debug override for Construction Demo queries
        query_lower = query.lower()
        if ("construction demo" in query_lower and 
            any(keyword in query_lower for keyword in ["summarize", "summary", "recent changes", "changes in", "analyze", "analysis"])):
            logger.info("🎯 Debug override: Detected Construction Demo analysis query")
            return {
                "needs_dashboard_search": True,
                "needs_dashboard_data": True,
                "needs_data_product_search": False,
                "extracted_dashboard_name": "Construction Demo",
                "query_type": "dashboard_analysis",
                "intent_summary": "User wants analysis of Construction Demo dashboard"
            }
        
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
            # Use the parent class's LLM to analyze the query
            analysis_result = await super().generate_sql(analysis_prompt, reset_chat=False)
            response_text = analysis_result.get("explanation", "")
            
            # Extract JSON from the response
            import json
            import re
            
            # Look for JSON object in the response
            json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', response_text, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
                try:
                    analysis = json.loads(json_str)
                    logger.info(f"🧠 LLM query analysis: {analysis}")
                    return analysis
                except json.JSONDecodeError as e:
                    logger.warning(f"Failed to parse LLM analysis JSON: {e}")
            
            # Fallback to empty analysis
            logger.warning("Could not extract valid JSON from LLM analysis, using fallback")
            return {
                "needs_dashboard_search": False,
                "needs_dashboard_data": False,
                "needs_data_product_search": False,
                "extracted_dashboard_name": None,
                "query_type": "general",
                "intent_summary": "General query"
            }
            
        except Exception as e:
            logger.error(f"Error in LLM query analysis: {e}")
            # Fallback to keyword-based detection
            return self._fallback_keyword_analysis(query)
    
    def _fallback_keyword_analysis(self, query: str) -> Dict[str, Any]:
        """Fallback keyword-based analysis if LLM analysis fails"""
        query_lower = query.lower()
        
        needs_dashboard_search = any(keyword in query_lower for keyword in [
            "dashboard", "dashboards", "available dashboard", "what dashboard", 
            "show dashboard", "list dashboard", "dashboard available",
            "tiles in", "tiles available", "what tiles", "dashboard tiles",
            "tiles in dashboard", "tiles in the", "dashboard contains"
        ])
        
        needs_dashboard_data = any(keyword in query_lower for keyword in [
            # Summary and analysis keywords
            "summarize", "summary", "analyze", "analysis", "overview", "insights",
            "recent changes", "changes in", "what changed", "what's changed", "behavior", "behaviour",
            "trends", "trending", "performance", "how is", "how are", "status of", "state of",
            
            # Dashboard-specific analysis
            "dashboard state", "dashboard data", "dashboard performance", "dashboard metrics", 
            "dashboard analysis", "dashboard health", "dashboard summary", "dashboard overview",
            "dashboard trends", "dashboard behavior", "dashboard behaviour",
            
            # Comparison and temporal analysis
            "compare dashboard", "dashboard comparison", "recent activity", "latest changes",
            "current state", "current status", "what's happening", "what is happening",
            "how things are", "how are things", "what's going on", "what is going on",
            
            # Performance and health indicators
            "health score", "performance score", "kpi", "metrics", "indicators",
            "alerts", "warnings", "issues", "problems", "anomalies"
        ]) or (
            (("show me" in query_lower and "dashboard" in query_lower) and not ("all dashboard" in query_lower or "available dashboard" in query_lower)) or
            ("provide" in query_lower and ("dashboard" in query_lower or "overview" in query_lower)) or
            ("give me" in query_lower and "dashboard" in query_lower) or
            ("tell me about" in query_lower and "dashboard" in query_lower)
        )
        
        needs_data_product_search = any(keyword in query_lower for keyword in [
            "data available", "what data", "data product", "data source", 
            "table available", "what table", "show data"
        ])
        
        # Try to extract dashboard name using simple patterns
        extracted_dashboard_name = None
        import re
        
        # Look for quoted dashboard names
        quoted_match = re.search(r'"([^"]+)"', query)
        if quoted_match:
            potential_name = quoted_match.group(1)
            if "dashboard" in potential_name.lower() or len(potential_name.split()) > 1:
                extracted_dashboard_name = potential_name
        
        # Look for common dashboard name patterns
        if not extracted_dashboard_name:
            dashboard_patterns = [
                r'(\w+\s+\w+)\s+dashboard',
                r'dashboard\s+(\w+\s+\w+)',
                r'the\s+(\w+\s+\w+)\s+dashboard'
            ]
            for pattern in dashboard_patterns:
                match = re.search(pattern, query, re.IGNORECASE)
                if match:
                    extracted_dashboard_name = match.group(1).title()
                    break
        
        # Determine query type
        if needs_dashboard_data:
            query_type = "dashboard_analysis"
        elif needs_dashboard_search and ("tiles" in query_lower):
            query_type = "dashboard_tiles"
        elif needs_dashboard_search:
            query_type = "dashboard_list"
        elif needs_data_product_search:
            query_type = "data_query"
        else:
            query_type = "general"
        
        return {
            "needs_dashboard_search": needs_dashboard_search,
            "needs_dashboard_data": needs_dashboard_data,
            "needs_data_product_search": needs_data_product_search,
            "extracted_dashboard_name": extracted_dashboard_name,
            "query_type": query_type,
            "intent_summary": f"Query about {query_type.replace('_', ' ')}"
        }

    async def generate_sql(self, query: str, reset_chat: bool = True, query_building_steps: list = None) -> Dict[str, Any]:
        """Generate SQL with enhanced context and tool execution"""
        
        # Clear anchors from any previous queries
        self.clear_anchors()
        
        # Enhance the query with context
        enhanced_query = await self._enhance_prompt_with_context(query)
        
        # Use LLM to analyze query intent instead of hardcoded keywords
        logger.info("🧠 Analyzing query intent with LLM...")
        query_analysis = await self._analyze_query_intent(query)
        
        needs_dashboard_search = query_analysis.get("needs_dashboard_search", False)
        needs_dashboard_data = query_analysis.get("needs_dashboard_data", False)
        needs_data_product_search = query_analysis.get("needs_data_product_search", False)
        extracted_dashboard_name = query_analysis.get("extracted_dashboard_name")
        query_type = query_analysis.get("query_type", "general")
        
        logger.info(f"🎯 Query analysis: type={query_type}, dashboard_search={needs_dashboard_search}, "
                   f"dashboard_data={needs_dashboard_data}, data_search={needs_data_product_search}, "
                   f"extracted_name='{extracted_dashboard_name}'")
        
        # Proactively execute MCP tools if needed
        tool_results = []
        if self.security_context and (needs_dashboard_search or needs_data_product_search or needs_dashboard_data):
            logger.info(f"🔍 Detected query needs MCP tools based on LLM analysis")
            logger.info(f"🔍 Security context available: user_id={self.security_context.user_id}, orgs={len(self.security_context.organization_ids)}")
            logger.info(f"🎯 PROACTIVE EXECUTION PATH: Will execute tools before calling LLM")
            
            if needs_dashboard_search or needs_dashboard_data:
                try:
                    logger.info("🔄 Proactively searching for dashboards...")
                    
                    # Use extracted dashboard name from LLM analysis
                    dashboard_query = extracted_dashboard_name
                    logger.info(f"🎯 Using LLM-extracted dashboard name: '{dashboard_query}'")
                    
                    # Add timeout to prevent hanging
                    try:
                        logger.info(f"🔄 Calling mcp_context.search_entities with query='{dashboard_query}'")
                        dashboard_entities = await asyncio.wait_for(
                            self.mcp_context.search_entities(
                                self.security_context,
                                entity_types=[EntityType.DASHBOARD],
                                query=dashboard_query
                            ),
                            timeout=60.0  # 60 second timeout
                        )
                        logger.info(f"✅ search_entities returned {len(dashboard_entities)} results")
                    except asyncio.TimeoutError:
                        logger.error("❌ Dashboard search timed out after 60 seconds")
                        tool_results.append({
                            "tool": "search_entities",
                            "arguments": {"entity_types": ["dashboard"], "query": dashboard_query},
                            "error": "Search operation timed out"
                        })
                        dashboard_entities = []
                    except Exception as search_error:
                        logger.error(f"❌ Dashboard search failed with error: {search_error}")
                        import traceback
                        logger.error(f"❌ Search error traceback: {traceback.format_exc()}")
                        tool_results.append({
                            "tool": "search_entities",
                            "arguments": {"entity_types": ["dashboard"], "query": dashboard_query},
                            "error": str(search_error)
                        })
                        dashboard_entities = []
                    
                    logger.info(f"✅ Found {len(dashboard_entities)} dashboards: {[e.name for e in dashboard_entities]}")
                    
                    if dashboard_entities:
                        tool_results.append({
                            "tool": "search_entities",
                            "arguments": {"entity_types": ["dashboard"], "query": dashboard_query},
                            "result": {"entities": [
                                {
                                    "id": e.id,
                                    "name": e.name,
                                    "type": e.entity_type.value,
                                    "description": e.description
                                } for e in dashboard_entities
                            ]}
                        })
                        logger.info(f"✅ Added search_entities result to tool_results")
                        
                        # If this is a dashboard data query, get the actual dashboard data
                        if needs_dashboard_data and dashboard_entities:
                            logger.info("🔄 Getting dashboard data for analysis query...")
                            for entity in dashboard_entities[:1]:  # Just get the first match
                                try:
                                    logger.info(f"🔄 Getting dashboard data for: {entity.name} (ID: {entity.id})")
                                    
                                    # Check if this is a summary/analysis query - use the intelligent analysis tool
                                    query_lower = query.lower()
                                    is_analysis_query = any(keyword in query_lower for keyword in [
                                        "summarize", "summary", "analyze", "analysis", "performance", "health",
                                        "insights", "overview", "status", "how is", "what's happening"
                                    ])
                                    
                                    dashboard_analysis = None
                                    if is_analysis_query:
                                        logger.info("🧠 Using intelligent dashboard analysis for summary/analysis query")
                                        
                                        # Get intelligent dashboard analysis
                                        try:
                                            logger.info(f"🔄 Calling mcp_context.get_dashboard_analysis with id='{entity.id}'")
                                            dashboard_analysis = await asyncio.wait_for(
                                                self.mcp_context.get_dashboard_analysis(
                                                    entity.id, True, self.security_context
                                                ),
                                                timeout=60.0  # 60 second timeout
                                            )
                                            logger.info(f"✅ get_dashboard_analysis returned data: {dashboard_analysis is not None}")
                                            if dashboard_analysis:
                                                logger.info(f"✅ Dashboard analysis has health score: {dashboard_analysis.get('health_score', 'N/A')}")
                                        except asyncio.TimeoutError:
                                            logger.error(f"❌ Dashboard analysis retrieval timed out for {entity.name}")
                                            dashboard_analysis = None
                                        except Exception as analysis_error:
                                            logger.error(f"❌ Dashboard analysis retrieval failed: {analysis_error}")
                                            import traceback
                                            logger.error(f"❌ Analysis error traceback: {traceback.format_exc()}")
                                            dashboard_analysis = None
                                        
                                        if dashboard_analysis:
                                            logger.info(f"✅ Got dashboard analysis for {entity.name}")
                                            
                                            tool_results.append({
                                                "tool": "get_dashboard_analysis",
                                                "arguments": {"dashboard_id": entity.id, "use_cache": True},
                                                "result": dashboard_analysis
                                            })
                                            logger.info(f"✅ Added get_dashboard_analysis result to tool_results")
                                            break
                                        else:
                                            logger.warning(f"❌ No dashboard analysis returned for {entity.name}, falling back to basic data")
                                    
                                    # Fallback to basic dashboard data if analysis failed or not an analysis query
                                    if not is_analysis_query or (is_analysis_query and not dashboard_analysis):
                                        logger.info("📊 Using basic dashboard data")
                                    
                                        # Get dashboard data using the MCP context
                                        try:
                                            logger.info(f"🔄 Calling mcp_context.get_dashboard_data with id='{entity.id}'")
                                            dashboard_data = await asyncio.wait_for(
                                                self.mcp_context.get_dashboard_data(
                                                    entity.id, False, self.security_context
                                                ),
                                                timeout=60.0  # 60 second timeout
                                            )
                                            logger.info(f"✅ get_dashboard_data returned data: {dashboard_data is not None}")
                                            if dashboard_data:
                                                logger.info(f"✅ Dashboard data has {len(dashboard_data.get('tiles', []))} tiles")
                                        except asyncio.TimeoutError:
                                            logger.error(f"❌ Dashboard data retrieval timed out for {entity.name}")
                                            dashboard_data = None
                                        except Exception as data_error:
                                            logger.error(f"❌ Dashboard data retrieval failed: {data_error}")
                                            import traceback
                                            logger.error(f"❌ Data error traceback: {traceback.format_exc()}")
                                            dashboard_data = None
                                        
                                        if dashboard_data:
                                            logger.info(f"✅ Got dashboard data: {len(dashboard_data.get('tiles', []))} tiles")
                                            
                                            # Format dashboard data for the LLM
                                            formatted_data = {
                                                "dashboard": {
                                                    "id": dashboard_data["dashboard_id"],
                                                    "name": dashboard_data["name"],
                                                    "description": dashboard_data["description"],
                                                    "tile_count": dashboard_data["tile_count"]
                                                },
                                                "tiles": []
                                            }
                                            
                                            for tile in dashboard_data["tiles"]:
                                                tile_info = {
                                                    "id": tile["tile_id"],
                                                    "name": tile["name"],
                                                    "description": tile.get("description"),
                                                    "current_value": tile["current_value"],
                                                    "quality_score": tile["quality_score"],
                                                    "error": tile["error"],
                                                    "last_updated": tile["last_updated"],
                                                    "reference_values": []
                                                }
                                                
                                                # Include reference values if available
                                                if tile.get("reference_metrics"):
                                                    for ref_name, ref_data in tile["reference_metrics"].items():
                                                        tile_info["reference_values"].append({
                                                            "name": ref_name,
                                                            "value": ref_data["value"],
                                                            "type": ref_data["type"]
                                                        })
                                                
                                                formatted_data["tiles"].append(tile_info)
                                            
                                            tool_results.append({
                                                "tool": "get_dashboard_data",
                                                "arguments": {"dashboard_id": entity.id, "use_cache": False},
                                                "result": formatted_data
                                            })
                                            logger.info(f"✅ Added get_dashboard_data result to tool_results")
                                            logger.info(f"✅ Got dashboard data for {entity.name}")
                                            break
                                        else:
                                            logger.warning(f"❌ No dashboard data returned for {entity.name}")
                                except Exception as e:
                                    logger.error(f"❌ Error getting dashboard data for {entity.name}: {e}")
                                    import traceback
                                    logger.error(f"❌ Full traceback: {traceback.format_exc()}")
                    else:
                        logger.warning("❌ No dashboard entities found")
                        tool_results.append({
                            "tool": "search_entities",
                            "arguments": {"entity_types": ["dashboard"], "query": dashboard_query},
                            "result": {"entities": []},
                            "message": "No dashboards found matching the query"
                        })
                    
                    # If we found a specific dashboard and the query is about tiles, get dashboard context
                    if dashboard_entities and query_type == "dashboard_tiles" and not needs_dashboard_data:
                        logger.info("🔄 Getting dashboard context for tiles query...")
                        for entity in dashboard_entities[:1]:  # Just get the first match
                            try:
                                logger.info(f"🔄 Getting context for dashboard: {entity.name} (ID: {entity.id})")
                                
                                # Add timeout to dashboard context retrieval
                                try:
                                    dashboard_context = await asyncio.wait_for(
                                        self.mcp_context.get_dashboard_context(
                                            entity.id, self.security_context
                                        ),
                                        timeout=60.0  # 60 second timeout
                                    )
                                except asyncio.TimeoutError:
                                    logger.error(f"❌ Dashboard context retrieval timed out for {entity.name}")
                                    dashboard_context = None
                                
                                if dashboard_context:
                                    logger.info(f"✅ Got dashboard context: {dashboard_context.metadata.name}, tiles: {dashboard_context.tile_count}, data_products: {len(dashboard_context.data_products)}")
                                    
                                    result_data = {
                                        "dashboard": {
                                            "id": dashboard_context.metadata.id,
                                            "name": dashboard_context.metadata.name,
                                            "description": dashboard_context.metadata.description,
                                            "tile_count": dashboard_context.tile_count
                                        },
                                        "data_products": [
                                            {
                                                "name": dp.metadata.name,
                                                "description": dp.metadata.description,
                                                "tables": dp.tables
                                            }
                                            for dp in dashboard_context.data_products
                                        ]
                                    }
                                    
                                    # Include tile information if available
                                    if hasattr(dashboard_context, 'tiles') and dashboard_context.tiles:
                                        result_data["tiles"] = dashboard_context.tiles
                                        logger.info(f"✅ Including {len(dashboard_context.tiles)} tile details")
                                    
                                    tool_results.append({
                                        "tool": "get_dashboard_context",
                                        "arguments": {"dashboard_id": entity.id},
                                        "result": result_data
                                    })
                                    logger.info(f"✅ Got dashboard context for {entity.name}")
                                    break
                                else:
                                    logger.warning(f"❌ No dashboard context returned for {entity.name}")
                            except Exception as e:
                                logger.error(f"❌ Error getting dashboard context for {entity.name}: {e}")
                                import traceback
                                logger.error(f"❌ Full traceback: {traceback.format_exc()}")
                    
                except Exception as e:
                    logger.error(f"❌ Error searching for dashboards: {e}")
                    import traceback
                    logger.error(f"❌ Full traceback: {traceback.format_exc()}")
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
                            }
                            for e in data_product_entities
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
        else:
            if not self.security_context:
                logger.error("❌ No security context available for tool execution")
            else:
                logger.info("ℹ️ No tools needed based on analysis")
        
        # Log the tool results we collected
        logger.info(f"🔍 Collected {len(tool_results)} tool results from proactive execution")
        for i, result in enumerate(tool_results):
            logger.info(f"🔍 Tool result {i+1}: {result['tool']} - {'success' if 'result' in result else 'error'}")
        
        # If we have tool results, create an enhanced prompt with the results
        if tool_results:
            logger.info(f"🎯 PROACTIVE PATH: Using {len(tool_results)} proactive tool results")
            tool_results_text = self._format_tool_results(tool_results)
            
            logger.info(f"🔄 Creating enhanced prompt with {len(tool_results)} tool results")
            logger.info(f"🔄 Tool results text length: {len(tool_results_text)} characters")
            
            enhanced_query_with_tools = f"""{enhanced_query}

## Available Context Information

I've searched your available entities and found the following:

{tool_results_text}

**IMPORTANT**: I have already executed all necessary tools and provided the results above. Please provide a complete answer based on this actual data from your environment. 

**DO NOT suggest using additional tools or make tool calls** - all the data needed to answer the query is provided above. Focus on analyzing and presenting the information that's already available.

For "recent changes" or temporal analysis, if dashboard analysis data is provided above, use the insights, alerts, and performance data to identify what has changed or needs attention. If comparison data is needed but not provided, acknowledge the limitation and focus on the current state analysis available."""
            
            logger.info(f"🔄 Enhanced query length: {len(enhanced_query_with_tools)} characters")
            logger.info(f"🔄 Enhanced query preview: {enhanced_query_with_tools[:300]}...")
            
            # Generate response with the tool results included
            logger.info("🔄 Calling super().generate_sql with enhanced query...")
            result = await super().generate_sql(enhanced_query_with_tools, reset_chat, query_building_steps)
            
            # Debug: Log the result to see if tool calls are in the response
            logger.info(f"🔍 PROACTIVE PATH: LLM response length: {len(result.get('explanation', ''))}")
            logger.info(f"🔍 PROACTIVE PATH: Response preview: {result.get('explanation', '')[:300]}...")
            
            # Check if the LLM still suggested tool calls despite the enhanced prompt
            response_text = result.get("explanation", "")
            suggested_tool_calls = self._extract_tool_calls(response_text)
            if suggested_tool_calls:
                logger.warning(f"⚠️ PROACTIVE PATH: LLM still suggested {len(suggested_tool_calls)} tool calls despite enhanced prompt!")
                for i, call in enumerate(suggested_tool_calls):
                    logger.warning(f"⚠️ PROACTIVE PATH: Suggested tool {i+1}: {call['name']} with args {call['arguments']}")
                
                # Execute the additional tool calls suggested by the LLM
                logger.info(f"🔄 PROACTIVE PATH: Executing {len(suggested_tool_calls)} additional tool calls")
                
                additional_tool_results = []
                for tool_call in suggested_tool_calls:
                    try:
                        logger.info(f"🔄 PROACTIVE PATH: Executing additional tool: {tool_call['name']} with args: {tool_call['arguments']}")
                        
                        # Add timeout to tool execution
                        try:
                            additional_result = await asyncio.wait_for(
                                self._execute_tool(tool_call["name"], tool_call["arguments"]),
                                timeout=60.0  # 60 second timeout
                            )
                        except asyncio.TimeoutError:
                            logger.error(f"❌ Additional tool execution timed out for {tool_call['name']}")
                            additional_result = {"error": "Tool execution timed out after 60 seconds"}
                        
                        logger.info(f"✅ PROACTIVE PATH: Additional tool {tool_call['name']} executed successfully")
                        additional_tool_results.append({
                            "tool": tool_call["name"],
                            "arguments": tool_call["arguments"],
                            "result": additional_result
                        })
                    except Exception as e:
                        logger.error(f"❌ PROACTIVE PATH: Error executing additional tool {tool_call['name']}: {e}")
                        import traceback
                        logger.error(f"❌ PROACTIVE PATH: Full traceback: {traceback.format_exc()}")
                        additional_tool_results.append({
                            "tool": tool_call["name"],
                            "arguments": tool_call["arguments"],
                            "error": str(e)
                        })
                
                # If we executed additional tools, send the results back to the LLM for a final response
                if additional_tool_results:
                    logger.info(f"🔄 PROACTIVE PATH: Sending {len(additional_tool_results)} additional tool results back to LLM")
                    additional_tool_results_text = self._format_tool_results(additional_tool_results)
                    
                    # Create a follow-up prompt with the additional tool results
                    final_follow_up_query = f"""Based on all the information below, please provide a complete answer to the original query: "{query}"

## Previously Retrieved Information:
{tool_results_text}

## Additional Tool Results:
{additional_tool_results_text}

Please provide a clear, comprehensive response based on all this information. Do not suggest any additional tools."""
                    
                    # Get final response from LLM
                    logger.info("🔄 PROACTIVE PATH: Getting final response with all tool results")
                    final_result = await super().generate_sql(final_follow_up_query, False, query_building_steps)
                    
                    # Clean any remaining tool calls from the final response
                    final_sql = final_result.get('sql', '')
                    final_explanation = final_result.get('explanation', '')
                    
                    # Remove any tool call text from the explanation
                    tool_pattern = r'Tool:\s*\w+\s*Parameters:\s*\{[^}]*\}'
                    final_explanation = re.sub(tool_pattern, '', final_explanation, flags=re.MULTILINE | re.DOTALL)
                    final_explanation = final_explanation.strip()
                    
                    # Update the result with cleaned content
                    final_result['explanation'] = final_explanation
                    
                    # Update token usage
                    final_result["tokens_used"] = result.get("tokens_used", 0) + final_result.get("tokens_used", 0)
                    
                    # Add anchors to the result
                    final_result["anchors"] = self.get_anchors()
                    
                    logger.info("✅ PROACTIVE PATH: Generated final response with all tool results")
                    return final_result
                else:
                    logger.info("ℹ️ PROACTIVE PATH: No additional tool results to process")
            else:
                logger.info("✅ PROACTIVE PATH: LLM did not suggest additional tool calls")
            
            # Clean any tool calls from the main result too
            main_sql = result.get('sql', '')
            main_explanation = result.get('explanation', '')
            
            # Remove any tool call text from the explanation  
            tool_pattern = r'Tool:\s*\w+\s*Parameters:\s*\{[^}]*\}'
            main_explanation = re.sub(tool_pattern, '', main_explanation, flags=re.MULTILINE | re.DOTALL)
            main_explanation = main_explanation.strip()
            
            # Update the result with cleaned content
            result['explanation'] = main_explanation
            
            # Add anchors to the result
            result["anchors"] = self.get_anchors()
            
            logger.info("✅ Generated response with proactive MCP tool results")
            return result
        else:
            logger.info("ℹ️ No tool results collected, proceeding with normal flow")
        
        # No proactive tools needed, try the original approach
        # Check if this query might need SQL generation (load products if needed)
        needs_sql_generation = not (needs_dashboard_search and not needs_data_product_search)
        if needs_sql_generation:
            await self._ensure_products_loaded()
        
        # Call parent method to get initial response
        logger.info("🔄 FALLBACK PATH: No proactive tools executed, calling LLM directly")
        initial_result = await super().generate_sql(enhanced_query, reset_chat, query_building_steps)
        
        # Check if the response contains tool calls that need to be executed (fallback)
        response_text = initial_result.get("explanation", "")
        
        logger.info(f"🔍 FALLBACK PATH: Checking for tool calls in LLM response (length: {len(response_text)})")
        logger.info(f"🔍 FALLBACK PATH: Response preview: {response_text[:200]}...")
        
        # Look for tool calls in the response (e.g., search_entities(...))
        tool_calls = self._extract_tool_calls(response_text)
        
        logger.info(f"🔍 FALLBACK PATH: Extracted {len(tool_calls)} tool calls from response")
        for i, call in enumerate(tool_calls):
            logger.info(f"🔍 FALLBACK PATH: Tool call {i+1}: {call['name']} with args {call['arguments']}")
        
        if tool_calls and self.security_context:
            logger.info(f"🔄 FALLBACK PATH: Executing {len(tool_calls)} tool calls from LLM response")
            
            # Execute the tools and collect results
            fallback_tool_results = []
            for tool_call in tool_calls:
                try:
                    logger.info(f"🔄 Executing tool: {tool_call['name']} with args: {tool_call['arguments']}")
                    
                    # Add timeout to tool execution
                    try:
                        result = await asyncio.wait_for(
                            self._execute_tool(tool_call["name"], tool_call["arguments"]),
                            timeout=60.0  # 60 second timeout
                        )
                    except asyncio.TimeoutError:
                        logger.error(f"❌ Tool execution timed out for {tool_call['name']}")
                        result = {"error": "Tool execution timed out after 60 seconds"}
                    
                    logger.info(f"✅ Tool {tool_call['name']} executed successfully")
                    fallback_tool_results.append({
                        "tool": tool_call["name"],
                        "arguments": tool_call["arguments"],
                        "result": result
                    })
                except Exception as e:
                    logger.error(f"❌ Error executing tool {tool_call['name']}: {e}")
                    import traceback
                    logger.error(f"❌ Full traceback: {traceback.format_exc()}")
                    fallback_tool_results.append({
                        "tool": tool_call["name"],
                        "arguments": tool_call["arguments"],
                        "error": str(e)
                    })
            
            # If we executed tools, send the results back to the LLM for a final response
            if fallback_tool_results:
                logger.info(f"🔄 Sending {len(fallback_tool_results)} tool results back to LLM")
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
                
                # Add anchors to the result
                final_result["anchors"] = self.get_anchors()
                
                logger.info("✅ Generated final response with tool results")
                return final_result
        else:
            if not tool_calls:
                logger.info("ℹ️ No tool calls found in LLM response")
            if not self.security_context:
                logger.warning("⚠️ No security context available for tool execution")
        
        # No tool calls found or no security context, return original result
        initial_result["anchors"] = self.get_anchors()
        return initial_result
    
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
            r'compare_dashboard_periods\s*\(\s*([^)]+)\s*\)'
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
                entity_lines = []
                for entity in entities[:10]:  # Limit to 10 entities to reduce tokens
                    entity_lines.append(f"- {entity.get('name', 'Unknown')} ({entity.get('type', 'unknown')}): {entity.get('description', 'No description')[:100]}...")
                
                formatted_results.append(f"Tool: {tool_name}\nFound {len(entities)} entities:\n" + "\n".join(entity_lines[:10]))
                if len(entities) > 10:
                    formatted_results[-1] += f"\n... and {len(entities) - 10} more entities"
            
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
            
            else:
                # For other tools, provide a brief summary
                formatted_results.append(f"Tool: {tool_name}\nResult: Available (use for detailed analysis)")
        
        return "\n\n".join(formatted_results)
    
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