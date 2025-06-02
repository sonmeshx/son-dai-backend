"""
MCP (Model Context Protocol) Module

This module provides a secure, context-aware system for exposing data entities
(dashboards, tiles, data products) to LLMs for text-to-SQL generation.

The MCP system ensures that:
1. Users only see data they have permission to access
2. Security context is properly enforced
3. Data entities are presented in a structured, LLM-friendly format
4. Tools are available for discovery and interaction with data
"""

from .context import (
    MCPContext,
    SecurityContext,
    EntityType,
    EntityMetadata,
    DashboardContext,
    TileContext,
    DataProductContext,
    format_entity_for_llm,
    format_dashboard_context_for_llm,
    format_data_product_context_for_llm
)

from .tools import (
    MCPTools,
    ToolType,
    ToolParameter,
    ToolDefinition,
    create_mcp_tools
)

__all__ = [
    # Context classes
    "MCPContext",
    "SecurityContext",
    "EntityType",
    "EntityMetadata",
    "DashboardContext",
    "TileContext", 
    "DataProductContext",
    
    # Formatting functions
    "format_entity_for_llm",
    "format_dashboard_context_for_llm",
    "format_data_product_context_for_llm",
    
    # Tools classes
    "MCPTools",
    "ToolType",
    "ToolParameter",
    "ToolDefinition",
    "create_mcp_tools"
] 