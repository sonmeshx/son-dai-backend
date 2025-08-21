"""
MCP-Enhanced Text-to-SQL System

This module integrates the MCP context system with the text-to-SQL functionality,
providing the LLM with secure, filtered access to data entities for SQL generation.
"""

import logging
from typing import Dict, Any, List, Optional, Set, Tuple
from dataclasses import dataclass
from enum import Enum
import asyncpg
import json
import asyncio
import re
import time
import uuid

from text2sql.text2sql import TextToSQL
from mcp.context import (
    MCPContext,
    SecurityContext,
    EntityType,
    EntityMetadata,
    DataPrivacyGuard,
)
from mcp.tools import MCPTools, create_mcp_tools
from services.user_service import user_service
from postgres.product import Product, get_products_for_tables
from text2sql.dashboard_utils import get_dashboard_tables
from text2sql.conversation_utils import (
    generate_conversation_title,
    create_conversation_metadata,
)
from text2sql.llm_provider import LLMProvider, LLMRequestError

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
        return {"id": self.id, "type": self.type.value, "name": self.name}


class MCPTextToSQL(TextToSQL):
    """MCP-enhanced TextToSQL with tool calling and anchor tracking"""

    def __init__(
        self, pg_conn: asyncpg.Connection, dashboard_id: str = None, user_id: str = None
    ):
        # Initialize parent class with empty products and schemas
        super().__init__([], [])

        # MCP-specific initialization
        self.dashboard_id = dashboard_id
        self.user_id = user_id
        self.user_dict = None
        self.access_token = None
        self.security_context = None
        self._anchors = []

        # Initialize MCP context
        from mcp.context import MCPContext

        self.mcp_context = MCPContext(pg_conn)

        # Initialize tools
        self.tools = create_mcp_tools(self.mcp_context)

        logger.info(
            f"✅ MCPTextToSQL initialized with dashboard_id={dashboard_id}, user_id={user_id}"
        )

    def add_anchor(self, anchor: Anchor):
        """Add an anchor to the mentioned objects set"""
        self._anchors.append(anchor)
        logger.debug(
            f"📎 Added anchor: {anchor.type.value} '{anchor.name}' ({anchor.id})"
        )

    def add_anchor_from_entity(
        self, entity_id: str, entity_type: EntityType, entity_name: str
    ):
        """Add an anchor from entity information"""
        anchor_type_map = {
            EntityType.DASHBOARD: AnchorType.DASHBOARD,
            EntityType.TILE: AnchorType.TILE,
            EntityType.DATA_PRODUCT: AnchorType.DATA_PRODUCT,
        }

        if entity_type in anchor_type_map:
            anchor = Anchor(
                id=entity_id, type=anchor_type_map[entity_type], name=entity_name
            )
            self.add_anchor(anchor)

    def get_anchors(self) -> List[Dict[str, str]]:
        """Get all mentioned anchors as dictionaries for API response"""
        return [anchor.to_dict() for anchor in self._anchors]

    def clear_anchors(self):
        """Clear all tracked anchors (useful for new queries)"""
        self._anchors.clear()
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

        if not self.mcp_context:
            logger.error("❌ MCP context not initialized")
            raise ValueError("MCP context not initialized")

        logger.info("🔄 Creating security context...")
        self.security_context = await self.mcp_context.create_security_context(
            user, access_token
        )
        logger.info("✅ Security context created")

        logger.info(
            f"✅ Initialized MCP context for user {self.security_context.user_id} "
            f"with {len(self.security_context.organization_ids)} organizations"
        )

    def _create_model_specific_prompt(self) -> str:
        """Create enhanced system prompt with MCP context information"""
        base_prompt = super()._create_model_specific_prompt()

        # Create a much more compact MCP prompt to reduce token usage
        mcp_prompt = """

## MCP Data Context & Privacy Rules

### IMPORTANT DATA PRIVACY RULES:
1. **No Actual Data Rows**: You can only see metadata (schemas, table names, column names) and distinct values
2. **No Analysis Features**: Dashboard analysis and performance insights are not available
3. **SQL Execution**: When SQL is executed, you only see metadata about results (row count, column names), not the actual data
4. **Distinct Values Only**: You can see distinct values from columns to help with SQL generation, but not actual data rows

### Query Types & Approach:
1. **Dashboard Queries** ("dashboard 1", "show me dashboard 2")
   - Use CACHED dashboard metadata from dashboard service
   - Focus on helping users understand what dashboards are available

2. **Data Queries** ("show me sales data", "query user table", "get average revenue")
   - Use SQL generation with data products/schemas
   - Generate Trino/SQL queries against raw data tables
   - You can see distinct values to help with filter conditions

### Tools Available:
Use available tools to discover data schemas, get distinct values, and generate SQL. Remember: you cannot see actual data rows.

### Workflow:
- Dashboard queries → Use dashboard service cache → Show available dashboards/tiles
- Data queries → Use schema discovery → Get distinct values → Generate SQL → Execute against tables
"""

        return base_prompt + mcp_prompt

    async def _get_available_tools(self) -> List[Dict[str, Any]]:
        """Get available MCP tools for the LLM"""
        if not self.security_context:
            logger.warning("Security context not initialized, no MCP tools available")
            return []

        return self.tools.get_tool_definitions()

    def _validate_tool_call(
        self, tool_call: Dict[str, Any]
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Validate a tool call before execution"""
        if not isinstance(tool_call, dict):
            return False, "Invalid tool call format", {}

        # Extract tool name from different formats
        tool_name = None
        arguments = {}

        if "function" in tool_call:
            # Anthropic format
            tool_name = tool_call["function"].get("name")
            arguments_str = tool_call["function"].get("arguments", "{}")
            try:
                arguments = json.loads(arguments_str) if arguments_str else {}
            except json.JSONDecodeError:
                return False, "Invalid JSON in tool arguments", {}
        elif "name" in tool_call:
            # Direct format
            tool_name = tool_call.get("name")
            arguments = tool_call.get("parameters", {})

        if not tool_name:
            return False, "Tool name missing", {}

        # Validate tool exists
        if tool_name not in self.tools.tools:
            available_tools = list(self.tools.tools.keys())
            return False, f"Unknown tool: {tool_name}. Available: {available_tools}", {}

        return True, "Valid", {"tool_name": tool_name, "arguments": arguments}

    def _log_tool_error(
        self, tool_name: str, error: Exception, context: Dict[str, Any] = None
    ):
        """Log tool errors with full context for debugging"""
        logger.error(f"❌ Tool execution error: {tool_name}")
        logger.error(f"❌ Error: {str(error)}")
        logger.error(f"❌ Error type: {type(error).__name__}")

        if context:
            logger.error(f"❌ Context: {json.dumps(context, indent=2, default=str)}")

        import traceback

        logger.error(f"❌ Stack trace: {traceback.format_exc()}")

    async def _execute_tool(
        self, tool_name: str, arguments: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a tool and return its result - delegate to MCPTools"""
        try:
            # Always use the centralized tool execution
            result = await self.tools.execute_tool(
                tool_name, arguments, self.security_context
            )

            # Log successful execution
            logger.debug(f"✅ Tool {tool_name} executed successfully")

            return result

        except Exception as e:
            # Log detailed error information
            self._log_tool_error(
                tool_name,
                e,
                {
                    "arguments": arguments,
                    "security_context_user": getattr(
                        self.security_context, "user_id", "unknown"
                    ),
                    "tool_available": tool_name in self.tools.tools
                    if self.tools
                    else False,
                },
            )

            return {"error": str(e), "result_type": "error", "success": False}

    def _add_anchors_from_tool_result(
        self, tool_name: str, result: Dict[str, Any]
    ) -> bool:
        """Add anchors from tool results to the context and return True if exact match found"""
        if tool_name == "search_entities" and "entities" in result:
            query = result.get("query_used", "").lower()
            exact_match_found = False

            for entity in result["entities"]:
                if "id" in entity and "name" in entity and "type" in entity:
                    self.add_anchor_from_entity(
                        entity["id"], EntityType(entity["type"]), entity["name"]
                    )
                    # Check for exact match
                    if entity["name"].lower() == query:
                        exact_match_found = True
                        logger.info(
                            f"✅ Found exact match for query '{query}': {entity['name']}"
                        )

            return exact_match_found
        return False

    def _looks_like_id(self, value: str) -> bool:
        """Check if a value looks like an ID (ObjectId or UUID) rather than a human-readable name"""
        import re

        # Check for MongoDB ObjectId (24 hex characters)
        if re.match(r"^[0-9a-fA-F]{24}$", value):
            return True

        # Check for UUID format
        if re.match(
            r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
            value,
        ):
            return True

        return False

    async def _resolve_dashboard_name_to_id(self, dashboard_name: str) -> Optional[str]:
        """Try to resolve a dashboard name to its ID by searching using MCP tools"""
        try:
            # Use MCP search_entities tool instead of cached entities
            dashboards = await self.mcp_context.search_entities(
                self.security_context, entity_types=[EntityType.DASHBOARD]
            )

            # Look for exact name match
            for dashboard in dashboards:
                if dashboard.name == dashboard_name:
                    return dashboard.id

            # If no exact match, look for partial match
            for dashboard in dashboards:
                if dashboard_name.lower() in dashboard.name.lower():
                    logger.info(
                        f"Found partial match: '{dashboard.name}' for query '{dashboard_name}'"
                    )
                    return dashboard.id

            return None
        except Exception as e:
            logger.error(f"Error resolving dashboard name to ID: {e}")
            return None

    async def _resolve_positional_dashboard_reference(
        self, dashboard_num: str
    ) -> Optional[str]:
        """Resolve positional dashboard reference (1, 2, 3) to actual dashboard ID using MCP tools"""
        try:
            # Convert to integer position (1-based)
            position = int(dashboard_num)
            if position < 1:
                return None

            logger.info(f"🔍 Resolving positional reference: dashboard {position}")

            # Use MCP search_entities tool instead of cached entities
            dashboards = await self.mcp_context.search_entities(
                self.security_context, entity_types=[EntityType.DASHBOARD]
            )

            # Log available dashboards for better debugging
            dashboard_names = [d.name for d in dashboards]
            logger.info(
                f"🔍 Available dashboards ({len(dashboards)}): {dashboard_names}"
            )

            # Check if position is valid
            if position > len(dashboards):
                logger.warning(
                    f"❌ Position {position} exceeds available dashboards ({len(dashboards)})"
                )
                if len(dashboards) > 0:
                    logger.info(f"💡 Available positions: 1-{len(dashboards)}")
                    logger.info(
                        f"💡 Dashboard list: {', '.join(f'{i + 1}. {d.name}' for i, d in enumerate(dashboards))}"
                    )
                return None

            # Get dashboard at position (convert to 0-based index)
            target_dashboard = dashboards[position - 1]
            logger.info(
                f"✅ Resolved dashboard {position} to: {target_dashboard.name} (ID: {target_dashboard.id})"
            )
            return target_dashboard.id

        except (ValueError, IndexError) as e:
            logger.error(
                f"❌ Error resolving positional dashboard reference {dashboard_num}: {e}"
            )
            return None

    async def generate_and_execute_with_retry(
        self,
        query: str,
        reset_chat: bool = False,
        max_retries: int = 3,
        query_building_steps: list = None,
    ) -> Dict[str, Any]:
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
            logger.info(
                "📈 Detected tile/metric availability query - handling directly"
            )
            return await self._handle_tile_availability_query(query)

        # For all other queries, proceed with the normal MCP flow
        if query_building_steps is None:
            query_building_steps = []

        # Add context if we have security context
        if self.security_context:
            # DON'T populate cache here - let tools handle entity discovery on-demand
            logger.info("🔑 Security context available - using MCP tool-based approach")

        return await self._generate_sql_with_mcp_tools(
            query, reset_chat, query_building_steps
        )

    async def _enhance_prompt_with_context(self, user_query: str) -> str:
        """Create minimal enhanced prompt to reduce token usage"""

        # Get basic context summary efficiently
        try:
            context_summary = await self.mcp_context.get_context_summary(
                self.security_context
            )
            dashboard_count = context_summary.get("entity_counts", {}).get(
                "dashboard", 0
            )
            data_product_count = context_summary.get("entity_counts", {}).get(
                "data_product", 0
            )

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
            raise ValueError(
                "User context not initialized. Call initialize_user_context() first."
            )

        return create_conversation_metadata(
            user_query=user_query,
            user_id=self.security_context.user_id,
            dashboard_id=self.dashboard_id,
        )

    async def _analyze_query_intent(self, query: str) -> Dict[str, Any]:
        """Analyze query intent using simple patterns first, then LLM if needed"""

        # Try simple keyword analysis first (much faster, no tokens)
        simple_result = self._simple_query_analysis(query)
        if simple_result:
            logger.info(
                f"🚀 FAST PATH: Used simple analysis - {simple_result['query_type']}"
            )

            # Check if the tool is allowed based on query type
            if simple_result["query_type"] == "data_query":
                if (
                    "get_table_schema" not in DataPrivacyGuard.ALLOWED_TOOLS
                    and "get_distinct_values" not in DataPrivacyGuard.ALLOWED_TOOLS
                ):
                    return {
                        "error": "this feature will be enabled with self-hosted LLM",
                        "query_type": "error",
                        "intent_summary": "Feature not available in current environment",
                    }
            elif simple_result["query_type"] == "dashboard_list":
                if "search_entities" not in DataPrivacyGuard.ALLOWED_TOOLS:
                    return {
                        "error": "this feature will be enabled with self-hosted LLM",
                        "query_type": "error",
                        "intent_summary": "Feature not available in current environment",
                    }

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
            response = self.llm_provider.generate_response(
                [{"role": "user", "content": analysis_prompt}]
            )

            # Parse JSON response
            import json

            analysis = json.loads(response)

            # Check if the tool is allowed based on query type
            if analysis["query_type"] == "data_query":
                if (
                    "get_table_schema" not in DataPrivacyGuard.ALLOWED_TOOLS
                    and "get_distinct_values" not in DataPrivacyGuard.ALLOWED_TOOLS
                ):
                    return {
                        "error": "this feature will be enabled with self-hosted LLM",
                        "query_type": "error",
                        "intent_summary": "Feature not available in current environment",
                    }
            elif analysis["query_type"] == "dashboard_list":
                if "search_entities" not in DataPrivacyGuard.ALLOWED_TOOLS:
                    return {
                        "error": "this feature will be enabled with self-hosted LLM",
                        "query_type": "error",
                        "intent_summary": "Feature not available in current environment",
                    }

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
            "what dashboard",
            "what dashboards",
            "which dashboard",
            "which dashboards",
            "show me dashboard",
            "show me dashboards",
            "list dashboard",
            "list dashboards",
            "available dashboard",
            "available dashboards",
            "dashboard i have",
            "dashboards i have",
            "dashboard do i have",
            "dashboards do i have",
            "my dashboard",
            "my dashboards",
            "dashboard are available",
            "dashboards are available",
            "are available dashboard",
            "are available dashboards",
            "dashboard available",
            "dashboards available",
        ]

        if any(pattern in query_lower for pattern in dashboard_list_patterns):
            return {
                "needs_dashboard_search": True,
                "needs_dashboard_data": False,
                "needs_data_product_search": False,
                "extracted_dashboard_name": None,
                "query_type": "dashboard_list",
                "intent_summary": "User wants to know what dashboards they have access to",
                "simple_analysis": True,
            }

        # Data/SQL queries
        data_query_patterns = [
            "select ",
            "show me data",
            "what data",
            "get data",
            "find data",
            "sql",
            "query",
            "table",
            "schema",
            "average",
            "count",
            "sum",
        ]

        if any(pattern in query_lower for pattern in data_query_patterns):
            return {
                "needs_dashboard_search": False,
                "needs_dashboard_data": False,
                "needs_data_product_search": True,
                "extracted_dashboard_name": None,
                "query_type": "data_query",
                "intent_summary": "User wants to query data",
                "simple_analysis": True,
            }

        # If no pattern matches, return error response
        return {
            "error": "this feature will be enabled with self-hosted LLM",
            "query_type": "error",
            "intent_summary": "Feature not available in current environment",
        }

    async def generate_sql(
        self, query: str, reset_chat: bool = True, query_building_steps: list = None
    ) -> Dict[str, Any]:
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
            return await self._handle_dashboard_query(
                query, dashboard_number, reset_chat, query_building_steps
            )

        # Check if this is a dashboard listing query (what dashboards are available, etc.)
        query_analysis = self._simple_query_analysis(query)
        if query_analysis and query_analysis.get("query_type") == "dashboard_list":
            logger.info(f"🎯 DASHBOARD LISTING QUERY DETECTED")
            return await self._handle_dashboard_listing_query(
                query, reset_chat, query_building_steps
            )

        # For regular queries, use the MCP tool-calling system
        logger.info("🔄 REGULAR QUERY: Using MCP tool-calling system")
        return await self._generate_sql_with_mcp_tools(
            query, reset_chat, query_building_steps
        )

    def _extract_dashboard_number(self, query: str) -> Optional[str]:
        """Simple extraction of dashboard number from query"""
        query_lower = query.lower()

        # Look for dashboard references
        if "dashboard" not in query_lower:
            return None

        # Extract number
        numeric_match = re.search(r"dashboard\s+(\d+)", query, re.IGNORECASE)
        if numeric_match:
            return numeric_match.group(1)

        # Extract ordinals
        ordinal_patterns = {
            "first": "1",
            "second": "2",
            "third": "3",
            "1st": "1",
            "2nd": "2",
            "3rd": "3",
        }
        for ordinal, number in ordinal_patterns.items():
            if re.search(rf"\b{ordinal}\s+dashboard\b", query, re.IGNORECASE):
                return number

        return None

    async def _handle_dashboard_query(
        self,
        query: str,
        dashboard_number: str,
        reset_chat: bool,
        query_building_steps: list,
    ) -> Dict[str, Any]:
        """Handle dashboard-specific queries using cached dashboard data - NO CUSTOM SQL"""

        logger.info(f"🎯 Handling dashboard {dashboard_number} query using CACHED DATA")

        # Step 1: Resolve dashboard number to actual dashboard
        try:
            dashboard_id = await self._resolve_positional_dashboard_reference(
                dashboard_number
            )
            if not dashboard_id:
                return {
                    "sql": "",
                    "explanation": f"Dashboard {dashboard_number} not found. You may not have access to this dashboard or it may not exist.",
                    "execution_result": {
                        "result_type": "error",
                        "value": "Dashboard not found",
                        "success": False,
                    },
                    "anchors": self.get_anchors(),
                }

            logger.info(
                f"✅ Resolved dashboard {dashboard_number} to ID: {dashboard_id}"
            )

        except Exception as e:
            logger.error(f"❌ Error resolving dashboard {dashboard_number}: {e}")
            return {
                "sql": "",
                "explanation": f"Error finding dashboard {dashboard_number}: {str(e)}",
                "execution_result": {
                    "result_type": "error",
                    "value": str(e),
                    "success": False,
                },
                "anchors": self.get_anchors(),
            }

        # Step 2: Get CACHED dashboard data (not just context)
        try:
            logger.info(
                f"🔄 Getting CACHED dashboard data for dashboard {dashboard_id}"
            )
            dashboard_data = await self.mcp_context.get_dashboard_data(
                dashboard_id, use_cache=True, security_ctx=self.security_context
            )

            if not dashboard_data:
                return {
                    "sql": "",
                    "explanation": f"Could not access dashboard {dashboard_number} data. You may not have permission to view this dashboard.",
                    "execution_result": {
                        "result_type": "error",
                        "value": "Access denied",
                        "success": False,
                    },
                    "anchors": self.get_anchors(),
                }

            logger.info(
                f"✅ Got CACHED dashboard data: {dashboard_data['name']} with {len(dashboard_data['tiles'])} tiles"
            )

            # Add dashboard anchor
            self.add_anchor_from_entity(
                dashboard_id, EntityType.DASHBOARD, dashboard_data["name"]
            )

        except Exception as e:
            logger.error(f"❌ Error getting cached dashboard data: {e}")
            return {
                "sql": "",
                "explanation": f"Error accessing dashboard {dashboard_number} data: {str(e)}",
                "execution_result": {
                    "result_type": "error",
                    "value": str(e),
                    "success": False,
                },
                "anchors": self.get_anchors(),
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
        result = await super().generate_sql(
            enhanced_query, reset_chat=True, query_building_steps=query_building_steps
        )

        # Override SQL generation - this should be explanatory only
        result["sql"] = ""  # No SQL needed when using cached data
        result["execution_result"] = {
            "result_type": "dashboard_data",
            "value": "Data retrieved from dashboard cache",
            "success": True,
            "dashboard_data": dashboard_data,
        }

        # Add anchors
        result["anchors"] = self.get_anchors()

        logger.info("✅ Dashboard query completed using CACHED DATA (no SQL execution)")
        return result

    def _format_cached_dashboard_data_for_llm(
        self, dashboard_data: Dict[str, Any]
    ) -> str:
        """Format ACTUAL cached dashboard data for LLM analysis"""

        info_parts = [
            f"🎯 DASHBOARD: {dashboard_data['name']}",
            f"📝 Description: {dashboard_data.get('description', 'No description')}",
            f"📊 Total Tiles: {dashboard_data['tile_count']}",
        ]

        # Add current tile VALUES and performance data
        if dashboard_data.get("tiles"):
            info_parts.append(
                f"\n💡 CURRENT TILE DATA ({len(dashboard_data['tiles'])} tiles):"
            )

            for i, tile in enumerate(
                dashboard_data["tiles"][:15], 1
            ):  # Show more tiles since this is actual data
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
                    self.add_anchor_from_entity(
                        tile["tile_id"], EntityType.TILE, tile_name
                    )

        # Add summary statistics
        if dashboard_data.get("tiles"):
            tiles = dashboard_data["tiles"]
            tiles_with_data = sum(
                1
                for t in tiles
                if t.get("current_value") is not None and t.get("error") is None
            )
            tiles_with_errors = sum(1 for t in tiles if t.get("error") is not None)
            total_tiles = len(tiles)

            info_parts.append(f"\n📊 DASHBOARD HEALTH:")
            info_parts.append(
                f"   ✅ Tiles with data: {tiles_with_data}/{total_tiles} ({tiles_with_data / total_tiles * 100:.1f}%)"
            )
            if tiles_with_errors > 0:
                info_parts.append(f"   ❌ Tiles with errors: {tiles_with_errors}")

            # Calculate quality average
            quality_scores = [
                t.get("quality_score")
                for t in tiles
                if t.get("quality_score") is not None
            ]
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
            r"search_entities\s*\(\s*([^)]+)\s*\)",
            r"get_entity_details\s*\(\s*([^)]+)\s*\)",
            r"get_dashboard_context\s*\(\s*([^)]+)\s*\)",
            r"get_context_summary\s*\(\s*([^)]*)?\s*\)",
            r"search_data_products\s*\(\s*([^)]+)\s*\)",
            r"get_tile_config\s*\(\s*([^)]+)\s*\)",
            r"get_dashboard_data\s*\(\s*([^)]+)\s*\)",
            r"get_tile_data\s*\(\s*([^)]+)\s*\)",
            r"get_dashboard_metrics\s*\(\s*([^)]+)\s*\)",
            r"get_dashboard_analysis\s*\(\s*([^)]+)\s*\)",
            r"get_distinct_values\s*\(\s*([^)]+)\s*\)",
            r"get_table_schema\s*\(\s*([^)]+)\s*\)",
            r"compare_dashboard_periods\s*\(\s*([^)]+)\s*\)",
            r"execute_sql\s*\(\s*([^)]+)\s*\)",
        ]

        for pattern in function_patterns:
            matches = re.finditer(pattern, response_text, re.IGNORECASE)
            for match in matches:
                tool_name = match.group(0).split("(")[0].strip()
                args_str = match.group(1)

                try:
                    arguments = self._parse_tool_arguments(args_str)
                    tool_calls.append({"name": tool_name, "arguments": arguments})
                except Exception as e:
                    logger.warning(
                        f"Could not parse function call arguments for {tool_name}: {args_str}, error: {e}"
                    )

        # Pattern 2: Tool/Parameters format - Tool: get_dashboard_context\nParameters: {"dashboard_id": "value"}
        # Use a more robust pattern that can handle nested JSON objects
        tool_param_pattern = r"Tool:\s*(\w+)\s*\n\s*Parameters:\s*(\{.*?\}(?:\s*\n|$))"
        matches = re.finditer(
            tool_param_pattern, response_text, re.IGNORECASE | re.MULTILINE | re.DOTALL
        )

        for match in matches:
            tool_name = match.group(1).strip()
            params_str = match.group(2).strip()

            # Try to find the complete JSON object by counting braces
            json_start = params_str.find("{")
            if json_start == -1:
                logger.warning(f"No opening brace found in parameters: {params_str}")
                continue

            # Find the matching closing brace
            brace_count = 0
            json_end = -1
            for i, char in enumerate(params_str[json_start:], json_start):
                if char == "{":
                    brace_count += 1
                elif char == "}":
                    brace_count -= 1
                    if brace_count == 0:
                        json_end = i + 1
                        break

            if json_end == -1:
                logger.warning(
                    f"No matching closing brace found in parameters: {params_str}"
                )
                continue

            json_str = params_str[json_start:json_end]

            try:
                # Parse JSON parameters
                arguments = json.loads(json_str)
                tool_calls.append({"name": tool_name, "arguments": arguments})
                logger.info(f"Extracted tool call: {tool_name} with args: {arguments}")
            except json.JSONDecodeError as e:
                logger.warning(
                    f"Could not parse JSON parameters for {tool_name}: {json_str}, error: {e}"
                )

        return tool_calls

    def _parse_tool_arguments(self, args_str: str) -> Dict[str, Any]:
        """Parse tool arguments from string format"""
        arguments = {}

        # Handle entity_types=["dashboard"] format
        if "entity_types=" in args_str:
            import re

            match = re.search(r"entity_types\s*=\s*\[([^\]]+)\]", args_str)
            if match:
                # Extract the list items and clean them
                items_str = match.group(1)
                items = [item.strip().strip("\"'") for item in items_str.split(",")]
                arguments["entity_types"] = items

        # Handle entity_id="..." format
        if "entity_id=" in args_str:
            import re

            match = re.search(r'entity_id\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments["entity_id"] = match.group(1)

        # Handle entity_type="..." format
        if "entity_type=" in args_str:
            import re

            match = re.search(r'entity_type\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments["entity_type"] = match.group(1)

        # Handle query="..." format
        if "query=" in args_str:
            import re

            match = re.search(r'query\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments["query"] = match.group(1)

        # Handle dashboard_id="..." format
        if "dashboard_id=" in args_str:
            import re

            match = re.search(r'dashboard_id\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments["dashboard_id"] = match.group(1)

        # Handle tile_id="..." format
        if "tile_id=" in args_str:
            import re

            match = re.search(r'tile_id\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments["tile_id"] = match.group(1)

        # Handle boolean parameters
        for bool_param in ["use_cache", "include_history", "include_trends"]:
            if f"{bool_param}=" in args_str:
                import re

                match = re.search(
                    rf"{bool_param}\s*=\s*(true|false)", args_str, re.IGNORECASE
                )
                if match:
                    arguments[bool_param] = match.group(1).lower() == "true"

        # Handle integer parameters
        for int_param in ["days_historical", "limit"]:
            if f"{int_param}=" in args_str:
                import re

                match = re.search(rf"{int_param}\s*=\s*(\d+)", args_str)
                if match:
                    arguments[int_param] = int(match.group(1))

        # Handle period parameters for dashboard comparison
        for period_param in ["current_period", "comparison_period"]:
            if f"{period_param}=" in args_str:
                import re

                match = re.search(
                    rf'{period_param}\s*=\s*["\']([^"\']+)["\']', args_str
                )
                if match:
                    arguments[period_param] = match.group(1)

        # Handle table_name parameter for schema tools
        if "table_name=" in args_str:
            import re

            match = re.search(r'table_name\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments["table_name"] = match.group(1)

        # Handle column_name parameter for distinct values
        if "column_name=" in args_str:
            import re

            match = re.search(r'column_name\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments["column_name"] = match.group(1)

        # Handle sql parameter for execute_sql tool
        if "sql=" in args_str:
            import re

            # Use a more flexible pattern to handle multiline SQL
            match = re.search(r'sql\s*=\s*["\']([^"\']+)["\']', args_str, re.DOTALL)
            if match:
                arguments["sql"] = match.group(1)

        # Handle description parameter for execute_sql tool
        if "description=" in args_str:
            import re

            match = re.search(r'description\s*=\s*["\']([^"\']+)["\']', args_str)
            if match:
                arguments["description"] = match.group(1)

        return arguments

    def _format_tool_results(self, tool_results: List[Dict[str, Any]]) -> str:
        """Format tool results for LLM consumption - only metadata and distinct values allowed"""
        formatted_results = []

        for tool_result in tool_results:
            tool_name = tool_result.get("tool")
            result = tool_result.get("result", {})

            if "error" in result:
                formatted_results.append(f"Tool: {tool_name}\nError: {result['error']}")
                continue

            # Format results more concisely to reduce token usage
            if tool_name == "search_entities":
                entities = result.get("entities", [])

                # Separate entities by type for clearer presentation
                dashboards = [e for e in entities if e.get("type") == "dashboard"]
                tiles = [e for e in entities if e.get("type") == "tile"]
                data_products = [e for e in entities if e.get("type") == "data_product"]

                result_parts = []

                # Format dashboards prominently
                if dashboards:
                    dashboard_lines = []
                    for dashboard in dashboards:
                        name = dashboard.get("name", "Unknown")
                        desc = dashboard.get("description", "No description")
                        dashboard_lines.append(f"📊 {name}: {desc}")

                    result_parts.append(
                        f"🎯 DASHBOARDS FOUND ({len(dashboards)}):\n"
                        + "\n".join(dashboard_lines)
                    )

                # Format tiles if present
                if tiles:
                    tile_lines = []
                    for tile in tiles:
                        name = tile.get("name", "Unknown")
                        desc = tile.get("description", "No description")
                        tile_lines.append(f"📈 {name}: {desc}")

                    result_parts.append(
                        f"📊 DASHBOARD TILES ({len(tiles)}):\n" + "\n".join(tile_lines)
                    )

                # Format data products if present
                if data_products:
                    dp_lines = []
                    for dp in data_products:
                        name = dp.get("name", "Unknown")
                        desc = dp.get("description", "No description")
                        dp_lines.append(f"🗄️ {name}: {desc}")

                    result_parts.append(
                        f"📋 DATA PRODUCTS ({len(data_products)}):\n"
                        + "\n".join(dp_lines)
                    )

                # Combine all parts
                if result_parts:
                    formatted_results.append(
                        f"Tool: {tool_name}\n" + "\n\n".join(result_parts)
                    )
                else:
                    formatted_results.append(f"Tool: {tool_name}\nNo entities found")

                # Add exact match flag if present
                if result.get("exact_match_found"):
                    formatted_results[-1] += (
                        "\n\n✅ EXACT MATCH FOUND - No need for additional searches"
                    )

            elif tool_name == "get_entity_details":
                entity_type = result.get("entity_type", "unknown")
                details = result.get("details", {})

                if entity_type == "data_product":
                    tables = details.get("tables", [])
                    schema = details.get("schema", {})
                    formatted_results.append(
                        f"Tool: {tool_name}\nData Product: {details.get('name', 'Unknown')}\nTables: {', '.join(tables[:3])}...\nFields: {len(schema.get('fields', []))}"
                    )
                else:
                    formatted_results.append(
                        f"Tool: {tool_name}\nEntity: {details.get('name', 'Unknown')} ({entity_type})"
                    )

            elif tool_name == "get_distinct_values":
                # This is the only tool that can return actual data values
                values = result.get("values", [])
                table_name = result.get("table_name", "unknown")
                column_name = result.get("column_name", "unknown")
                formatted_results.append(
                    f"Tool: {tool_name}\nTable: {table_name}\nColumn: {column_name}\nDistinct values: {', '.join(str(v) for v in values[:20])}{'...' if len(values) > 20 else ''}"
                )

            elif tool_name == "get_table_schema":
                # Schema information is metadata, safe to include
                schema = result.get("schema", {})
                table_name = result.get("table_name", "unknown")
                fields = schema.get("fields", [])

                # Format fields with their data types for better SQL generation
                field_info = []
                for field in fields:
                    field_name = field.get("name", "unknown")
                    field_type = field.get("type", "unknown")
                    field_info.append(f"{field_name} ({field_type})")

                # Include all fields, not just the first 10
                fields_text = "\n".join(field_info)
                formatted_results.append(
                    f"Tool: {tool_name}\nTable: {table_name}\nSchema:\n{fields_text}"
                )

            elif tool_name == "execute_sql":
                # For SQL execution, only return metadata about the results, not the actual data
                row_count = result.get("row_count", 0)
                column_count = result.get("column_count", 0)
                columns = result.get("columns", [])
                formatted_results.append(
                    f"Tool: {tool_name}\nQuery executed successfully\nResults: {row_count} rows, {column_count} columns\nColumns: {', '.join(columns[:5])}{'...' if len(columns) > 5 else ''}"
                )

            elif tool_name == "search_data_products":
                # Format data products with schema information
                data_products = result.get("data_products", [])
                total_found = result.get("total_found", 0)
                query_used = result.get("query_used", "")

                if not data_products:
                    formatted_results.append(
                        f"Tool: {tool_name}\nNo data products found for query: '{query_used}'"
                    )
                else:
                    result_parts = [f"🗄️ DATA PRODUCTS FOUND ({total_found}):\n"]

                    for dp in data_products[
                        :100
                    ]:  # Limit to first 100 to avoid token explosion
                        name = dp.get("name", "Unknown")
                        description = dp.get("description", "No description")
                        tables = dp.get("tables", [])
                        schema = dp.get("schema", {})

                        # Add basic info
                        result_parts.append(f"📋 **{name}**")
                        result_parts.append(f"   Description: {description}")

                        # Add table information with clear formatting
                        if tables:
                            result_parts.append(
                                f"   📊 TABLES: {', '.join(tables[:3])}{'...' if len(tables) > 3 else ''}"
                            )
                            # Make the first table name very obvious for schema lookups
                            if tables:
                                result_parts.append(
                                    f"   🎯 PRIMARY TABLE FOR SCHEMA: {tables[0]}"
                                )

                        # Add schema information (critical for SQL generation)
                        if schema and "fields" in schema:
                            fields = schema["fields"][:10]  # First 10 fields
                            field_info = []
                            for field in fields:
                                field_name = field.get("name", "unknown")
                                field_type = field.get("type", "unknown")
                                field_info.append(f"{field_name} ({field_type})")

                            if field_info:
                                result_parts.append(
                                    f"   📋 Schema: {', '.join(field_info)}"
                                )
                                if len(schema.get("fields", [])) > 10:
                                    result_parts.append(
                                        f"   ... and {len(schema['fields']) - 10} more fields"
                                    )

                        result_parts.append("")  # Empty line between products

                    formatted_results.append(
                        f"Tool: {tool_name}\n" + "\n".join(result_parts)
                    )

            else:
                # For other tools, only include metadata, not actual data
                if isinstance(result, dict):
                    # Extract only metadata fields
                    metadata_fields = {}
                    for key, value in result.items():
                        if key in [
                            "name",
                            "description",
                            "type",
                            "id",
                            "count",
                            "total",
                            "status",
                            "message",
                        ]:
                            metadata_fields[key] = value

                    if metadata_fields:
                        formatted_results.append(
                            f"Tool: {tool_name}\n{json.dumps(metadata_fields, indent=2)}"
                        )
                    else:
                        formatted_results.append(
                            f"Tool: {tool_name}\nOperation completed successfully"
                        )
                else:
                    formatted_results.append(
                        f"Tool: {tool_name}\nOperation completed successfully"
                    )

        return "\n\n".join(formatted_results)

    async def _ensure_products_loaded(self):
        """Ensure products are loaded for SQL generation (lazy loading from cache)"""
        if self._products_loaded:
            return

        logger.info(
            "🔄 Lazy loading detailed product information for SQL generation..."
        )

        try:
            # Get data products from cache instead of re-querying
            data_product_entities = await self.get_cached_entities(
                [EntityType.DATA_PRODUCT]
            )

            products = []
            for entity in data_product_entities:
                details = await self.mcp_context.get_entity_details(
                    entity.id, EntityType.DATA_PRODUCT, self.security_context
                )
                if details and hasattr(details, "product"):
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
            "what dashboard",
            "what dashboards",
            "which dashboard",
            "which dashboards",
            "show me dashboard",
            "show me dashboards",
            "list dashboard",
            "list dashboards",
            "available dashboard",
            "available dashboards",
            "dashboard i have",
            "dashboards i have",
            "dashboard do i have",
            "dashboards do i have",
            "my dashboard",
            "my dashboards",
            "dashboard are available",
            "dashboards are available",
            "are available dashboard",
            "are available dashboards",
            "dashboard available",
            "dashboards available",
        ]

        if any(pattern in query_lower for pattern in dashboard_list_patterns):
            return {
                "needs_dashboard_search": True,
                "needs_dashboard_data": False,
                "needs_data_product_search": False,
                "extracted_dashboard_name": None,
                "query_type": "dashboard_list",
                "intent_summary": "User wants to know what dashboards they have access to",
                "simple_analysis": True,
            }

        # Data/SQL queries
        data_query_patterns = [
            "select ",
            "show me data",
            "what data",
            "get data",
            "find data",
            "sql",
            "query",
            "table",
            "schema",
            "average",
            "count",
            "sum",
        ]

        if any(pattern in query_lower for pattern in data_query_patterns):
            return {
                "needs_dashboard_search": False,
                "needs_dashboard_data": False,
                "needs_data_product_search": True,
                "extracted_dashboard_name": None,
                "query_type": "data_query",
                "intent_summary": "User wants to query data",
                "simple_analysis": True,
            }

        # If no pattern matches, fall back to LLM analysis
        return None

    async def _handle_dashboard_listing_query(
        self, query: str, reset_chat: bool, query_building_steps: list
    ) -> Dict[str, Any]:
        """Handle dashboard listing queries using MCP tools instead of upfront loading"""

        logger.info("🎯 Handling dashboard listing query - using MCP tools")

        # Use the proper MCP tool-calling approach instead of loading all entities upfront
        return await self._generate_sql_with_mcp_tools(
            query, reset_chat, query_building_steps
        )

    async def get_cached_entities(
        self, entity_types: List[EntityType] = None
    ) -> List[EntityMetadata]:
        """Get entities from cache with proper synchronization"""

        # Ensure we have a cache lock
        if not hasattr(self, "_cache_lock"):
            self._cache_lock = asyncio.Lock()

        # Initialize cache attributes if not present
        if not hasattr(self, "_cache_loaded"):
            self._cache_loaded = False
            self._cached_dashboards = []
            self._cached_tiles = []
            self._cached_data_products = []

        # Load cache safely with lock
        async with self._cache_lock:
            if not self._cache_loaded:
                await self._load_entity_cache()

        # Return requested entity types from cache
        if entity_types is None:
            entity_types = list(EntityType)

        result = []
        for entity_type in entity_types:
            if entity_type == EntityType.DASHBOARD and hasattr(
                self, "_cached_dashboards"
            ):
                result.extend(self._cached_dashboards)
            elif entity_type == EntityType.TILE and hasattr(self, "_cached_tiles"):
                result.extend(self._cached_tiles)
            elif entity_type == EntityType.DATA_PRODUCT and hasattr(
                self, "_cached_data_products"
            ):
                result.extend(self._cached_data_products)

        logger.info(
            f"📋 Retrieved {len(result)} entities from cache for types: {[et.value for et in entity_types]}"
        )
        return result

    async def _load_entity_cache(self):
        """Load entities into cache - should only be called within cache lock"""
        logger.info("🔄 Loading and caching entities for the first time...")

        try:
            all_entities = await self.mcp_context.search_entities(
                self.security_context,
                entity_types=None,  # Get all types
            )

            # Separate by type for caching
            self._cached_dashboards = [
                e for e in all_entities if e.entity_type == EntityType.DASHBOARD
            ]
            self._cached_tiles = [
                e for e in all_entities if e.entity_type == EntityType.TILE
            ]
            self._cached_data_products = [
                e for e in all_entities if e.entity_type == EntityType.DATA_PRODUCT
            ]

            self._cache_loaded = True

            logger.info(
                f"✅ Cached entities: {len(self._cached_dashboards)} dashboards, "
                f"{len(self._cached_tiles)} tiles, {len(self._cached_data_products)} data products"
            )

        except Exception as e:
            logger.error(f"❌ Error caching entities: {e}")
            # Initialize empty caches on error
            self._cached_dashboards = []
            self._cached_tiles = []
            self._cached_data_products = []
            self._cache_loaded = False  # Allow retry on next call

    async def _generate_sql_with_mcp_tools(
        self, query: str, reset_chat: bool, query_building_steps: list
    ) -> Dict[str, Any]:
        """Generate SQL using a clear 4-step MCP tools flow"""

        # Check for error in intent analysis first
        intent_analysis = await self._analyze_query_intent(query)
        if "error" in intent_analysis:
            return {
                "sql": "",
                "explanation": intent_analysis["error"],
                "execution_result": {
                    "result_type": "error",
                    "value": intent_analysis["error"],
                    "success": False,
                },
                "anchors": self.get_anchors(),
            }

        logger.info("🚀 Starting 4-step MCP SQL generation flow")
        logger.info("📋 STEP 1: Data Discovery")
        logger.info("⚙️ STEP 2: SQL Generation")
        logger.info("🔄 STEP 3: SQL Execution")
        logger.info("📊 STEP 4: Result Assembly")

        try:
            # STEP 1: Data Discovery - Find relevant data products and schemas
            logger.info("📋 STEP 1: Discovering relevant data products...")
            data_discovery_result = await self._discover_data_for_query(query)

            if "error" in data_discovery_result:
                return {
                    "sql": "",
                    "explanation": data_discovery_result["error"],
                    "execution_result": {
                        "result_type": "error",
                        "value": data_discovery_result["error"],
                        "success": False,
                    },
                    "anchors": self.get_anchors(),
                }

            # STEP 2: SQL Generation with complete context
            logger.info("⚙️ STEP 2: Generating SQL with complete schema context...")
            sql_generation_result = await self._generate_sql_with_context(
                query, data_discovery_result
            )

            if "error" in sql_generation_result:
                return {
                    "sql": "",
                    "explanation": sql_generation_result["error"],
                    "execution_result": {
                        "result_type": "error",
                        "value": sql_generation_result["error"],
                        "success": False,
                    },
                    "anchors": self.get_anchors(),
                }

            # STEP 3: SQL Execution
            logger.info("🔄 STEP 3: Executing generated SQL...")
            result = sql_generation_result

            if result.get("sql"):
                result["sql"] = self._clean_sql_query(result["sql"])

                if result.get("is_sql_response", False):
                    execution_result = await self.execute_sql(result["sql"], query)
                    result["execution_result"] = execution_result

                    if execution_result.get("success", False):
                        logger.info("✅ SQL execution successful")
                    else:
                        logger.warning(
                            f"⚠️ SQL execution failed: {execution_result.get('error', 'Unknown error')}"
                        )

            # STEP 4: Add metadata
            result["anchors"] = self.get_anchors()
            result["tokens_used"] = data_discovery_result.get(
                "tokens_used", 0
            ) + sql_generation_result.get("tokens_used", 0)

            # Add conversation metadata for new conversations
            if self.security_context and getattr(self, "is_new_conversation", False):
                try:
                    logger.info(
                        "📝 Creating conversation metadata for new conversation"
                    )
                    conversation_metadata = await self.create_conversation_metadata(
                        query
                    )
                    result["conversation_metadata"] = conversation_metadata
                    logger.info(
                        f"✅ Added conversation metadata with title: '{conversation_metadata.get('title', 'Unknown')}'"
                    )
                except Exception as e:
                    logger.warning(f"⚠️ Could not create conversation metadata: {e}")

            logger.info("✅ 4-step MCP SQL generation flow completed successfully")
            return result

        except Exception as e:
            logger.error(f"❌ Error in 4-step MCP flow: {e}")
            return {
                "sql": "",
                "explanation": f"Error in MCP system: {str(e)}",
                "execution_result": {
                    "result_type": "error",
                    "value": str(e),
                    "success": False,
                },
                "anchors": self.get_anchors(),
            }

    async def _discover_data_for_query(self, query: str) -> Dict[str, Any]:
        """Step 1: Discover relevant data products and schemas for the query"""

        # Create a focused prompt for data discovery
        discovery_prompt = f"""You are a data discovery assistant. Your job is to find the most relevant data products for this query:

QUERY: "{query}"

Use the available tools to:
1. Search for data products related to the query keywords (ALWAYS set include_schema=true to get table names)
2. Get detailed schemas ONLY for tables that were found in the search results
3. Provide a summary of what data is available

Available tools:
- search_data_products: Find data products by keyword (ALWAYS use include_schema=true)
- get_table_schema: Get detailed schema for specific tables

CRITICAL RULES:
1. ALWAYS call search_data_products with include_schema=true to get table names
2. ONLY use table names that are returned from the search_data_products tool
3. DO NOT assume or invent table names that don't exist
4. If search_data_products returns no relevant results, clearly state that no relevant data was found
5. Only call get_table_schema for tables that actually exist in the search results

Be systematic and thorough. Search broadly first, then get specific schemas for ONLY the tables that were actually found.

IMPORTANT: Focus only on data discovery. Do NOT generate SQL yet. Just find and analyze the available data."""

        # Get available tools
        tools_for_llm = await self._get_available_tools()
        formatted_tools = []
        for tool_def in tools_for_llm:
            formatted_tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool_def["name"],
                        "description": tool_def["description"],
                        "parameters": tool_def["inputSchema"],
                    },
                }
            )

        # Call LLM for data discovery only
        from routes.llm_conversation import call_llm_with_tools, parse_tool_calls

        discovery_chat = [{"role": "user", "content": discovery_prompt}]

        logger.info("🔍 Calling LLM for data discovery...")
        llm_response = await call_llm_with_tools(
            discovery_chat, formatted_tools, "anthropic"
        )

        if "error" in llm_response:
            return {"error": f"Data discovery failed: {llm_response['error']}"}

        # Extract and execute tool calls
        response_content = ""
        tokens_used = llm_response.get("tokens_used", 0)

        if "choices" in llm_response and llm_response["choices"]:
            choice = llm_response["choices"][0]
            if "message" in choice and "content" in choice["message"]:
                response_content = choice["message"]["content"]

        tool_calls = parse_tool_calls(response_content)
        all_tool_results = []

        # Keep track of available tables from search results
        available_tables = set()

        # Execute all tool calls for data discovery
        for tool_call in tool_calls:
            try:
                is_valid, validation_message, validation_data = (
                    self._validate_tool_call(tool_call)
                )

                if not is_valid:
                    logger.warning(
                        f"⚠️ Invalid tool call during discovery: {validation_message}"
                    )
                    continue

                tool_name = validation_data["tool_name"]
                arguments = validation_data["arguments"]

                # Special validation for get_table_schema - only allow if table was found in search
                if tool_name == "get_table_schema":
                    table_name = arguments.get("table_name", "")
                    if table_name not in available_tables and available_tables:
                        logger.warning(
                            f"⚠️ Skipping schema lookup for non-existent table: {table_name}"
                        )
                        logger.warning(f"⚠️ Available tables: {list(available_tables)}")
                        continue

                result = await self._execute_tool(tool_name, arguments)
                all_tool_results.append({"tool": tool_name, "result": result})

                # Track available tables from search_data_products results
                if tool_name == "search_data_products" and "data_products" in result:
                    for dp in result["data_products"]:
                        tables = dp.get("tables", [])
                        available_tables.update(tables)
                    logger.info(
                        f"📋 Found {len(available_tables)} available tables: {list(available_tables)}"
                    )

                self._add_anchors_from_tool_result(tool_name, result)

            except Exception as e:
                logger.error(f"❌ Error in discovery tool call {tool_call}: {e}")

        # Get final discovery summary with all results
        if all_tool_results:
            tool_results_text = self._format_tool_results(all_tool_results)
            discovery_chat.append({"role": "assistant", "content": response_content})
            discovery_chat.append(
                {
                    "role": "user",
                    "content": f"Tool results:\n\n{tool_results_text}\n\nBased on these results, provide a summary of the available data for the query: '{query}'. List the most relevant tables and their key columns. If no relevant data was found, clearly state that.",
                }
            )

            from routes.llm_conversation import call_llm_with_provider

            summary_response = await call_llm_with_provider(discovery_chat, "anthropic")

            if "error" not in summary_response:
                tokens_used += summary_response.get("tokens_used", 0)

                # Handle different response formats from call_llm_with_provider
                if "choices" in summary_response and summary_response["choices"]:
                    discovery_summary = summary_response["choices"][0]["message"][
                        "content"
                    ]
                else:
                    discovery_summary = summary_response.get("response", "")

                if not discovery_summary or not discovery_summary.strip():
                    logger.warning(
                        "⚠️ Empty discovery summary from LLM, using tool results instead"
                    )
                    discovery_summary = tool_results_text
            else:
                logger.warning(
                    f"⚠️ Error in discovery summary: {summary_response.get('error', 'Unknown error')}"
                )
                discovery_summary = tool_results_text
        else:
            discovery_summary = "No tool calls were made during data discovery. No relevant data products found."

        logger.info(f"📋 Discovery summary length: {len(discovery_summary)}")
        logger.info(f"📋 Discovery summary preview: {discovery_summary[:300]}...")

        return {
            "discovery_summary": discovery_summary,
            "tool_results": all_tool_results,
            "tokens_used": tokens_used,
        }

    async def _generate_sql_with_context(
        self, query: str, discovery_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Step 2: Generate SQL with complete data context"""

        discovery_summary = discovery_result.get("discovery_summary", "")

        # Create focused SQL generation prompt
        sql_prompt = f"""You are a SQL expert. Generate a SQL query for this request:

QUERY: "{query}"

AVAILABLE DATA:
{discovery_summary}

Based on the available data above, generate the most appropriate SQL query. Use the exact table names and column names provided in the data discovery.

IMPORTANT RULES:
1. Use only tables and columns that were found in the data discovery
2. If no relevant data was found, explain why the query cannot be executed
3. Use proper Trino/SQL syntax
4. Include clear explanations of what the query does

Generate your response in this format:
```sql
[YOUR SQL QUERY HERE]
```

Explanation: [Clear explanation of what the query does and what data it returns]"""

        # Call LLM for SQL generation (no tools needed)
        from routes.llm_conversation import call_llm_with_provider

        sql_chat = [{"role": "user", "content": sql_prompt}]

        logger.info("⚙️ Calling LLM for SQL generation...")
        logger.info(f"🔍 SQL prompt length: {len(sql_prompt)}")
        logger.info(f"🔍 Discovery summary being sent: {discovery_summary[:500]}...")

        sql_response = await call_llm_with_provider(sql_chat, "anthropic")

        if "error" in sql_response:
            return {"error": f"SQL generation failed: {sql_response['error']}"}

        logger.info(f"🔍 Raw SQL response: {sql_response}")

        # Handle different response formats from call_llm_with_provider
        if "choices" in sql_response and sql_response["choices"]:
            response_content = sql_response["choices"][0]["message"]["content"]
        else:
            response_content = sql_response.get("response", "")

        tokens_used = sql_response.get("tokens_used", 0)

        logger.info(f"🔍 SQL generation response length: {len(response_content)}")
        logger.info(f"🔍 SQL generation response preview: {response_content[:300]}...")

        # Add debugging for empty responses
        if not response_content or not response_content.strip():
            logger.error("❌ Empty response from SQL generation LLM call")
            logger.error(f"❌ Full sql_response: {sql_response}")
            return {
                "sql": "",
                "explanation": "No response received from SQL generation step. The LLM may not have provided a response.",
                "execution_result": {
                    "result_type": "error",
                    "value": "Empty SQL generation response",
                    "success": False,
                },
                "tokens_used": tokens_used,
            }

        # Parse the SQL response
        result = self._parse_response(response_content)
        result["tokens_used"] = tokens_used

        return result

    def _clean_content(self, content: str) -> str:
        """Simple, reliable content cleaning"""
        import re

        logger.info(f"🧹 Cleaning content (length: {len(content)})")

        if not content or not content.strip():
            logger.warning("🧹 Empty content received")
            return ""

        # For the new streamlined flow, be more conservative with cleaning
        # Only remove obvious artifacts, preserve explanatory content
        cleaned = content

        # Remove thinking blocks (these are always artifacts)
        cleaned = re.sub(
            r"<thinking>.*?</thinking>", "", cleaned, flags=re.DOTALL | re.IGNORECASE
        )

        # Remove tool blocks (these are always artifacts)
        cleaned = re.sub(
            r"<tool>.*?</tool>", "", cleaned, flags=re.DOTALL | re.IGNORECASE
        )

        # Only remove standalone JSON tool calls, not JSON in explanations
        cleaned = re.sub(
            r'^\s*\{\s*"name"\s*:\s*"[^"]*".*?\}\s*$',
            "",
            cleaned,
            flags=re.MULTILINE | re.DOTALL,
        )

        # Remove "Tool:" prefixed lines (these are artifacts)
        cleaned = re.sub(
            r"^Tool:\s*\w+\s*$", "", cleaned, flags=re.MULTILINE | re.IGNORECASE
        )

        # Remove "Parameters:" prefixed lines (these are artifacts)
        cleaned = re.sub(
            r"^Parameters:\s*\{.*?\}$", "", cleaned, flags=re.MULTILINE | re.IGNORECASE
        )

        # Clean up excessive whitespace but preserve structure
        cleaned = re.sub(
            r"\n\s*\n\s*\n+", "\n\n", cleaned
        )  # Multiple blank lines to double
        cleaned = cleaned.strip()

        logger.info(f"🧹 Cleaned content (final length: {len(cleaned)})")

        # If cleaning removed everything, return original with minimal cleanup
        if not cleaned and content.strip():
            logger.warning(
                "🧹 Cleaning removed all content, returning original with minimal cleanup"
            )
            minimal_cleaned = content.strip()
            # Only remove obvious thinking blocks from original
            minimal_cleaned = re.sub(
                r"<thinking>.*?</thinking>",
                "",
                minimal_cleaned,
                flags=re.DOTALL | re.IGNORECASE,
            )
            minimal_cleaned = minimal_cleaned.strip()
            return minimal_cleaned

        return cleaned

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
                "is_sql_response": False,
            }

            # Use our standardized content cleaning
        cleaned_response = self._clean_content(response)

        logger.info(f"🔍 After additional cleaning - length: {len(cleaned_response)}")

        # Call parent method with cleaned response
        result = super()._parse_response(cleaned_response)

        # Add debugging for the result
        logger.info(
            f"🔍 Parse result - SQL: {bool(result.get('sql'))}, "
            f"Explanation length: {len(result.get('explanation', ''))}, "
            f"Is SQL: {result.get('is_sql_response')}"
        )

        # If it's an informational response but explanation is empty, investigate
        if (
            not result.get("is_sql_response", True)
            and not result.get("explanation", "").strip()
        ):
            logger.warning(
                "⚠️ Informational response has empty explanation after cleaning - investigating..."
            )
            logger.info(f"🔍 Original response first 500 chars: '{response[:500]}'")
            logger.info(f"🔍 Cleaned response: '{cleaned_response[:500]}'")

            # If we still have no content, provide a fallback message
            if not cleaned_response.strip():
                logger.error("❌ No content remaining after cleaning")
                result["explanation"] = (
                    "Response received but content could not be extracted after cleaning tool calls."
                )
            else:
                result["explanation"] = cleaned_response.strip()

        return result

    def _is_tool_information_query(self, query: str) -> bool:
        """Detect if query is asking for tool information"""
        query_lower = query.lower().strip()

        tool_info_patterns = [
            "what tools",
            "which tools",
            "available tools",
            "list tools",
            "tools are there",
            "tools available",
            "what functions",
            "available functions",
            "what can you do",
            "capabilities",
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
                "success": True,
            },
            "retries": 0,
            "tokens_used": 0,  # No LLM call needed
            "is_sql_response": False,
            "anchors": self.get_anchors(),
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

        return any(
            pattern in query_lower for pattern in dashboard_availability_patterns
        )

    async def _handle_dashboard_availability_query(self, query: str) -> Dict[str, Any]:
        """Handle queries asking about available dashboards with factual API data"""
        try:
            # Ensure we have security context
            if not self.security_context:
                raise ValueError("Security context not available")

            # Get dashboard data directly from API
            logger.info("🔄 Fetching dashboard data from API...")
            api_response = await self.mcp_context.search_entities(
                self.security_context, entity_types=[EntityType.DASHBOARD]
            )

            # Extract dashboard information
            dashboards = []
            for entity in api_response:
                dashboards.append(
                    {
                        "id": entity.id,
                        "name": entity.name,
                        "description": entity.description or "No description available",
                        "permissions": [p.value for p in entity.permissions]
                        if entity.permissions
                        else [],
                    }
                )

            logger.info(f"✅ Found {len(dashboards)} accessible dashboards")

            # Create factual explanation
            if not dashboards:
                explanation = "You don't have access to any dashboards at this time."
            elif len(dashboards) == 1:
                dashboard = dashboards[0]
                explanation = f"You have access to 1 dashboard:\n\n• **{dashboard['name']}** - {dashboard['description']}"
            else:
                explanation = f"You have access to {len(dashboards)} dashboards:\n\n"
                for dashboard in dashboards:
                    explanation += (
                        f"• **{dashboard['name']}** - {dashboard['description']}\n"
                    )

            # Add anchors for accessed dashboards
            for dashboard in dashboards:
                self.add_anchor_from_entity(
                    dashboard["id"], EntityType.DASHBOARD, dashboard["name"]
                )

            # Create conversation metadata for title generation
            conversation_metadata = None
            if self.security_context and getattr(self, "is_new_conversation", False):
                try:
                    logger.info(
                        "📝 Creating conversation metadata for dashboard availability query"
                    )
                    conversation_metadata = await self.create_conversation_metadata(
                        query
                    )
                    logger.info(
                        f"✅ Created conversation metadata with title: '{conversation_metadata.get('title', 'Unknown')}'"
                    )
                except Exception as e:
                    logger.warning(f"⚠️ Could not create conversation metadata: {e}")

            result = {
                "sql": "",
                "explanation": explanation,
                "execution_result": {
                    "result_type": "information",
                    "value": explanation,
                    "success": True,
                    "dashboards": dashboards,  # Include raw data for programmatic access
                },
                "retries": 0,
                "conversation_id": getattr(self, "conversation_id", None),
                "message_id": getattr(self, "message_id", None),
                "mcp_context_used": True,
                "available_entities": dashboards,
                "anchors": self.get_anchors(),
            }

            # Add conversation metadata if available
            if conversation_metadata:
                result["conversation_metadata"] = conversation_metadata

            return result

        except Exception as e:
            logger.error(f"Error handling dashboard availability query: {e}")
            return {
                "sql": "",
                "explanation": f"I encountered an error while retrieving dashboard information. Please try again.",
                "execution_result": {
                    "result_type": "error",
                    "value": str(e),
                    "success": False,
                },
                "retries": 0,
                "conversation_id": getattr(self, "conversation_id", None),
                "message_id": getattr(self, "message_id", None),
                "mcp_context_used": True,
                "available_entities": [],
                "anchors": self.get_anchors(),
            }

    def _is_tile_availability_query(self, query: str) -> bool:
        """Check if this is a query about available tiles/metrics"""

        # Patterns that indicate tile/metric availability questions
        tile_patterns = [
            # Direct tile questions
            r"(?i)what\s+tiles?\s+(?:are\s+)?available",
            r"(?i)(?:show|list)\s+(?:me\s+)?(?:all\s+)?tiles?",
            r"(?i)(?:show|list)\s+(?:me\s+)?(?:all\s+)?metrics?",
            r"(?i)what\s+metrics?\s+(?:are\s+)?available",
            r"(?i)what\s+charts?\s+(?:are\s+)?available",
            r"(?i)(?:show|list)\s+(?:me\s+)?(?:all\s+)?charts?",
            # Dashboard tile questions
            r"(?i)what\s+tiles?\s+(?:are\s+)?in\s+(?:the\s+)?[^?]*dashboard",
            r"(?i)(?:show|list)\s+tiles?\s+in\s+(?:the\s+)?[^?]*dashboard",
            r"(?i)tiles?\s+in\s+(?:the\s+)?[^?]*dashboard",
            r"(?i)(?:show|list)\s+(?:me\s+)?tiles?\s+(?:for|in|from)\s+[^?]*",
            # More specific patterns
            r"(?i)(?:details?\s+(?:about|of)\s+)?tiles?\s+in\s+[^?]*",
            r"(?i)information\s+(?:about|on)\s+tiles?\s+in\s+[^?]*",
            r"(?i)(?:can\s+you\s+)?(?:show|tell)\s+me\s+(?:about\s+)?(?:the\s+)?tiles?\s+in\s+[^?]*",
        ]

        return any(re.search(pattern, query) for pattern in tile_patterns)

    async def _handle_tile_availability_query(self, query: str) -> Dict[str, Any]:
        """Handle queries asking about available tiles/metrics with factual API data"""
        try:
            # Ensure we have security context
            if not self.security_context:
                raise ValueError("Security context not available")

            # Get tile data directly from API
            logger.info("🔄 Fetching tile data from API...")
            api_response = await self.mcp_context.search_entities(
                self.security_context, entity_types=[EntityType.TILE]
            )

            # Extract tile information
            tiles = []
            for entity in api_response:
                tiles.append(
                    {
                        "id": entity.id,
                        "name": entity.name,
                        "description": entity.description or "No description available",
                        "permissions": [p.value for p in entity.permissions]
                        if entity.permissions
                        else [],
                    }
                )

            logger.info(f"✅ Found {len(tiles)} accessible tiles")

            # Create factual explanation
            if not tiles:
                explanation = "You don't have access to any tiles at this time."
            elif len(tiles) == 1:
                tile = tiles[0]
                explanation = f"You have access to 1 tile:\n\n• **{tile['name']}** - {tile['description']}"
            else:
                explanation = f"You have access to {len(tiles)} tiles:\n\n"
                for tile in tiles:
                    explanation += f"• **{tile['name']}** - {tile['description']}\n"

            # Add anchors for accessed tiles
            for tile in tiles:
                self.add_anchor_from_entity(tile["id"], EntityType.TILE, tile["name"])

            # Create conversation metadata for title generation
            conversation_metadata = None
            if self.security_context and getattr(self, "is_new_conversation", False):
                try:
                    logger.info(
                        "📝 Creating conversation metadata for tile availability query"
                    )
                    conversation_metadata = await self.create_conversation_metadata(
                        query
                    )
                    logger.info(
                        f"✅ Created conversation metadata with title: '{conversation_metadata.get('title', 'Unknown')}'"
                    )
                except Exception as e:
                    logger.warning(f"⚠️ Could not create conversation metadata: {e}")

            result = {
                "sql": "",
                "explanation": explanation,
                "execution_result": {
                    "result_type": "information",
                    "value": explanation,
                    "success": True,
                    "tiles": tiles,  # Include raw data for programmatic access
                },
                "retries": 0,
                "conversation_id": getattr(self, "conversation_id", None),
                "message_id": getattr(self, "message_id", None),
                "mcp_context_used": True,
                "available_entities": tiles,
                "anchors": self.get_anchors(),
            }

            # Add conversation metadata if available
            if conversation_metadata:
                result["conversation_metadata"] = conversation_metadata

            return result

        except Exception as e:
            logger.error(f"Error handling tile availability query: {e}")
            return {
                "sql": "",
                "explanation": f"I encountered an error while retrieving tile information. Please try again.",
                "execution_result": {
                    "result_type": "error",
                    "value": str(e),
                    "success": False,
                },
                "retries": 0,
                "conversation_id": getattr(self, "conversation_id", None),
                "message_id": getattr(self, "message_id", None),
                "mcp_context_used": True,
                "available_entities": [],
                "anchors": self.get_anchors(),
            }


class MCPTextToSQLFactory:
    """Factory for creating MCP-enhanced TextToSQL instances"""

    @staticmethod
    async def create_converter(
        pg_conn: asyncpg.Connection,
        user: dict,
        access_token: str = None,
        dashboard_id: str = None,
    ) -> MCPTextToSQL:
        """Create and initialize an MCP TextToSQL converter with minimal upfront loading"""

        user_id = user.get("sub")
        if not user_id:
            raise ValueError("User ID not found in user token")

        logger.info(f"🏭 Creating lightweight MCP converter for user {user_id}")

        # Create the converter
        logger.info("🔄 Instantiating MCPTextToSQL...")
        try:
            converter = MCPTextToSQL(pg_conn, dashboard_id, user_id)
            logger.info("✅ MCPTextToSQL instantiated")

            # Initialize user context (lightweight - just security context)
            logger.info("🔄 Initializing user security context...")
            await converter.initialize_user_context(user, access_token)
            logger.info("✅ User security context initialized")

            # DO NOT load products/schemas upfront - defer until actually needed
            logger.info(
                "✅ MCP converter creation completed (lightweight initialization)"
            )
            return converter

        except Exception as e:
            logger.error(f"❌ Failed to create MCP converter: {e}")
            logger.error(f"❌ Error type: {type(e).__name__}")
            import traceback

            logger.error(
                f"❌ MCP converter creation traceback: {traceback.format_exc()}"
            )
            raise


# Global cache for converters (similar to existing pattern)
_user_converters: Dict[str, MCPTextToSQL] = {}


async def get_mcp_text2sql_converter(
    pg_conn: asyncpg.Connection,
    user: dict,
    access_token: str = None,
    dashboard_id: str = None,
) -> MCPTextToSQL:
    """Get or create an MCP TextToSQL converter for a user"""

    user_id = user.get("sub")
    if not user_id:
        raise ValueError("User ID not found in user token")

    logger.info(
        f"🔄 Getting MCP converter for user {user_id}, dashboard {dashboard_id}"
    )

    # Create cache key
    cache_key = f"{user_id}:{dashboard_id or 'global'}"
    logger.info(f"📋 Cache key: {cache_key}")

    # Check if we have a cached converter
    if cache_key in _user_converters:
        logger.info("🔍 Found cached converter, validating...")
        converter = _user_converters[cache_key]

        # Verify the converter is still valid
        if (
            converter.security_context
            and converter.security_context.user_id == user_id
            and converter.dashboard_id == dashboard_id
        ):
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

    keys_to_remove = [
        key for key in _user_converters.keys() if key.startswith(f"{user_id}:")
    ]

    for key in keys_to_remove:
        del _user_converters[key]

    logger.info(f"Cleaned up {len(keys_to_remove)} MCP converters for user {user_id}")


# Utility functions for integration


async def get_user_accessible_dashboards(
    user: dict, access_token: str = None
) -> List[Dict[str, Any]]:
    """Get dashboards accessible to a user using MCP context"""
    try:
        # This would need a PostgreSQL connection - should be called from a route with connection
        # For now, return empty list
        return []
    except Exception as e:
        logger.error(f"Error getting accessible dashboards: {e}")
        return []


async def get_user_accessible_data_products(
    pg_conn: asyncpg.Connection, user: dict, access_token: str = None
) -> List[Dict[str, Any]]:
    """Get data products accessible to a user using MCP context"""
    try:
        mcp_context = MCPContext(pg_conn)
        security_context = await mcp_context.create_security_context(user, access_token)

        entities = await mcp_context.search_entities(
            security_context, entity_types=[EntityType.DATA_PRODUCT]
        )

        return [
            {
                "id": entity.id,
                "name": entity.name,
                "description": entity.description,
                "permissions": [p.value for p in entity.permissions],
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
    user_query: str, user_id: str, dashboard_id: Optional[str] = None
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
