from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel
import asyncpg
from typing import Optional, Dict, Any, List
import logging

from text2sql.text2sql import TextToSQL
from models.data import Product
from postgres.product import get_all_products_by_mesh_id
from config import config

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = FastAPI(title="Text-to-SQL API", description="Convert natural language queries to SQL")

# Define request and response models
class TextToSQLRequest(BaseModel):
    query: str
    reset_chat: bool = True
    max_retries: int = 2

class ExecutionResult(BaseModel):
    result_type: str
    error: Optional[str] = None
    success: bool
    retry_suggested: Optional[bool] = False
    connection_error: Optional[bool] = False
    data: Optional[List[Dict[str, Any]]] = None
    columns: Optional[List[str]] = None

class TextToSQLResponse(BaseModel):
    sql: str
    explanation: str
    execution_result: ExecutionResult
    retries: int
    success: bool

# Global converter instance
converter = None

async def initialize_converter():
    """Initialize the converter with products from the database"""
    global converter
    
    # Connect to PostgreSQL
    conn = await asyncpg.connect(config.postgres_dsn)
    
    # Get products
    products = await get_all_products_by_mesh_id(conn, 1)
    
    # Create converter
    converter = TextToSQL(products=products)
    
    await conn.close()

@app.post("/api/text2sql", response_model=TextToSQLResponse)
async def generate_sql_api(request: TextToSQLRequest):
    """Generate SQL from natural language query"""
    global converter
    
    # Initialize converter if not already initialized
    if converter is None:
        await initialize_converter()
    
    # Generate SQL with auto-retry
    try:
        result = await converter.generate_and_execute_with_retry(
            request.query, 
            max_retries=request.max_retries,
            reset_chat=request.reset_chat
        )
        
        # Check if execution was successful
        success = result.get("execution_result", {}).get("success", False)
        
        # Ensure execution_result has all required fields
        execution_result = result.get("execution_result", {})
        if "retry_suggested" not in execution_result:
            execution_result["retry_suggested"] = not success
        
        return {
            "sql": result.get("sql", ""),
            "explanation": result.get("explanation", ""),
            "execution_result": execution_result,
            "retries": result.get("retries", 0),
            "success": success
        }
    except Exception as e:
        logger.error(f"Error in generate_sql_api: {e}")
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
            "retries": 0,
            "success": False
        }

@app.post("/api/execute_sql")
async def execute_sql_api(request: Dict[str, str]):
    """Execute SQL query"""
    global converter
    
    # Initialize converter if not already initialized
    if converter is None:
        await initialize_converter()
    
    # Execute SQL
    try:
        sql = request.get("sql", "")
        if not sql:
            raise HTTPException(status_code=400, detail="SQL query is required")
            
        result = await converter.execute_sql(sql)
        return result
    except Exception as e:
        logger.error(f"Error in execute_sql_api: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.on_event("startup")
async def startup_event():
    """Initialize the converter on startup"""
    await initialize_converter() 