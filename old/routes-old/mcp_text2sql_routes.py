"""
MCP-Enhanced Text-to-SQL API Routes

This module provides the enhanced text-to-SQL endpoint that uses the MCP context system 
internally for better context awareness, while keeping MCP functionality internal.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import logging
import time
from datetime import datetime
from contextlib import asynccontextmanager
import asyncio

from text2sql.mcp_text2sql import (
    get_mcp_text2sql_converter, cleanup_mcp_user_converter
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
    logger.info("🔄 Starting PostgreSQL connection acquisition...")
    try:
        # Add timeout to prevent hanging
        async def get_connection():
            logger.info("📡 Getting postgres service pool...")
            pool = await postgres_service.pool
            logger.info("✅ Got postgres service pool, acquiring connection...")
            conn = await pool.acquire()
            logger.info("✅ Successfully acquired PostgreSQL connection")
            return conn
        
        # Wait for connection with 5 second timeout
        logger.info("⏱️ Waiting for connection with 5 second timeout...")
        conn = await asyncio.wait_for(get_connection(), timeout=5.0)
        logger.info("✅ PostgreSQL connection ready for use")
        
        try:
            yield conn
        finally:
            logger.info("🔄 Closing PostgreSQL connection...")
            await conn.close()
            logger.info("✅ PostgreSQL connection closed")
            
    except asyncio.TimeoutError:
        logger.error("❌ PostgreSQL connection timed out after 5 seconds")
        raise HTTPException(status_code=503, detail="Database connection timed out - please try again later")
    except Exception as e:
        logger.error(f"❌ Failed to get PostgreSQL connection: {e}")
        raise HTTPException(status_code=503, detail=f"Database connection failed: {str(e)}")


# Request/Response Models
class MCPTextToSQLRequest(BaseModel):
    query: str
    reset_chat: bool = True
    max_retries: int = 2
    dashboard_id: Optional[str] = None
    conversation_id: Optional[str] = None
    use_mcp_context: bool = True


class MCPTextToSQLResponse(BaseModel):
    sql: str
    content: str  # Main response content for UI rendering
    explanation: str  # SQL explanation (only when SQL is generated)
    execution_result: Dict[str, Any]
    retries: int
    conversation_id: str
    message_id: str
    mcp_context_used: bool = False
    available_entities: Optional[List[Dict[str, Any]]] = None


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
    logger.info(f"🚀 Received MCP text-to-SQL request: {request.query}")
    
    start_time = time.time()
    
    # Get user ID
    user_id = user.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="User not authenticated")
    
    logger.info(f"👤 User ID: {user_id}, Dashboard ID: {request.dashboard_id}")
    
    # Handle conversation
    logger.info("🔄 Setting up conversation...")
    if request.conversation_id:
        conversation = await conversation_service.get_conversation(request.conversation_id)
        if not conversation or conversation.user_id != user_id:
            raise HTTPException(status_code=403, detail="You don't have access to this conversation")
        conversation_id = request.conversation_id
        logger.info(f"✅ Using existing conversation: {conversation_id}")
    else:
        conversation = await conversation_service.create_conversation(
            user_id=user_id,
            dashboard_id=request.dashboard_id
        )
        conversation_id = str(conversation.id)
        logger.info(f"✅ Created new conversation: {conversation_id}")
        
        await conversation_service.increment_conversation_count(
            user_id=user_id,
            input_date=datetime.now()
        )
    
    # Store user query
    logger.info("💾 Storing user message...")
    user_message = await conversation_service.add_message(
        conversation_id=conversation_id,
        user_id=user_id,
        role=MessageRole.USER,
        content=request.query
    )
    logger.info("✅ User message stored")
    
    try:
        # Get PostgreSQL connection
        logger.info("🔄 Getting PostgreSQL connection...")
        async with get_postgres_connection() as pg_conn:
            logger.info("✅ PostgreSQL connection established")
            
            # Get MCP-enhanced converter
            logger.info("🔄 Creating MCP text2sql converter...")
            converter = await get_mcp_text2sql_converter(
                pg_conn=pg_conn,
                user=user,
                access_token=user.get("access_token"),
                dashboard_id=request.dashboard_id
            )
            logger.info("✅ MCP text2sql converter created")
            
            # Set conversation context
            logger.info("🔄 Setting conversation context...")
            converter.conversation_id = conversation_id
            converter.user_id = user_id
            # Mark if this is a new conversation for proper title generation
            converter.is_new_conversation = not request.conversation_id
            logger.info("✅ Conversation context set")
            
            # Generate SQL with MCP context
            logger.info("🔄 Generating SQL with MCP context...")
            result = await converter.generate_and_execute_with_retry(
                request.query,
                max_retries=request.max_retries,
                reset_chat=request.reset_chat
            )
            logger.info("✅ SQL generation completed")
            
            # Calculate processing time
            processing_time = time.time() - start_time
            logger.info(f"⏱️ Processing time: {processing_time:.2f}s")
            
            # Extract values from result
            sql = result.get("sql", "")
            explanation = result.get("explanation", "")
            execution_result = result.get("execution_result", {})
            retries = result.get("retries", 0)
            
            # Determine content and explanation based on whether SQL was generated
            is_sql_response = result.get("is_sql_response", bool(sql))
            
            if is_sql_response and sql:
                # SQL was generated - content is the explanation, explanation explains the SQL
                content = explanation  # Main response content for UI
                sql_explanation = explanation  # Keep explanation for SQL
            else:
                # No SQL generated (informational response) - content is the explanation, no SQL explanation needed
                content = explanation  # Main response content for UI  
                sql_explanation = ""  # No SQL explanation needed for non-SQL responses
            
            logger.info(f"📊 Result: SQL length={len(sql)}, Content length={len(content)}, Is SQL response={is_sql_response}")
            
            # Update conversation title if this is a new conversation and we have metadata
            conversation_metadata = result.get("conversation_metadata")
            if conversation_metadata and not request.conversation_id:
                # This is a new conversation, update the title
                generated_title = conversation_metadata.get("title", "Data Query")
                logger.info(f"📝 Updating conversation title to: '{generated_title}'")
                success = await conversation_service.update_conversation_title(
                    conversation_id, generated_title
                )
                if success:
                    logger.info("✅ Conversation title updated successfully")
                else:
                    logger.warning("⚠️ Failed to update conversation title")
            
            # Get available entities for context - ONLY entities that were actually accessed
            available_entities = []
            if request.use_mcp_context and converter.security_context:
                try:
                    # FIXED: Only return entities that were actually accessed via anchors
                    # This preserves the MCP lightweight design - no upfront loading
                    anchors = converter.get_anchors()
                    if anchors:
                        logger.info(f"🔗 Including {len(anchors)} accessed entities in response")
                        available_entities = anchors
                    else:
                        logger.info("🔗 No entities were accessed during this query")
                except Exception as e:
                    logger.warning(f"⚠️ Could not get accessed entities: {e}")
            
            # Save assistant response - use content as the main message content
            logger.info("💾 Saving assistant response...")
            assistant_message = await conversation_service.add_message(
                conversation_id=conversation_id,
                user_id=user_id,
                role=MessageRole.ASSISTANT,
                content=content,  # Use content (main response) for storage
                tokens_used=result.get("tokens_used", 0),
                sql_generated=sql,
                execution_success=execution_result.get("success", False),
                processing_time=processing_time,
                retries=retries,
                execution_result=execution_result
            )
            logger.info("✅ Assistant response saved")
            
            response = MCPTextToSQLResponse(
                sql=sql,
                content=content,  # Main response content for UI rendering
                explanation=sql_explanation,  # SQL explanation (empty for non-SQL responses)
                execution_result=execution_result,
                retries=retries,
                conversation_id=conversation_id,
                message_id=str(assistant_message.id),
                mcp_context_used=request.use_mcp_context,
                available_entities=available_entities if request.use_mcp_context else None
            )
            
            logger.info(f"🎉 Generated SQL with MCP context, success={execution_result.get('success', False)}, "
                       f"retries={retries}, time={processing_time:.2f}s")
            
            return response
            
    except Exception as e:
        logger.error(f"❌ Error in MCP text-to-SQL generation: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate SQL: {str(e)}")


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