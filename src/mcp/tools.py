"""
MCP-style Tools for Text-to-SQL Context

This module provides tool definitions that the LLM can use to interact with
data entities in a secure, controlled manner. These tools follow MCP patterns
and provide the LLM with the ability to search, query, and understand the
available data context.
"""

from typing import List, Dict, Any, Optional, Union
from dataclasses import dataclass
from enum import Enum
import json
import logging

from .context import (
    MCPContext, SecurityContext, EntityType, EntityMetadata,
    DashboardContext, TileContext, DataProductContext,
    format_entity_for_llm, format_dashboard_context_for_llm, format_data_product_context_for_llm
)

logger = logging.getLogger(__name__)


class ToolType(Enum):
    """Types of tools available"""
    SEARCH_ENTITIES = "search_entities"
    GET_ENTITY_DETAILS = "get_entity_details"
    GET_DASHBOARD_CONTEXT = "get_dashboard_context"
    GET_CONTEXT_SUMMARY = "get_context_summary"
    SEARCH_DATA_PRODUCTS = "search_data_products"
    GET_TILE_CONFIG = "get_tile_config"
    GET_DASHBOARD_DATA = "get_dashboard_data"
    GET_TILE_DATA = "get_tile_data"
    GET_DASHBOARD_METRICS = "get_dashboard_metrics"
    COMPARE_DASHBOARD_PERIODS = "compare_dashboard_periods"
    GET_DASHBOARD_ANALYSIS = "get_dashboard_analysis"
    GET_DISTINCT_VALUES = "get_distinct_values"
    GET_TABLE_SCHEMA = "get_table_schema"
    EXECUTE_SQL = "execute_sql"


class DashboardPeriod(Enum):
    """Time periods for dashboard comparison"""
    CURRENT_MONTH = "current_month"
    CURRENT_QUARTER = "current_quarter"
    CURRENT_YEAR = "current_year"
    LAST_30_DAYS = "last_30_days"
    LAST_7_DAYS = "last_7_days"
    PREVIOUS_MONTH = "previous_month"
    PREVIOUS_QUARTER = "previous_quarter"
    PREVIOUS_YEAR = "previous_year"
    SAME_PERIOD_LAST_YEAR = "same_period_last_year"


@dataclass
class ToolParameter:
    """Definition of a tool parameter"""
    name: str
    type: str
    description: str
    required: bool = True
    enum_values: Optional[List[str]] = None
    default: Optional[Any] = None


@dataclass
class ToolDefinition:
    """Definition of an MCP-style tool"""
    name: str
    description: str
    parameters: List[ToolParameter]
    tool_type: ToolType


class MCPTools:
    """MCP-style tools for text-to-SQL context interaction"""
    
    def __init__(self, mcp_context: MCPContext):
        self.mcp_context = mcp_context
        self.tools = self._define_tools()
    
    def _define_tools(self) -> Dict[str, ToolDefinition]:
        """Define all available tools"""
        return {
            "search_entities": ToolDefinition(
                name="search_entities",
                description="Search for available entities. IMPORTANT: Dashboards are UI containers with visualizations/tiles, while data products are actual data sources/tables with schemas. Use this to discover what's available:\n- 'dashboard': UI dashboards containing visualizations and tiles\n- 'data_product': Actual data sources/tables with schemas for SQL queries\n- 'tile' (visualizations)",
                parameters=[
                    ToolParameter(
                        name="query",
                        type="string",
                        description="Optional text query to search entity names and descriptions",
                        required=False
                    ),
                    ToolParameter(
                        name="entity_types",
                        type="array",
                        description="Types of entities to search for: 'dashboard' (UI containers), 'data_product' (data sources/tables), 'tile' (visualizations)",
                        required=False,
                        enum_values=["dashboard", "tile", "data_product"]
                    ),
                    ToolParameter(
                        name="limit",
                        type="integer",
                        description="Maximum number of results to return",
                        required=False,
                        default=20
                    )
                ],
                tool_type=ToolType.SEARCH_ENTITIES
            ),
            
            "get_entity_details": ToolDefinition(
                name="get_entity_details",
                description="Get detailed information about a specific entity. Use this to understand:\n- Dashboard: UI container details, tiles, and associated data sources\n- Data Product: Table schemas, columns, and data structure for SQL generation\n- Tile: Visualization configuration and data mappings",
                parameters=[
                    ToolParameter(
                        name="entity_id",
                        type="string",
                        description="ID of the entity to get details for",
                        required=True
                    ),
                    ToolParameter(
                        name="entity_type",
                        type="string",
                        description="Type of entity: 'dashboard' (UI container), 'data_product' (data source), or 'tile' (visualization)",
                        required=True,
                        enum_values=["dashboard", "tile", "data_product"]
                    )
                ],
                tool_type=ToolType.GET_ENTITY_DETAILS
            ),
            
            "get_dashboard_context": ToolDefinition(
                name="get_dashboard_context",
                description="Get comprehensive context for a UI dashboard including all its associated data sources and schema information. Use this when you need to understand what data sources are available within a specific dashboard for SQL generation.",
                parameters=[
                    ToolParameter(
                        name="dashboard_id",
                        type="string",
                        description="ID of the dashboard (UI container) to get context for",
                        required=True
                    )
                ],
                tool_type=ToolType.GET_DASHBOARD_CONTEXT
            ),
            
            "get_context_summary": ToolDefinition(
                name="get_context_summary",
                description="Get a summary of all available entities for the current user. This shows:\n- Available UI dashboards (containers with visualizations)\n- Available data products (actual data sources/tables for SQL)\n- Available tiles (individual visualizations)\nUse this to understand the overall scope of available data.",
                parameters=[],
                tool_type=ToolType.GET_CONTEXT_SUMMARY
            ),
            
            "search_data_products": ToolDefinition(
                name="search_data_products",
                description="Search specifically for data products (actual data sources/tables with schemas). Use this when you need to find tables and fields for SQL generation. This returns actual database tables, not UI dashboards.",
                parameters=[
                    ToolParameter(
                        name="query",
                        type="string",
                        description="Optional text query to search data product names and descriptions",
                        required=False
                    ),
                    ToolParameter(
                        name="include_schema",
                        type="boolean",
                        description="Whether to include detailed schema information (table columns, types, etc.)",
                        required=False,
                        default=True
                    )
                ],
                tool_type=ToolType.SEARCH_DATA_PRODUCTS
            ),
            
            "get_tile_config": ToolDefinition(
                name="get_tile_config",
                description="Get the configuration details of a specific tile (visualization), including table mappings, filters, and aggregation settings. Use this to understand how a tile is configured for SQL generation.",
                parameters=[
                    ToolParameter(
                        name="tile_id",
                        type="string",
                        description="ID of the tile (visualization) to get configuration for",
                        required=True
                    )
                ],
                tool_type=ToolType.GET_TILE_CONFIG
            ),
            
            "get_dashboard_data": ToolDefinition(
                name="get_dashboard_data",
                description="Get the current populated data for a dashboard, including all tile values and metrics. This provides the actual current state of the dashboard with real data values. Use this to understand what the dashboard currently shows.",
                parameters=[
                    ToolParameter(
                        name="dashboard_id",
                        type="string",
                        description="ID of the dashboard to get current data for",
                        required=True
                    ),
                    ToolParameter(
                        name="use_cache",
                        type="boolean",
                        description="Whether to use cached data (faster) or refresh from source",
                        required=False,
                        default=True
                    )
                ],
                tool_type=ToolType.GET_DASHBOARD_DATA
            ),
            
            "get_tile_data": ToolDefinition(
                name="get_tile_data",
                description="Get the current data for a specific tile (visualization), including current value, historical comparison, and trend information. Use this to understand the current state and performance of a specific metric.",
                parameters=[
                    ToolParameter(
                        name="tile_id",
                        type="string",
                        description="ID of the tile to get current data for",
                        required=True
                    ),
                    ToolParameter(
                        name="include_history",
                        type="boolean",
                        description="Whether to include historical comparison data",
                        required=False,
                        default=True
                    ),
                    ToolParameter(
                        name="days_historical",
                        type="integer",
                        description="Number of days of historical data to include for comparison",
                        required=False,
                        default=30
                    )
                ],
                tool_type=ToolType.GET_TILE_DATA
            ),
            
            "get_dashboard_metrics": ToolDefinition(
                name="get_dashboard_metrics",
                description="Get summary metrics and KPIs for a dashboard, including current values, trends, and performance indicators. Use this to get a high-level overview of dashboard performance.",
                parameters=[
                    ToolParameter(
                        name="dashboard_id",
                        type="string",
                        description="ID of the dashboard to get metrics for",
                        required=True
                    ),
                    ToolParameter(
                        name="include_trends",
                        type="boolean",
                        description="Whether to include trend analysis and comparisons",
                        required=False,
                        default=True
                    )
                ],
                tool_type=ToolType.GET_DASHBOARD_METRICS
            ),
            
            "compare_dashboard_periods": ToolDefinition(
                name="compare_dashboard_periods",
                description="Compare dashboard performance between different time periods (e.g., current vs previous month, this year vs last year). Use this to analyze trends and changes in dashboard metrics over time.",
                parameters=[
                    ToolParameter(
                        name="dashboard_id",
                        type="string",
                        description="ID of the dashboard to compare",
                        required=True
                    ),
                    ToolParameter(
                        name="current_period",
                        type="string",
                        description="Current period to analyze (e.g., 'current_month', 'current_quarter', 'last_30_days')",
                        required=True,
                        enum_values=["current_month", "current_quarter", "current_year", "last_30_days", "last_7_days"]
                    ),
                    ToolParameter(
                        name="comparison_period",
                        type="string",
                        description="Period to compare against (e.g., 'previous_month', 'previous_quarter', 'previous_year')",
                        required=True,
                        enum_values=["previous_month", "previous_quarter", "previous_year", "same_period_last_year"]
                    ),
                    ToolParameter(
                        name="metrics",
                        type="array",
                        description="Specific metrics to compare (if empty, compares all dashboard metrics)",
                        required=False
                    )
                ],
                tool_type=ToolType.COMPARE_DASHBOARD_PERIODS
            ),
            
            "get_dashboard_analysis": ToolDefinition(
                name="get_dashboard_analysis",
                description="Get intelligent analysis of dashboard data with human-readable insights about current values vs reference metrics. This provides comprehensive analysis including performance categorization, health scores, alerts, and actionable recommendations. Use this for dashboard summaries and performance analysis.",
                parameters=[
                    ToolParameter(
                        name="dashboard_id",
                        type="string",
                        description="ID of the dashboard to analyze",
                        required=True
                    ),
                    ToolParameter(
                        name="use_cache",
                        type="boolean",
                        description="Whether to use cached data (faster) or refresh from source",
                        required=False,
                        default=True
                    )
                ],
                tool_type=ToolType.GET_DASHBOARD_ANALYSIS
            ),
            
            "get_distinct_values": ToolDefinition(
                name="get_distinct_values",
                description="Get distinct values for a specific column in a table. Use this when you need to see what values are available in a column before writing SQL filters. Essential for understanding categorical data and ensuring correct filter values.",
                parameters=[
                    ToolParameter(
                        name="table_name",
                        type="string",
                        description="Full table name (e.g., 'iceberg.foundation.\"table_name\"')",
                        required=True
                    ),
                    ToolParameter(
                        name="column_name",
                        type="string",
                        description="Name of the column to get distinct values for",
                        required=True
                    ),
                    ToolParameter(
                        name="limit",
                        type="integer",
                        description="Maximum number of distinct values to return",
                        required=False,
                        default=50
                    )
                ],
                tool_type=ToolType.GET_DISTINCT_VALUES
            ),
            
            "get_table_schema": ToolDefinition(
                name="get_table_schema",
                description="Get detailed schema information for a specific table, including all column names, types, and descriptions. Use this when you need to understand the structure of a table before writing SQL queries.",
                parameters=[
                    ToolParameter(
                        name="table_name",
                        type="string",
                        description="Full table name (e.g., 'iceberg.foundation.\"table_name\"')",
                        required=True
                    )
                ],
                tool_type=ToolType.GET_TABLE_SCHEMA
            ),
            
            "execute_sql": ToolDefinition(
                name="execute_sql",
                description="Execute a SQL query and return the results. Use this to:\n- Test generated SQL queries\n- Answer data questions that require actual query execution\n- Iteratively refine queries based on results\n- Verify query correctness before presenting final answers",
                parameters=[
                    ToolParameter(
                        name="sql",
                        type="string",
                        description="The SQL query to execute (will be automatically limited to 100 rows for safety)",
                        required=True
                    ),
                    ToolParameter(
                        name="description",
                        type="string",
                        description="Brief description of what this query is trying to achieve",
                        required=False
                    )
                ],
                tool_type=ToolType.EXECUTE_SQL
            )
        }
    
    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Get tool definitions in MCP format"""
        definitions = []
        for tool in self.tools.values():
            definition = {
                "name": tool.name,
                "description": tool.description,
                "inputSchema": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
            
            for param in tool.parameters:
                prop_def = {
                    "type": param.type,
                    "description": param.description
                }
                
                if param.enum_values:
                    if param.type == "array":
                        prop_def["items"] = {
                            "type": "string",
                            "enum": param.enum_values
                        }
                    else:
                        prop_def["enum"] = param.enum_values
                
                if param.default is not None:
                    prop_def["default"] = param.default
                
                definition["inputSchema"]["properties"][param.name] = prop_def
                
                if param.required:
                    definition["inputSchema"]["required"].append(param.name)
            
            definitions.append(definition)
        
        return definitions
    
    async def execute_tool(
        self, 
        tool_name: str, 
        arguments: Dict[str, Any], 
        security_ctx: SecurityContext
    ) -> Dict[str, Any]:
        """Execute a tool with the given arguments"""
        if tool_name not in self.tools:
            return {
                "error": f"Unknown tool: {tool_name}",
                "available_tools": list(self.tools.keys())
            }
        
        tool = self.tools[tool_name]
        
        try:
            if tool.tool_type == ToolType.SEARCH_ENTITIES:
                return await self._search_entities(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_ENTITY_DETAILS:
                return await self._get_entity_details(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_DASHBOARD_CONTEXT:
                return await self._get_dashboard_context(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_CONTEXT_SUMMARY:
                return await self._get_context_summary(arguments, security_ctx)
            elif tool.tool_type == ToolType.SEARCH_DATA_PRODUCTS:
                return await self._search_data_products(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_TILE_CONFIG:
                return await self._get_tile_config(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_DASHBOARD_DATA:
                return await self._get_dashboard_data(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_TILE_DATA:
                return await self._get_tile_data(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_DASHBOARD_METRICS:
                return await self._get_dashboard_metrics(arguments, security_ctx)
            elif tool.tool_type == ToolType.COMPARE_DASHBOARD_PERIODS:
                return await self._compare_dashboard_periods(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_DASHBOARD_ANALYSIS:
                return await self._get_dashboard_analysis(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_DISTINCT_VALUES:
                return await self._get_distinct_values(arguments, security_ctx)
            elif tool.tool_type == ToolType.GET_TABLE_SCHEMA:
                return await self._get_table_schema(arguments, security_ctx)
            elif tool.tool_type == ToolType.EXECUTE_SQL:
                return await self._execute_sql(arguments, security_ctx)
            else:
                return {"error": f"Tool type {tool.tool_type} not implemented"}
        
        except Exception as e:
            logger.error(f"Error executing tool {tool_name}: {e}")
            return {"error": f"Tool execution failed: {str(e)}"}
    
    async def _search_entities(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Search for entities"""
        query = args.get("query")
        entity_types_str = args.get("entity_types", [])
        limit = args.get("limit", 20)
        
        # Convert string entity types to enum
        entity_types = []
        for et_str in entity_types_str:
            try:
                entity_types.append(EntityType(et_str))
            except ValueError:
                continue
        
        entities = await self.mcp_context.search_entities(
            security_ctx=security_ctx,
            entity_types=entity_types if entity_types else None,
            query=query
        )
        
        # Limit results
        entities = entities[:limit]
        
        # Format for LLM
        formatted_entities = []
        for entity in entities:
            formatted_entities.append({
                "id": entity.id,
                "name": entity.name,
                "type": entity.entity_type.value,
                "description": entity.description,
                "organization_id": entity.organization_id,
                "tags": entity.tags,
                "permissions": [p.value for p in entity.permissions],
                "formatted": format_entity_for_llm(entity)
            })
        
        return {
            "entities": formatted_entities,
            "total_found": len(entities),
            "query_used": query,
            "entity_types_searched": [et.value for et in entity_types] if entity_types else "all"
        }
    
    async def _get_entity_details(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get detailed entity information"""
        entity_id = args.get("entity_id")
        entity_type_str = args.get("entity_type")
        
        if not entity_id or not entity_type_str:
            return {"error": "entity_id and entity_type are required"}
        
        try:
            entity_type = EntityType(entity_type_str)
        except ValueError:
            return {"error": f"Invalid entity_type: {entity_type_str}"}
        
        details = await self.mcp_context.get_entity_details(entity_id, entity_type, security_ctx)
        
        if not details:
            return {"error": f"Entity not found or access denied: {entity_id}"}
        
        # Format based on entity type
        if isinstance(details, DashboardContext):
            return {
                "entity_type": "dashboard",
                "details": {
                    "id": details.metadata.id,
                    "name": details.metadata.name,
                    "description": details.metadata.description,
                    "tile_count": details.tile_count,
                    "organization_id": details.metadata.organization_id,
                    "tags": details.metadata.tags,
                    "data_products": [
                        {
                            "name": dp.metadata.name,
                            "description": dp.metadata.description,
                            "tables": dp.tables,
                            "field_count": len(dp.schema_info.get("fields", []))
                        }
                        for dp in details.data_products
                    ]
                },
                "formatted": format_dashboard_context_for_llm(details)
            }
        elif isinstance(details, TileContext):
            return {
                "entity_type": "tile",
                "details": {
                    "id": details.metadata.id,
                    "name": details.metadata.name,
                    "description": details.metadata.description,
                    "organization_id": details.metadata.organization_id,
                    "tags": details.metadata.tags,
                    "config": details.config_summary,
                    "is_derived": details.tile.is_derived,
                    "parent_tile_id": details.tile.parent_tile_id
                },
                "formatted": f"# Tile: {details.metadata.name}\n" + 
                           f"Description: {details.metadata.description or 'No description'}\n" +
                           f"Configuration: {json.dumps(details.config_summary, indent=2)}"
            }
        elif isinstance(details, DataProductContext):
            return {
                "entity_type": "data_product",
                "details": {
                    "name": details.metadata.name,
                    "description": details.metadata.description,
                    "tables": details.tables,
                    "schema": details.schema_info
                },
                "formatted": format_data_product_context_for_llm(details)
            }
        
        return {"error": "Unknown entity type in details"}
    
    async def _get_dashboard_context(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get comprehensive dashboard context"""
        dashboard_id = args.get("dashboard_id")
        
        if not dashboard_id:
            return {"error": "dashboard_id is required"}
        
        context = await self.mcp_context.get_dashboard_context(dashboard_id, security_ctx)
        
        if not context:
            return {"error": f"Dashboard not found or access denied: {dashboard_id}"}
        
        result = {
            "dashboard": {
                "id": context.metadata.id,
                "name": context.metadata.name,
                "description": context.metadata.description,
                "tile_count": context.tile_count,
                "organization_id": context.metadata.organization_id
            },
            "data_products": [
                {
                    "name": dp.metadata.name,
                    "description": dp.metadata.description,
                    "tables": dp.tables,
                    "schema": dp.schema_info
                }
                for dp in context.data_products
            ],
            "formatted": format_dashboard_context_for_llm(context)
        }
        
        # Include tile information if available
        if hasattr(context, 'tiles') and context.tiles:
            result["tiles"] = context.tiles
        
        return result
    
    async def _get_context_summary(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get context summary"""
        summary = await self.mcp_context.get_context_summary(security_ctx)
        
        # Create entity type descriptions
        entity_type_descriptions = {
            "dashboard": "UI Dashboards (containers with visualizations)",
            "data_product": "Data Sources/Tables (for SQL queries)",
            "tile": "Visualizations/Charts (within dashboards)"
        }
        
        # Format entity counts with descriptions
        entity_counts_formatted = []
        for entity_type, count in summary['entity_counts'].items():
            description = entity_type_descriptions.get(entity_type, entity_type)
            entity_counts_formatted.append(f"- {description}: {count}")
        
        # Format sample entities with clear type descriptions
        sample_entities_formatted = []
        for entity in summary['available_entities']:
            entity_type = entity['type']
            if entity_type == "dashboard":
                type_desc = "UI Dashboard"
            elif entity_type == "data_product":
                type_desc = "Data Source/Table"
            elif entity_type == "tile":
                type_desc = "Visualization"
            else:
                type_desc = entity_type
            
            sample_entities_formatted.append(
                f"- **{entity['name']}** ({type_desc}): {entity['description'] or 'No description'}"
            )
        
        return {
            "summary": summary,
            "formatted": f"""# Available Context Summary

User: {summary['user_id']}
Organizations: {summary['organization_count']}

## Entity Types Available:
{chr(10).join(entity_counts_formatted)}

IMPORTANT: 
- Dashboards are UI containers with visualizations
- Data Products are actual data sources/tables for SQL queries
- Tiles are individual visualizations within dashboards

## Sample Available Entities:
{chr(10).join(sample_entities_formatted)}

## Usage Tips:
- For "what dashboards are available" → Look at UI Dashboards
- For "what data is available" → Look at Data Sources/Tables
- For SQL generation → Use Data Sources/Tables, not Dashboards
"""
        }
    
    async def _search_data_products(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Search for data products with schema information"""
        query = args.get("query")
        include_schema = args.get("include_schema", True)
        
        entities = await self.mcp_context.search_entities(
            security_ctx=security_ctx,
            entity_types=[EntityType.DATA_PRODUCT],
            query=query
        )
        
        data_products = []
        for entity in entities:
            if include_schema:
                details = await self.mcp_context.get_entity_details(
                    entity.id, EntityType.DATA_PRODUCT, security_ctx
                )
                if details and isinstance(details, DataProductContext):
                    data_products.append({
                        "name": details.metadata.name,
                        "description": details.metadata.description,
                        "tables": details.tables,
                        "schema": details.schema_info,
                        "formatted": format_data_product_context_for_llm(details)
                    })
            else:
                data_products.append({
                    "name": entity.name,
                    "description": entity.description,
                    "id": entity.id
                })
        
        return {
            "data_products": data_products,
            "total_found": len(data_products),
            "query_used": query,
            "schema_included": include_schema
        }
    
    async def _get_tile_config(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get tile configuration details"""
        tile_id = args.get("tile_id")
        
        if not tile_id:
            return {"error": "tile_id is required"}
        
        details = await self.mcp_context.get_entity_details(tile_id, EntityType.TILE, security_ctx)
        
        if not details or not isinstance(details, TileContext):
            return {"error": f"Tile not found or access denied: {tile_id}"}
        
        return {
            "tile": {
                "id": details.metadata.id,
                "name": details.metadata.name,
                "description": details.metadata.description,
                "is_derived": details.tile.is_derived,
                "parent_tile_id": details.tile.parent_tile_id,
                "dimension_value": details.tile.dimension_value
            },
            "config": details.config_summary,
            "formatted": f"""# Tile Configuration: {details.metadata.name}

## Basic Info:
- ID: {details.metadata.id}
- Description: {details.metadata.description or 'No description'}
- Is Derived: {details.tile.is_derived}
- Parent Tile: {details.tile.parent_tile_id or 'None'}

## Configuration:
```json
{json.dumps(details.config_summary, indent=2)}
```

## SQL Generation Hints:
- Table: {details.config_summary.get('table_name', 'Unknown')}
- Date Column: {details.config_summary.get('date_column', 'Unknown')}
- Value Column: {details.config_summary.get('value_column', 'Unknown')}
- Aggregation: {details.config_summary.get('aggregation', 'Unknown')}
- Filters: {json.dumps(details.config_summary.get('filters', {}), indent=2)}
"""
        }
    
    async def _get_dashboard_data(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get current dashboard data"""
        dashboard_id = args.get("dashboard_id")
        use_cache = args.get("use_cache", True)
        
        if not dashboard_id:
            return {"error": "dashboard_id is required"}
        
        data = await self.mcp_context.get_dashboard_data(dashboard_id, use_cache, security_ctx)
        
        if not data:
            return {"error": f"Dashboard data not found or access denied: {dashboard_id}"}
        
        return {
            "dashboard_data": data,
            "formatted": f"Dashboard data retrieved successfully. Use this to understand what the dashboard currently shows."
        }
    
    async def _get_tile_data(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get current tile data"""
        tile_id = args.get("tile_id")
        include_history = args.get("include_history", True)
        days_historical = args.get("days_historical", 30)
        
        if not tile_id:
            return {"error": "tile_id is required"}
        
        data = await self.mcp_context.get_tile_data(tile_id, include_history, days_historical, security_ctx)
        
        if not data:
            return {"error": f"Tile data not found or access denied: {tile_id}"}
        
        return {
            "tile_data": data,
            "formatted": f"Tile data retrieved successfully. Use this to understand the current state and performance of a specific metric."
        }
    
    async def _get_dashboard_metrics(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get dashboard metrics"""
        dashboard_id = args.get("dashboard_id")
        include_trends = args.get("include_trends", True)
        
        if not dashboard_id:
            return {"error": "dashboard_id is required"}
        
        metrics = await self.mcp_context.get_dashboard_metrics(dashboard_id, include_trends, security_ctx)
        
        if not metrics:
            return {"error": f"Dashboard metrics not found or access denied: {dashboard_id}"}
        
        return {
            "dashboard_metrics": metrics,
            "formatted": f"Dashboard metrics retrieved successfully. Use this to get a high-level overview of dashboard performance."
        }
    
    async def _compare_dashboard_periods(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Compare dashboard performance between different time periods"""
        dashboard_id = args.get("dashboard_id")
        current_period = args.get("current_period")
        comparison_period = args.get("comparison_period")
        metrics = args.get("metrics", [])
        
        if not dashboard_id or not current_period or not comparison_period:
            return {"error": "dashboard_id, current_period, and comparison_period are required"}
        
        try:
            current_period_enum = DashboardPeriod(current_period)
            comparison_period_enum = DashboardPeriod(comparison_period)
        except ValueError:
            return {"error": f"Invalid period: {current_period} or {comparison_period}"}
        
        comparison_result = await self.mcp_context.compare_dashboard_periods(
            dashboard_id, current_period_enum, comparison_period_enum, metrics, security_ctx
        )
        
        if not comparison_result:
            return {"error": f"Comparison result not found or access denied: {dashboard_id}"}
        
        return {
            "comparison_result": comparison_result,
            "formatted": f"Dashboard performance comparison result retrieved successfully. Use this to analyze trends and changes in dashboard metrics over time."
        }
    
    async def _get_dashboard_analysis(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get dashboard analysis"""
        dashboard_id = args.get("dashboard_id")
        use_cache = args.get("use_cache", True)
        
        if not dashboard_id:
            return {"error": "dashboard_id is required"}
        
        analysis = await self.mcp_context.get_dashboard_analysis(dashboard_id, use_cache, security_ctx)
        
        if not analysis:
            return {"error": f"Dashboard analysis not found or access denied: {dashboard_id}"}
        
        return {
            "dashboard_analysis": analysis,
            "formatted": f"Dashboard analysis retrieved successfully. Use this for dashboard summaries and performance analysis."
        }

    async def _get_distinct_values(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get distinct values for a specific column in a table"""
        table_name = args.get("table_name")
        column_name = args.get("column_name")
        limit = args.get("limit", 50)
        
        if not table_name or not column_name:
            return {"error": "table_name and column_name are required"}
        
        values = await self.mcp_context.get_distinct_values(table_name, column_name, limit, security_ctx)
        
        if not values:
            return {"error": f"No distinct values found for table {table_name} and column {column_name}"}
        
        return {
            "distinct_values": values,
            "formatted": f"Distinct values retrieved successfully. Use this to see what values are available in a column before writing SQL filters."
        }

    async def _get_table_schema(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Get detailed schema information for a specific table"""
        table_name = args.get("table_name")
        
        if not table_name:
            return {"error": "table_name is required"}
        
        schema = await self.mcp_context.get_table_schema(table_name, security_ctx)
        
        if not schema:
            return {"error": f"Table schema not found or access denied: {table_name}"}
        
        return {
            "table_schema": schema,
            "formatted": f"Table schema retrieved successfully. Use this to understand the structure of a table before writing SQL queries."
        }

    async def _execute_sql(self, args: Dict[str, Any], security_ctx: SecurityContext) -> Dict[str, Any]:
        """Execute a SQL query and return the results"""
        sql = args.get("sql")
        description = args.get("description")
        
        if not sql:
            return {"error": "sql is required"}
        
        logger.info(f"Executing SQL via MCP tool: {description or 'No description'}")
        
        results = await self.mcp_context.execute_sql(sql, security_ctx)
        
        if not results:
            return {"error": f"SQL execution failed: {sql}"}
        
        # Format results for LLM
        if results.get("success"):
            formatted_response = {
                "execution_summary": results["summary"],
                "row_count": results["row_count"],
                "columns": results["columns"],
                "execution_time_ms": results.get("execution_time_ms"),
                "sample_data": results.get("sample_data", []),
                "full_data": results.get("data", [])
            }
            
            # Create a human-readable summary
            if results["row_count"] > 0:
                formatted_response["formatted"] = f"""SQL Query Executed Successfully:

Query: {results['sql_executed']}
Results: {results['row_count']} rows returned
Columns: {', '.join(results['columns'])}

Sample Data (first {min(5, results['row_count'])} rows):
{self._format_table_data(results['columns'], results.get('sample_data', []))}

Use this data to answer the user's question or refine the query if needed."""
            else:
                formatted_response["formatted"] = f"""SQL Query Executed Successfully:

Query: {results['sql_executed']}
Results: No rows returned (empty result set)
Columns: {', '.join(results['columns'])}

The query executed without errors but returned no data."""
            
            return formatted_response
        else:
            return {
                "error": results.get("error", "Unknown execution error"),
                "sql_executed": results.get("sql_executed", sql),
                "formatted": f"""SQL Query Failed:

Query: {results.get('sql_executed', sql)}
Error: {results.get('error', 'Unknown error')}

Please check the query syntax and table/column names."""
            }
    
    def _format_table_data(self, columns: List[str], data: List[List[Any]]) -> str:
        """Format table data for display to LLM"""
        if not data or not columns:
            return "No data to display"
        
        # Create a simple table format
        lines = []
        
        # Header
        header = " | ".join(columns)
        lines.append(header)
        lines.append("-" * len(header))
        
        # Data rows
        for row in data:
            row_str = " | ".join(str(val) if val is not None else "NULL" for val in row)
            lines.append(row_str)
        
        return "\n".join(lines)


def create_mcp_tools(mcp_context: MCPContext) -> MCPTools:
    """Factory function to create MCP tools"""
    return MCPTools(mcp_context) 