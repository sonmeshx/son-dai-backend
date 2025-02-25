import re
import logging
from typing import List, Dict, Any, Optional
from models.data import SchemaField, Product
from postgres.product import get_all_products_by_mesh_id
import asyncpg
from dotenv import load_dotenv
from config import config
from texttosql.llm_provider import LLMProvider, create_llm_provider
from texttosql.trino_runner import TrinoRunner

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Load environment variables from .env file
load_dotenv()

class TextToSQL:
    def __init__(self, products: List[Product], llm_provider: LLMProvider = None):
        """
        Initialize the Text-to-SQL converter
        
        Args:
            products: List of Product objects
            llm_provider: LLM provider to use (default: create based on config)
        """
        self.products = products
        self.llm_provider = llm_provider or create_llm_provider(config.llm_provider_type)
        
        logger.info(f"Initializing TextToSQL with LLM provider: {type(self.llm_provider).__name__}")
        
        # Create a schema description for the prompt
        self.schema_descriptions = self._create_schema_descriptions()
        
        # Initialize chat history
        self.chat_history = []
        
        # Add system message with schema information
        self._initialize_chat_history()
        
    def _create_schema_descriptions(self) -> str:
        """Create a user-friendly description of the schemas"""
        schema_desc = ""
        for product in self.products:
            schema_desc += f"Product name: {product.name}, table name: {product.table_name}, Columns: "
            
            for field in product.data_schema:
                schema_desc += f" * {field.name}: {field.data_type}"
            
            schema_desc += "\n\n"
            
        return schema_desc
    
    def _initialize_chat_history(self):
        """Initialize the chat history with a system message containing schema information"""
        system_prompt = f"""You are an expert SQL query generator. Given a database schema and a natural language query, 
your task is to generate the correct SQL query and provide a brief explanation of what the SQL does.

### Database Schema:
{self.schema_descriptions}

## Instructions:
- Generate a valid SQL query that answers the natural language query.
- Use Trino/Iceberg SQL syntax for the query.
- Use table name to generate query
- DO NOT include semicolons (;) at the end of SQL queries as they cause the Trino client to fail.
- if asked for a time-ranged aggregations like "per week", try to find appropriate datetime columns in the table (they are unlikely to have any data type other than date, time or timestamp), fall back to updated_at or created_at as these will describe when the record was added
- If query involves "how many", assume sum aggregation is required.
- table name will likely be provided with catalog and schema, be sure to not quote those.
- Provide a concise explanation of what the SQL query does.
- When generating query, pay close attention to data types provided.
- When asked for "some value", assume that the query should return NOT NULL for the column.
- When building query with string filter, query the distinct values of the column first to see what options are available, choose the most semantically close value.

- Format your response like this:
```sql
<YOUR SQL QUERY HERE>
```

Explanation:
<YOUR EXPLANATION HERE>

Remember to use only the tables and columns specified in the schema. If the query is ambiguous, make only very reasonable assumptions and note them in your explanation. If you are unsure, ask user for more information."""
        
        self.chat_history = [{"role": "system", "content": system_prompt}]
    
    def _clean_sql_query(self, sql: str) -> str:
        """Clean up the SQL query to prevent common issues with Trino execution"""
        logger.info(f"Cleaning SQL query: {sql}")
        
        # Remove trailing semicolons which can cause Trino client to fail
        sql = sql.strip()
        if sql.endswith(';'):
            sql = sql[:-1]
            logger.info("Removed trailing semicolon from SQL query")
        
        # Remove any trailing whitespace
        sql = sql.strip()
        
        logger.info(f"Cleaned SQL query: {sql}")
        return sql
    
    def generate_sql(self, query: str) -> Dict:
        """
        Generate SQL from a natural language query
        
        Args:
            query: Natural language query
            
        Returns:
            Dictionary containing the SQL query and explanation
        """
        logger.info(f"Generating SQL for query: {query}")
        
        # Add user query to chat history
        self.chat_history.append({"role": "user", "content": query})
        
        # Call LLM provider
        response = self.llm_provider.generate_response(self.chat_history)
        logger.info(f"Raw response from LLM: {response[:200]}...")
        
        # Parse the response to extract SQL and explanation
        result = self._parse_response(response)
        
        # Clean the SQL query
        result["sql"] = self._clean_sql_query(result["sql"])
        logger.info(f"Parsed SQL: {result['sql']}")
        
        # Add assistant response to chat history
        self.chat_history.append({"role": "assistant", "content": response})
        
        return result
    
    def _parse_response(self, response: str) -> Dict:
        """Parse the LLM response to extract SQL and explanation"""
        # Extract SQL query
        sql_match = re.search(r'```sql\n(.*?)\n```', response, re.DOTALL)
        sql_query = sql_match.group(1).strip() if sql_match else "Failed to generate SQL"
        
        # Extract explanation
        explanation_match = re.search(r'Explanation:(.*?)$', response, re.DOTALL)
        explanation = explanation_match.group(1).strip() if explanation_match else "No explanation provided"
        
        return {
            "sql": sql_query,
            "explanation": explanation,
            "full_response": response
        }
    
    def reset_chat(self):
        """Reset the chat history to start a new conversation"""
        self._initialize_chat_history()
        self.llm_provider.reset()

    def execute_sql(self, sql: str) -> Dict:
        """Execute the generated SQL query using TrinoRunner"""
        logger.info(f"Executing SQL query: {sql}")
        
        runner = TrinoRunner()
        
        try:
            # Determine the type of query result we expect
            sql_lower = sql.lower().strip()
            
            # For queries that return a single value (e.g., COUNT, SUM)
            if (
                "count(" in sql_lower or 
                "sum(" in sql_lower or 
                "avg(" in sql_lower or 
                "min(" in sql_lower or 
                "max(" in sql_lower
            ) and "group by" not in sql_lower:
                logger.info("Query appears to return a single value")
                try:
                    result = runner.get_single_value(sql)
                    logger.info(f"Single value result: {result}")
                    return {
                        "result_type": "single_value",
                        "value": result,
                        "success": True
                    }
                except ValueError as e:
                    logger.warning(f"Failed to get single value: {e}, falling back to multiple rows")
                    # If it fails, fall back to multiple rows
                    pass
            
            # For queries that are likely to return a single row
            if "limit 1" in sql_lower or "where" in sql_lower and "=" in sql_lower:
                logger.info("Query appears to return a single row")
                try:
                    result = runner.get_single_row(sql)
                    logger.info(f"Single row result: {result}")
                    return {
                        "result_type": "single_row",
                        "row": result,
                        "success": True
                    }
                except ValueError as e:
                    logger.warning(f"Failed to get single row: {e}, falling back to multiple rows")
                    # If it fails, fall back to multiple rows
                    pass
            
            # Default: assume multiple rows
            logger.info("Executing query for multiple rows")
            results = runner.get_multiple_rows(sql)
            logger.info(f"Multiple rows result: {len(results)} rows returned")
            return {
                "result_type": "multiple_rows",
                "rows": results,
                "row_count": len(results),
                "success": True
            }
            
        except Exception as e:
            error_message = str(e)
            logger.error(f"Error executing SQL query: {error_message}")
            
            # Add error feedback to chat history
            self._add_error_feedback(sql, error_message)
            
            return {
                "result_type": "error",
                "error": error_message,
                "success": False
            }
        finally:
            runner.close()

    def _add_error_feedback(self, sql: str, error_message: str):
        """
        Add error feedback to the chat history to help the model learn from mistakes
        
        Args:
            sql: The SQL query that caused the error
            error_message: The error message from Trino
        """
        feedback = f"""The SQL query you generated resulted in an error when executed:

```sql
{sql}
```

Error message:
{error_message}

Please correct the SQL query to fix this error. Common issues include:
1. Incorrect table or column names
2. Syntax errors
3. Type mismatches
4. Missing JOIN conditions
5. Unsupported functions or operators
6. Semicolons at the end of queries (DO NOT include semicolons)

Please provide a corrected query that addresses this error. Make sure your response does not include a semicolon at the end of the SQL query."""

        # Add the feedback as a user message in the chat history
        self.chat_history.append({"role": "user", "content": feedback})

    def fix_sql_error(self, sql: str, error_message: str) -> Dict:
        """
        Ask the model to fix an SQL query that resulted in an error
        
        Args:
            sql: The SQL query that caused the error
            error_message: The error message from Trino
            
        Returns:
            Dictionary containing the fixed SQL query and explanation
        """
        logger.info(f"Attempting to fix SQL query: {sql}")
        logger.info(f"Error message: {error_message}")
        
        # Add error feedback to chat history
        self._add_error_feedback(sql, error_message)
        
        # Get the model's response
        response = self.llm_provider.generate_response(self.chat_history)
        logger.info(f"Raw fix response from LLM: {response[:200]}...")
        
        # Parse the response to extract the fixed SQL and explanation
        result = self._parse_response(response)
        logger.info(f"Parsed fixed SQL: {result['sql']}")
        
        # Clean the SQL query
        result["sql"] = self._clean_sql_query(result["sql"])
        
        # Add assistant response to chat history
        self.chat_history.append({"role": "assistant", "content": response})
        
        return result

    def generate_and_execute_with_retry(self, query: str, max_retries: int = 2) -> Dict:
        """
        Generate SQL from natural language, execute it, and retry with feedback if it fails
        
        Args:
            query: Natural language query
            max_retries: Maximum number of retry attempts (default: 2)
            
        Returns:
            Dictionary containing the SQL, explanation, and query results
        """
        logger.info(f"Generating and executing SQL with retry for query: {query}")
        logger.info(f"Max retries: {max_retries}")
        
        # Generate initial SQL
        result = self.generate_sql(query)
        sql = result["sql"]
        explanation = result["explanation"]
        
        logger.info(f"Initial SQL: {sql}")
        
        # Try to execute the SQL
        execution_result = self.execute_sql(sql)
        
        # If execution failed and retries are allowed, try to fix the SQL
        retries = 0
        while not execution_result["success"] and retries < max_retries:
            retries += 1
            logger.info(f"Execution failed. Retry attempt {retries}/{max_retries}")
            
            # Get the error message
            error_message = execution_result["error"]
            
            # Ask the model to fix the SQL
            fixed_result = self.fix_sql_error(sql, error_message)
            
            # Update SQL and explanation
            sql = fixed_result["sql"]
            explanation = fixed_result["explanation"]
            
            logger.info(f"Fixed SQL (attempt {retries}): {sql}")
            
            # Try to execute the fixed SQL
            execution_result = self.execute_sql(sql)
        
        if execution_result["success"]:
            logger.info("SQL execution successful")
            if retries > 0:
                logger.info(f"Fixed after {retries} retries")
        else:
            logger.error("SQL execution failed after all retry attempts")
        
        # Return the final result
        return {
            "sql": sql,
            "explanation": explanation,
            "execution_result": execution_result,
            "retries": retries
        }

# Example usage with FastAPI
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import uvicorn

app = FastAPI(title="Text-to-SQL API", description="Convert natural language queries to SQL using Ollama")

# Define request and response models
class TextToSQLRequest(BaseModel):
    query: str
    reset_chat: bool = False

class TextToSQLResponse(BaseModel):
    sql: str
    explanation: str
    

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


async def generate_sql_api(request: TextToSQLRequest):
    """Generate SQL from natural language query"""
    global converter
    
    # Initialize converter if not already initialized
    if converter is None:
        await initialize_converter()
    
    # Reset chat history if requested
    if request.reset_chat:
        converter.reset_chat()
    
    # Generate SQL with auto-retry
    try:
        result = converter.generate_and_execute_with_retry(request.query)
        return {
            "sql": result["sql"],
            "explanation": result["explanation"],
            "execution_result": result["execution_result"],
            "retries": result["retries"]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

async def execute_sql(request: dict):
    """Execute SQL query"""
    global converter
    
    # Initialize converter if not already initialized
    if converter is None:
        await initialize_converter()
    
    # Execute SQL
    try:
        result = converter.execute_sql(request["sql"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))