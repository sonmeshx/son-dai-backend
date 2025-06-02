"""
MCP-Enhanced Text-to-SQL API Routes

This module provides API endpoints that use the MCP context system for
secure, context-aware text-to-SQL generation.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import logging
import time
from datetime import datetime
from contextlib import asynccontextmanager

from text2sql.mcp_text2sql import (
    get_mcp_text2sql_converter, cleanup_mcp_user_converter,
    get_user_accessible_data_products
)
from services.conversation_service import conversation_service
from models.user_conversations import MessageRole, FeedbackType
from auth import get_current_user
from services.postgres_service import postgres_service

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(tags=["mcp-text2sql"])


@asynccontextmanager
async def get_postgres_connection():
    """Context manager for PostgreSQL connections using the postgres service pool"""
    if postgres_service._pool is None:
        await postgres_service.init_pool()
    
    async with postgres_service._pool.acquire() as conn:
        yield conn


# Request/Response Models
class MCPTextToSQLRequest(BaseModel):
    query: str
    reset_chat: bool = True
    max_retries: int = 2
    dashboard_id: Optional[str] = None
    conversation_id: Optional[str] = None
    use_mcp_context: bool = True


class MCPContextSearchRequest(BaseModel):
    query: Optional[str] = None
    entity_types: Optional[List[str]] = None
    limit: int = 20


class MCPEntityDetailsRequest(BaseModel):
    entity_id: str
    entity_type: str


class MCPTextToSQLResponse(BaseModel):
    sql: str
    explanation: str
    execution_result: Dict[str, Any]
    retries: int
    conversation_id: str
    message_id: str
    mcp_context_used: bool = False
    available_entities: Optional[List[Dict[str, Any]]] = None


class MCPContextResponse(BaseModel):
    entities: List[Dict[str, Any]]
    total_found: int
    query_used: Optional[str] = None
    entity_types_searched: List[str]


class MCPEntityDetailsResponse(BaseModel):
    entity_type: str
    details: Dict[str, Any]
    formatted: str


class MCPContextSummaryResponse(BaseModel):
    summary: Dict[str, Any]
    formatted: str


@router.post("/mcp/text2sql", response_model=MCPTextToSQLResponse)
async def generate_sql_with_mcp(
    request: MCPTextToSQLRequest, 
    user: dict = Depends(get_current_user)
):
    """
    Generate SQL from natural language using MCP context system
    
    This endpoint provides enhanced text-to-SQL with secure access to
    dashboards, tiles, and data products through the MCP context system.
    """
    logger.info(f"Received MCP text-to-SQL request: {request.query}")
    
    start_time = time.time()
    
    # Get user ID
    user_id = user.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="User not authenticated")
    
    # Handle conversation
    if request.conversation_id:
        conversation = await conversation_service.get_conversation(request.conversation_id)
        if not conversation or conversation.user_id != user_id:
            raise HTTPException(status_code=403, detail="You don't have access to this conversation")
        conversation_id = request.conversation_id
    else:
        conversation = await conversation_service.create_conversation(
            user_id=user_id,
            dashboard_id=request.dashboard_id
        )
        conversation_id = str(conversation.id)
        
        await conversation_service.increment_conversation_count(
            user_id=user_id,
            input_date=datetime.now()
        )
    
    # Store user query
    user_message = await conversation_service.add_message(
        conversation_id=conversation_id,
        user_id=user_id,
        role=MessageRole.USER,
        content=request.query
    )
    
    try:
        # Get PostgreSQL connection
        async with get_postgres_connection() as pg_conn:
            # Get MCP-enhanced converter
            converter = await get_mcp_text2sql_converter(
                pg_conn=pg_conn,
                user=user,
                access_token=user.get("access_token"),
                dashboard_id=request.dashboard_id
            )
            
            # Set conversation context
            converter.conversation_id = conversation_id
            converter.user_id = user_id
            
            # Generate SQL with MCP context
            result = await converter.generate_and_execute_with_retry(
                request.query,
                max_retries=request.max_retries,
                reset_chat=request.reset_chat
            )
            
            # Calculate processing time
            processing_time = time.time() - start_time
            
            # Extract values from result
            sql = result.get("sql", "")
            explanation = result.get("explanation", "")
            execution_result = result.get("execution_result", {})
            retries = result.get("retries", 0)
            
            # Get available entities for context
            available_entities = []
            if request.use_mcp_context and converter.security_context:
                try:
                    entities = await converter.mcp_context.search_entities(
                        converter.security_context,
                        limit=10
                    )
                    available_entities = [
                        {
                            "id": e.id,
                            "name": e.name,
                            "type": e.entity_type.value,
                            "description": e.description
                        }
                        for e in entities
                    ]
                except Exception as e:
                    logger.warning(f"Could not get available entities: {e}")
            
            # Save assistant response
            assistant_message = await conversation_service.add_message(
                conversation_id=conversation_id,
                user_id=user_id,
                role=MessageRole.ASSISTANT,
                content=explanation,
                tokens_used=result.get("tokens_used", 0),
                sql_generated=sql,
                execution_success=execution_result.get("success", False),
                processing_time=processing_time,
                retries=retries,
                execution_result=execution_result
            )
            
            response = MCPTextToSQLResponse(
                sql=sql,
                explanation=explanation,
                execution_result=execution_result,
                retries=retries,
                conversation_id=conversation_id,
                message_id=str(assistant_message.id),
                mcp_context_used=request.use_mcp_context,
                available_entities=available_entities if request.use_mcp_context else None
            )
            
            logger.info(f"Generated SQL with MCP context, success={execution_result.get('success', False)}, "
                       f"retries={retries}, time={processing_time:.2f}s")
            
            return response
            
    except Exception as e:
        logger.error(f"Error in MCP text-to-SQL generation: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate SQL: {str(e)}")


@router.post("/mcp/search-entities", response_model=MCPContextResponse)
async def search_entities(
    request: MCPContextSearchRequest,
    user: dict = Depends(get_current_user)
):
    """
    Search for entities (dashboards, tiles, data products) accessible to the user
    """
    user_id = user.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="User not authenticated")
    
    try:
        async with get_postgres_connection() as pg_conn:
            # Get MCP converter to access context
            converter = await get_mcp_text2sql_converter(
                pg_conn=pg_conn,
                user=user,
                access_token=user.get("access_token")
            )
            
            # Convert entity types
            from mcp.context import EntityType
            entity_types = []
            if request.entity_types:
                for et_str in request.entity_types:
                    try:
                        entity_types.append(EntityType(et_str))
                    except ValueError:
                        continue
            
            # Search entities
            entities = await converter.mcp_context.search_entities(
                security_ctx=converter.security_context,
                entity_types=entity_types if entity_types else None,
                query=request.query
            )
            
            # Limit results
            entities = entities[:request.limit]
            
            # Format response
            formatted_entities = []
            for entity in entities:
                formatted_entities.append({
                    "id": entity.id,
                    "name": entity.name,
                    "type": entity.entity_type.value,
                    "description": entity.description,
                    "organization_id": entity.organization_id,
                    "tags": entity.tags,
                    "permissions": [p.value for p in entity.permissions]
                })
            
            return MCPContextResponse(
                entities=formatted_entities,
                total_found=len(entities),
                query_used=request.query,
                entity_types_searched=[et.value for et in entity_types] if entity_types else ["all"]
            )
            
    except Exception as e:
        logger.error(f"Error searching entities: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to search entities: {str(e)}")


@router.post("/mcp/entity-details", response_model=MCPEntityDetailsResponse)
async def get_entity_details(
    request: MCPEntityDetailsRequest,
    user: dict = Depends(get_current_user)
):
    """
    Get detailed information about a specific entity
    """
    user_id = user.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="User not authenticated")
    
    try:
        async with get_postgres_connection() as pg_conn:
            # Get MCP converter to access context
            converter = await get_mcp_text2sql_converter(
                pg_conn=pg_conn,
                user=user,
                access_token=user.get("access_token")
            )
            
            # Convert entity type
            from mcp.context import EntityType
            try:
                entity_type = EntityType(request.entity_type)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid entity_type: {request.entity_type}")
            
            # Get entity details
            details = await converter.mcp_context.get_entity_details(
                request.entity_id, entity_type, converter.security_context
            )
            
            if not details:
                raise HTTPException(status_code=404, detail="Entity not found or access denied")
            
            # Format response based on entity type
            from mcp.context import DashboardContext, TileContext, DataProductContext
            from mcp.context import format_dashboard_context_for_llm, format_data_product_context_for_llm
            
            if isinstance(details, DashboardContext):
                return MCPEntityDetailsResponse(
                    entity_type="dashboard",
                    details={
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
                    formatted=format_dashboard_context_for_llm(details)
                )
            elif isinstance(details, TileContext):
                return MCPEntityDetailsResponse(
                    entity_type="tile",
                    details={
                        "id": details.metadata.id,
                        "name": details.metadata.name,
                        "description": details.metadata.description,
                        "organization_id": details.metadata.organization_id,
                        "tags": details.metadata.tags,
                        "config": details.config_summary,
                        "is_derived": details.tile.is_derived,
                        "parent_tile_id": details.tile.parent_tile_id
                    },
                    formatted=f"# Tile: {details.metadata.name}\n" + 
                             f"Description: {details.metadata.description or 'No description'}\n" +
                             f"Configuration: {details.config_summary}"
                )
            elif isinstance(details, DataProductContext):
                return MCPEntityDetailsResponse(
                    entity_type="data_product",
                    details={
                        "name": details.metadata.name,
                        "description": details.metadata.description,
                        "tables": details.tables,
                        "schema": details.schema_info
                    },
                    formatted=format_data_product_context_for_llm(details)
                )
            else:
                raise HTTPException(status_code=500, detail="Unknown entity type in details")
                
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting entity details: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get entity details: {str(e)}")


@router.get("/mcp/context-summary", response_model=MCPContextSummaryResponse)
async def get_context_summary(user: dict = Depends(get_current_user)):
    """
    Get a summary of all available context for the current user
    """
    user_id = user.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="User not authenticated")
    
    try:
        async with get_postgres_connection() as pg_conn:
            # Get MCP converter to access context
            converter = await get_mcp_text2sql_converter(
                pg_conn=pg_conn,
                user=user,
                access_token=user.get("access_token")
            )
            
            # Get context summary
            summary = await converter.mcp_context.get_context_summary(converter.security_context)
            
            formatted = f"""# Available Context Summary

User: {summary['user_id']}
Organizations: {summary['organization_count']}

## Entity Counts:
{chr(10).join(f"- {entity_type}: {count}" for entity_type, count in summary['entity_counts'].items())}

## Sample Available Entities:
{chr(10).join(f"- **{entity['name']}** ({entity['type']}): {entity['description'] or 'No description'}" for entity in summary['available_entities'])}
"""
            
            return MCPContextSummaryResponse(
                summary=summary,
                formatted=formatted
            )
            
    except Exception as e:
        logger.error(f"Error getting context summary: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get context summary: {str(e)}")


@router.get("/mcp/data-products")
async def get_accessible_data_products(user: dict = Depends(get_current_user)):
    """
    Get data products accessible to the current user
    """
    user_id = user.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="User not authenticated")
    
    try:
        async with get_postgres_connection() as pg_conn:
            data_products = await get_user_accessible_data_products(
                pg_conn, user, user.get("access_token")
            )
            
            return {
                "data_products": data_products,
                "total_count": len(data_products)
            }
            
    except Exception as e:
        logger.error(f"Error getting accessible data products: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get data products: {str(e)}")


@router.get("/mcp/dashboard-context/{dashboard_id}")
async def get_dashboard_context(
    dashboard_id: str,
    user: dict = Depends(get_current_user)
):
    """
    Get comprehensive context for a specific dashboard
    """
    user_id = user.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="User not authenticated")
    
    try:
        async with get_postgres_connection() as pg_conn:
            # Get MCP converter to access context
            converter = await get_mcp_text2sql_converter(
                pg_conn=pg_conn,
                user=user,
                access_token=user.get("access_token"),
                dashboard_id=dashboard_id
            )
            
            # Get dashboard context
            context = await converter.mcp_context.get_dashboard_context(
                dashboard_id, converter.security_context
            )
            
            if not context:
                raise HTTPException(status_code=404, detail="Dashboard not found or access denied")
            
            from mcp.context import format_dashboard_context_for_llm
            
            return {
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
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting dashboard context: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get dashboard context: {str(e)}")


@router.post("/mcp/cleanup")
async def cleanup_user_context(user: dict = Depends(get_current_user)):
    """
    Clean up MCP context and resources for the current user
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        await cleanup_mcp_user_converter(user_id)
        
        return {
            "status": "success",
            "message": f"Cleaned up MCP context for user {user_id}"
        }
        
    except Exception as e:
        logger.error(f"Error cleaning up MCP context: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to cleanup context: {str(e)}")


@router.get("/mcp/health")
async def mcp_health_check():
    """Health check for MCP system"""
    try:
        # Basic health check - verify we can import MCP modules
        from mcp.context import MCPContext
        from mcp.tools import MCPTools
        
        return {
            "status": "healthy",
            "mcp_context_available": True,
            "mcp_tools_available": True
        }
    except Exception as e:
        logger.error(f"MCP health check failed: {e}", exc_info=True)
        return {
            "status": "unhealthy",
            "error": str(e),
            "mcp_context_available": False,
            "mcp_tools_available": False
        } 