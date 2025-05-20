from fastapi import APIRouter, HTTPException, Depends, Header
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import logging
import time
from datetime import datetime

from text2sql.text2sql import TextToSQL, get_text2sql_converter, DISTINCT_VALUES_CACHE_TTL, cleanup_user_converter
from services.conversation_service import conversation_service
from models.user_conversations import MessageRole, FeedbackType
from bson import ObjectId
from auth import get_current_user

# Set up logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(tags=["text2sql"])

# Define request and response models
class TextToSQLRequest(BaseModel):
    query: str
    reset_chat: bool = True
    max_retries: int = 2
    dashboard_id: Optional[str] = None

class ExecutionResult(BaseModel):
    result_type: str  # "single_value", "multiple_rows", or "error"
    success: bool
    # Error fields
    error: Optional[str] = None
    retry_suggested: Optional[bool] = False
    connection_error: Optional[bool] = False
    # Data fields for different result types
    value: Optional[Any] = None  # For single_value result
    rows: Optional[List[Dict[str, Any]]] = None  # For multiple_rows result
    row_count: Optional[int] = None  # For multiple_rows result

class TextToSQLResponse(BaseModel):
    sql: str
    explanation: str
    execution_result: ExecutionResult
    retries: int
    conversation_id: str  # Add conversation_id to response
    message_id: str  # Add message_id for feedback

class FeedbackRequest(BaseModel):
    """Request model for submitting feedback"""
    conversation_id: str
    message_id: str
    feedback_type: FeedbackType
    comment: Optional[str] = None

class ConversationListResponse(BaseModel):
    """Response model for listing conversations"""
    conversations: List[Dict[str, Any]]

class MessageListResponse(BaseModel):
    """Response model for listing messages"""
    messages: List[Dict[str, Any]]

class UserStatsResponse(BaseModel):
    """Response model for user statistics"""
    stats: List[Dict[str, Any]]
    summary: Dict[str, Any]

class SampleQuery(BaseModel):
    """Sample query for the UI"""
    text: str
    description: Optional[str] = None

class QueryCapability(BaseModel):
    """Capability information for the UI about what can be queried"""
    data_domains: List[str]
    supported_query_types: List[str]
    time_ranges: List[str]
    example_entities: List[str]

# Define a dependency that gets text2sql converter with dashboard_id and user_id
async def get_converter(dashboard_id: Optional[str] = None, user_id: Optional[str] = None):
    """Get text2sql converter with optional dashboard_id and user_id"""
    return await get_text2sql_converter(dashboard_id, user_id)

@router.post("/text2sql", response_model=TextToSQLResponse)
async def generate_sql_api(request: TextToSQLRequest, user: dict = Depends(get_current_user)):
    """
    Generate SQL from natural language query and execute it
    
    This endpoint handles the entire text-to-SQL workflow:
    1. Converting natural language to SQL
    2. Executing the SQL
    3. Retrying with fixes if errors occur
    4. Returning results in a structured format
    
    When dashboard_id is provided, only the schema for products used in that dashboard will be available.
    """
    logger.info(f"Received text-to-SQL request: {request.query}")
    
    # Start timing the request processing
    start_time = time.time()
    
    # Get user ID from the authenticated user
    user_id = user.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="User not authenticated")
    
    # Get converter with dashboard_id and user_id
    converter = await get_converter(dashboard_id=request.dashboard_id, user_id=user_id)
    
    # Create a new conversation
    conversation = await conversation_service.create_conversation(
        user_id=user_id,
        dashboard_id=request.dashboard_id
    )
    conversation_id = str(conversation.id)
    
    # Increment conversation count for this user
    await conversation_service.increment_conversation_count(
        user_id=user_id,
        date=datetime.now()
    )
    
    # Store user query in conversation history
    user_message = await conversation_service.add_message(
        conversation_id=conversation_id,
        user_id=user_id,
        role=MessageRole.USER,
        content=request.query
    )
    
    # Generate SQL with auto-retry
    try:
        # Add dashboard context to the query if dashboard_id is provided
        enhanced_query = request.query
        if request.dashboard_id:
            # If dashboard_id is provided, we'll add a hint to the query
            # This will help the LLM understand the context
            enhanced_query = f"For the current dashboard, {request.query}"
            logger.info(f"Enhanced query with dashboard context: {enhanced_query}")
        
        result = await converter.generate_and_execute_with_retry(
            enhanced_query, 
            max_retries=request.max_retries,
            reset_chat=request.reset_chat
        )
        
        # Calculate processing time
        processing_time = time.time() - start_time
        logger.info(f"Query processing time: {processing_time:.2f} seconds")
        
        # Check if execution was successful
        success = result.get("execution_result", {}).get("success", False)
        
        # Ensure execution_result has all required fields
        execution_result = result.get("execution_result", {})
        if "retry_suggested" not in execution_result:
            execution_result["retry_suggested"] = not execution_result.get("success", False)
        
        # Add information about dashboard-specific schema
        explanation = result.get("explanation", "")
        if request.dashboard_id:
            dashboard_note = f"\n\nNote: This query was generated using only the schema for tables used in dashboard {request.dashboard_id}."
            explanation += dashboard_note
        
        # Get number of retries
        retries = result.get("retries", 0)
        
        # Add processing time information to explanation if it took more than 3 seconds
        if processing_time > 3:
            time_note = f"\n\nProcessing time: {processing_time:.2f} seconds"
            if retries > 0:
                time_note += f" (including {retries} retry/retries)"
            explanation += time_note
        
        # Save assistant response to conversation history
        assistant_message = await conversation_service.add_message(
            conversation_id=conversation_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            content=explanation,
            tokens_used=result.get("tokens_used", 0),
            sql_generated=result.get("sql", ""),
            execution_success=execution_result.get("success", False),
            processing_time=processing_time,
            retries=retries
        )
        
        response = {
            "sql": result.get("sql", ""),
            "explanation": explanation,
            "execution_result": execution_result,
            "retries": retries,
            "conversation_id": conversation_id,
            "message_id": str(assistant_message.id)
        }
        
        logger.info(f"Generated SQL with success={execution_result.get('success', False)}, retries={retries}, time={processing_time:.2f}s")
        return response
    except Exception as e:
        # Calculate processing time even for errors
        processing_time = time.time() - start_time
        logger.error(f"Error in generate_sql_api after {processing_time:.2f}s: {e}", exc_info=True)
        
        # Save error message to conversation
        error_msg = f"An error occurred: {str(e)}"
        assistant_message = await conversation_service.add_message(
            conversation_id=conversation_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            content=error_msg,
            execution_success=False,
            processing_time=processing_time
        )
        
        # Return a structured error response with retry suggestion
        return {
            "sql": "",
            "explanation": error_msg,
            "execution_result": {
                "result_type": "error",
                "error": f"An unexpected error occurred: {str(e)}. Please try again.",
                "success": False,
                "retry_suggested": True
            },
            "retries": 0,
            "conversation_id": conversation_id,
            "message_id": str(assistant_message.id)
        }

@router.post("/feedback")
async def add_feedback(request: FeedbackRequest, user: dict = Depends(get_current_user)):
    """
    Add user feedback for a specific message
    
    This feedback helps improve the system and track user satisfaction.
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
            
        feedback = await conversation_service.add_feedback(
            conversation_id=request.conversation_id,
            message_id=request.message_id,
            user_id=user_id,
            feedback_type=request.feedback_type,
            comment=request.comment
        )
        
        return {
            "status": "success",
            "message": f"Feedback recorded successfully", 
            "feedback_id": str(feedback.id)
        }
    except Exception as e:
        logger.error(f"Error recording feedback: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to record feedback: {str(e)}")

@router.get("/conversations", response_model=ConversationListResponse)
async def get_user_conversations(user: dict = Depends(get_current_user), active_only: bool = False):
    """
    Get all conversations for the current user
    
    Returns a list of conversations with their metadata.
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
            
        conversations = await conversation_service.get_user_conversations(user_id, active_only)
        
        # Convert to serializable format
        result = []
        for conversation in conversations:
            result.append({
                "id": str(conversation.id),
                "title": conversation.title,
                "created_at": conversation.created_at.isoformat(),
                "updated_at": conversation.updated_at.isoformat(),
                "dashboard_id": conversation.dashboard_id,
                "is_active": conversation.is_active
            })
        
        return {"conversations": result}
    except Exception as e:
        logger.error(f"Error getting conversations for user {user_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get conversations: {str(e)}")

@router.get("/conversations/{conversation_id}/messages", response_model=MessageListResponse)
async def get_conversation_messages(conversation_id: str, user: dict = Depends(get_current_user), limit: int = 100, offset: int = 0):
    """
    Get all messages for a specific conversation
    
    Returns messages in chronological order.
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
            
        # Verify user has access to this conversation
        conversation = await conversation_service.get_conversation(conversation_id)
        if not conversation or conversation.user_id != user_id:
            raise HTTPException(status_code=403, detail="You don't have access to this conversation")
            
        messages = await conversation_service.get_conversation_messages(conversation_id, limit, offset)
        
        # Convert to serializable format
        result = []
        for message in messages:
            result.append({
                "id": str(message.id),
                "role": message.role,
                "content": message.content,
                "timestamp": message.timestamp.isoformat(),
                "tokens_used": message.tokens_used,
                "sql_generated": message.sql_generated,
                "execution_success": message.execution_success,
                "processing_time": message.processing_time,
                "retries": message.retries
            })
        
        return {"messages": result}
    except Exception as e:
        logger.error(f"Error getting messages for conversation {conversation_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get messages: {str(e)}")

@router.post("/conversations/{conversation_id}/update")
async def update_conversation(conversation_id: str, title: str, user: dict = Depends(get_current_user)):
    """
    Update a conversation's metadata
    
    Currently supports updating the title.
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
            
        # Verify user has access to this conversation
        conversation = await conversation_service.get_conversation(conversation_id)
        if not conversation or conversation.user_id != user_id:
            raise HTTPException(status_code=403, detail="You don't have access to this conversation")
            
        success = await conversation_service.update_conversation_title(conversation_id, title)
        if not success:
            raise HTTPException(status_code=404, detail=f"Conversation not found: {conversation_id}")
            
        return {"status": "success", "message": "Conversation updated"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating conversation {conversation_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update conversation: {str(e)}")

@router.post("/conversations/{conversation_id}/archive")
async def archive_conversation(conversation_id: str, user: dict = Depends(get_current_user)):
    """
    Archive a conversation
    
    Marks the conversation as inactive.
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
            
        # Verify user has access to this conversation
        conversation = await conversation_service.get_conversation(conversation_id)
        if not conversation or conversation.user_id != user_id:
            raise HTTPException(status_code=403, detail="You don't have access to this conversation")
            
        success = await conversation_service.mark_conversation_inactive(conversation_id)
        if not success:
            raise HTTPException(status_code=404, detail=f"Conversation not found: {conversation_id}")
            
        return {"status": "success", "message": "Conversation archived"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error archiving conversation {conversation_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to archive conversation: {str(e)}")

@router.get("/stats", response_model=UserStatsResponse)
async def get_user_statistics(user: dict = Depends(get_current_user), days: int = 30):
    """
    Get activity statistics for the current user
    
    Returns daily activity stats and a summary.
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
            
        # Get daily stats
        stats = await conversation_service.get_user_stats(user_id, days)
        
        # Get feedback summary
        feedback_summary = await conversation_service.get_feedback_summary(user_id)
        
        # Convert stats to serializable format
        result = []
        for stat in stats:
            result.append({
                "date": stat.date.isoformat(),
                "total_conversations": stat.total_conversations,
                "total_messages": stat.total_messages,
                "total_tokens": stat.total_tokens,
                "total_sql_queries": stat.total_sql_queries,
                "successful_queries": stat.successful_queries,
                "failed_queries": stat.failed_queries,
                "total_feedback": stat.total_feedback,
                "positive_feedback": stat.positive_feedback,
                "negative_feedback": stat.negative_feedback,
                "total_retries": stat.total_retries,
                "total_processing_time": stat.total_processing_time,
                "avg_processing_time": stat.avg_processing_time
            })
        
        # Calculate summary across all days
        total_sql_queries = sum(s.total_sql_queries for s in stats)
        total_processing_time = sum(s.total_processing_time for s in stats)
        avg_processing_time = 0
        if total_sql_queries > 0:
            avg_processing_time = total_processing_time / total_sql_queries
            
        summary = {
            "total_conversations": sum(s.total_conversations for s in stats),
            "total_messages": sum(s.total_messages for s in stats),
            "total_tokens": sum(s.total_tokens for s in stats),
            "total_sql_queries": total_sql_queries,
            "successful_queries": sum(s.successful_queries for s in stats),
            "failed_queries": sum(s.failed_queries for s in stats),
            "total_feedback": feedback_summary["total_feedback"],
            "positive_feedback": feedback_summary["positive_feedback"],
            "negative_feedback": feedback_summary["negative_feedback"],
            "positive_percentage": feedback_summary["positive_percentage"],
            "total_retries": sum(s.total_retries for s in stats),
            "total_processing_time": total_processing_time,
            "avg_processing_time": avg_processing_time
        }
        
        return {"stats": result, "summary": summary}
    except Exception as e:
        logger.error(f"Error getting statistics for user {user_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get user statistics: {str(e)}")

@router.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Just check if we can create a converter
        converter = await get_converter()
        return {"status": "healthy", "converter_initialized": converter is not None}
    except Exception as e:
        logger.error(f"Health check failed: {e}", exc_info=True)
        return {"status": "unhealthy", "error": str(e)}

@router.get("/sample_queries", response_model=List[SampleQuery])
async def get_sample_queries():
    """
    Get sample natural language queries for the UI
    
    These can be used to populate a dropdown of example queries
    that users can select from
    """
    # These samples would ideally come from a database or config,
    # but for simplicity we're hardcoding them here
    samples = [
        {
            "text": "Show me total revenue by product category for last month",
            "description": "Revenue analysis by category"
        },
        {
            "text": "What were our top 5 selling products last quarter?",
            "description": "Top products by sales"
        },
        {
            "text": "Compare sales between this year and last year by month",
            "description": "Year-over-year comparison"
        },
        {
            "text": "Which customers made the most purchases in 2023?",
            "description": "Top customers"
        },
        {
            "text": "Show me average order value by region",
            "description": "Regional performance"
        }
    ]
    
    return samples

@router.post("/reset_chat")
async def reset_chat(dashboard_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    """
    Reset the chat history for the text-to-SQL converter
    
    Use this when starting a new conversation
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
            
        converter = await get_converter(dashboard_id, user_id)
        converter.reset_chat()
        return {"success": True, "message": "Chat history reset successfully"}
    except Exception as e:
        logger.error(f"Error resetting chat history: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to reset chat history: {str(e)}")

@router.get("/capabilities", response_model=QueryCapability)
async def get_capabilities(dashboard_id: Optional[str] = None):
    """
    Get information about what can be queried
    
    Returns high-level information about available data domains and query capabilities
    without exposing detailed schema information
    """
    try:
        # Get products/tables from the converter to generate capabilities
        converter = await get_converter(dashboard_id)
        products = converter.products
        
        # Extract domain names from products
        data_domains = []
        example_entities = []
        
        for product in products:
            # Add product name as a domain
            product_name = product.name.lower()
            if product_name and product_name not in data_domains:
                data_domains.append(product_name)
            
            # Extract a few entity examples for the UI
            for field in product.data_schema:
                field_name = field.name.lower()
                if (field_name.endswith('_id') or 
                    field_name.endswith('_name') or 
                    field_name.endswith('_type')):
                    entity_name = field_name.replace('_id', '').replace('_name', '').replace('_type', '')
                    if entity_name and entity_name not in example_entities:
                        example_entities.append(entity_name)
        
        # Provide useful capabilities information for the UI
        capabilities = {
            "data_domains": sorted(data_domains),
            "supported_query_types": [
                "aggregation", 
                "filtering", 
                "sorting",
                "grouping",
                "time series",
                "comparison"
            ],
            "time_ranges": [
                "today",
                "yesterday",
                "this week",
                "last week",
                "this month",
                "last month",
                "this quarter", 
                "last quarter",
                "this year",
                "last year"
            ],
            "example_entities": sorted(example_entities[:10])  # Limit to 10 examples
        }
            
        return capabilities
    except Exception as e:
        logger.error(f"Error getting capabilities info: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get capabilities information: {str(e)}")

@router.post("/clear_cache")
async def clear_cache(dashboard_id: Optional[str] = None):
    """
    Clear the distinct values cache
    
    This is useful for administrators to force refreshing the cache
    after database updates
    """
    try:
        converter = await get_converter(dashboard_id)
        converter.clear_cache()
        return {"success": True, "message": "Cache cleared successfully"}
    except Exception as e:
        logger.error(f"Error clearing cache: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to clear cache: {str(e)}")

@router.get("/cache_stats")
async def get_cache_stats(dashboard_id: Optional[str] = None):
    """
    Get statistics about the distinct values cache
    
    Returns information about the cache size and entry ages
    """
    try:
        converter = await get_converter(dashboard_id)
        current_time = time.time()
        
        # Get the cache instance
        cache = converter.distinct_values_cache
        
        # Calculate statistics
        stats = {
            "total_entries": len(cache),
            "entry_info": []
        }
        
        # Add information about each cache entry
        for key, entry in cache.items():
            cache_time = entry['time']
            age = current_time - cache_time
            expires_in = max(0, DISTINCT_VALUES_CACHE_TTL - age)
            expired = age > DISTINCT_VALUES_CACHE_TTL
            
            # Parse the key to get table and column
            parts = key.split('.')
            if len(parts) >= 2:
                table_column = key  # Use the full key
            else:
                table_column = key
                
            stats["entry_info"].append({
                "key": table_column,
                "size": len(entry['values']) if 'values' in entry else 0,
                "age_seconds": round(age, 2),
                "expires_in_seconds": round(expires_in, 2),
                "expired": expired,
                "ttl": DISTINCT_VALUES_CACHE_TTL
            })
            
        return stats
    except Exception as e:
        logger.error(f"Error getting cache stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get cache statistics: {str(e)}")

@router.post("/execute_sql")
async def execute_sql_api(sql: str, dashboard_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    """
    Execute a raw SQL query (for development and testing)
    
    This endpoint is useful for testing SQL queries directly
    without going through the text-to-SQL conversion.
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
            
        # Get converter with dashboard_id and user_id
        converter = await get_converter(dashboard_id, user_id)
        return await _execute_sql_internal(sql, converter)
    except Exception as e:
        logger.error(f"Error executing SQL: {e}", exc_info=True)
        return {
            "result_type": "error",
            "error": f"Failed to execute SQL: {str(e)}",
            "success": False
        }

@router.post("/cleanup")
async def cleanup_user(user: dict = Depends(get_current_user)):
    """
    Clean up resources for the current user
    
    This endpoint should be called when a user is done with their session
    to free up resources.
    """
    try:
        user_id = user.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
            
        await cleanup_user_converter(user_id)
        return {"status": "success", "message": f"Cleaned up resources for user {user_id}"}
    except Exception as e:
        logger.error(f"Error cleaning up user {user_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to clean up user resources: {str(e)}")

# Private function for internal use only (not exposed via router)
async def _execute_sql_internal(sql: str, converter: TextToSQL):
    """Execute SQL query - for internal use only"""
    try:
        logger.info(f"Executing SQL query internally: {sql}")
        result = await converter.execute_sql(sql)
        logger.info(f"SQL query executed with success={result.get('success', False)}")
        return result
    except Exception as e:
        logger.error(f"Error in internal SQL execution: {e}", exc_info=True)
        raise 