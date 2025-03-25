from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import logging
import time

from text2sql.text2sql import TextToSQL, get_text2sql_converter, DISTINCT_VALUES_CACHE_TTL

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

# Define a dependency that gets text2sql converter with dashboard_id
async def get_converter(dashboard_id: Optional[str] = None):
    """Get text2sql converter with optional dashboard_id"""
    return await get_text2sql_converter(dashboard_id)

@router.post("/text2sql", response_model=TextToSQLResponse)
async def generate_sql_api(request: TextToSQLRequest):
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
    
    # Get converter with dashboard_id from request
    converter = await get_converter(dashboard_id=request.dashboard_id)
    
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
        
        response = {
            "sql": result.get("sql", ""),
            "explanation": explanation,
            "execution_result": execution_result,
            "retries": result.get("retries", 0)
        }
        
        logger.info(f"Generated SQL with success={execution_result.get('success', False)}, retries={result.get('retries', 0)}")
        return response
    except Exception as e:
        logger.error(f"Error in generate_sql_api: {e}", exc_info=True)
        # Return a structured error response with retry suggestion
        return {
            "sql": "",
            "explanation": f"An error occurred: {str(e)}",
            "execution_result": {
                "result_type": "error",
                "error": f"An unexpected error occurred: {str(e)}. Please try again.",
                "success": False,
                "retry_suggested": True
            },
            "retries": 0
        }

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
async def reset_chat(dashboard_id: Optional[str] = None):
    """
    Reset the chat history for the text-to-SQL converter
    
    Use this when starting a new conversation
    """
    try:
        converter = await get_converter(dashboard_id)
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
        for key, (timestamp, value, ttl) in cache.items():
            age = current_time - timestamp
            expires_in = max(0, ttl - age)
            expired = age > ttl
            
            # Parse the key to get table and column
            parts = key.split(':')
            if len(parts) >= 2:
                table_column = parts[1]  # Skip the prefix
            else:
                table_column = key
                
            stats["entry_info"].append({
                "key": table_column,
                "size": len(value) if isinstance(value, list) else 0,
                "age_seconds": round(age, 2),
                "expires_in_seconds": round(expires_in, 2),
                "expired": expired,
                "ttl": ttl
            })
            
        return stats
    except Exception as e:
        logger.error(f"Error getting cache stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get cache statistics: {str(e)}")

@router.post("/execute_sql")
async def execute_sql_api(sql: str, dashboard_id: Optional[str] = None):
    """
    Execute a raw SQL query (for development and testing)
    
    This endpoint is useful for testing SQL queries directly
    without going through the text-to-SQL conversion.
    """
    try:
        # Get converter with dashboard_id
        converter = await get_converter(dashboard_id)
        return await _execute_sql_internal(sql, converter)
    except Exception as e:
        logger.error(f"Error executing SQL: {e}", exc_info=True)
        return {
            "result_type": "error",
            "error": f"Failed to execute SQL: {str(e)}",
            "success": False
        }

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