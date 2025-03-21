from trino.dbapi import connect
from typing import List, Dict, Any, Union, Optional, Tuple
import pandas as pd
import logging
import traceback
import asyncio
import concurrent.futures
from config import config

logger = logging.getLogger(__name__)

# Default timeout for Trino queries in seconds
DEFAULT_QUERY_TIMEOUT = 30

class QueryTimeoutError(Exception):
    """Exception raised when a query exceeds the timeout period"""
    pass

class TrinoRunner:
    def __init__(self, query_timeout: int = DEFAULT_QUERY_TIMEOUT):
        self._conn = None
        self.query_timeout = query_timeout
    
    def _get_connection(self) -> Any:
        """Get or create a Trino connection."""
        if self._conn is None:
            self._conn = connect(
                host=config.trino_host,
                port=config.trino_port,
                user=config.trino_user,
                catalog='iceberg',
                schema='default'
            )
        return self._conn
    
    async def close(self):
        """Close the Trino connection if it exists."""
        if self._conn:
            self._conn.close()
            self._conn = None
    
    def _execute_query_sync(self, query: str) -> Tuple[bool, Union[List[Dict[str, Any]], str]]:
        """
        Synchronous execution of the query - used by the timeout wrapper.
        """
        conn = None
        cursor = None
        
        try:
            # Get connection
            conn = self._get_connection()
            
            # Get cursor
            cursor = conn.cursor()
            
            # Execute query
            cursor.execute(query)
                    
            # Fetch all rows
            rows = cursor.fetchall()
            
            # Get column names
            if cursor.description:
                columns = [desc[0] for desc in cursor.description]
            else:
                columns = []
            
            # Convert to list of dictionaries
            results = [dict(zip(columns, row)) for row in rows]
            
            return True, results
            
        except Exception as e:
            error_msg = f"Error in execute_query_sync: {str(e)}"
            logger.error(error_msg)
            logger.error(traceback.format_exc())
            return False, error_msg
        finally:
            if cursor:
                try:
                    cursor.close()
                except Exception as close_error:
                    logger.error(f"Error closing cursor: {str(close_error)}")
    
    async def execute_query(self, query: str, timeout: Optional[int] = None) -> Tuple[bool, Union[List[Dict[str, Any]], str]]:
        """
        Execute a SQL query with a timeout and return the results as a list of dictionaries.
        
        Args:
            query: SQL query to execute
            timeout: Timeout in seconds for the query (defaults to self.query_timeout)
            
        Returns:
            Tuple containing:
            - Boolean indicating success (True) or failure (False)
            - If success: List of dictionaries, where each dictionary represents a row with column names as keys
            - If failure: Error message as a string
        """
        logger.info(f"Executing query with timeout: {query}")
        
        # Use default timeout if not provided
        timeout_seconds = timeout if timeout is not None else self.query_timeout
        
        try:
            # Use ProcessPoolExecutor to run the query with a timeout
            # This runs the query in a separate process which can be terminated if timeout occurs
            loop = asyncio.get_running_loop()
            with concurrent.futures.ThreadPoolExecutor() as executor:
                try:
                    # Run the query with a timeout
                    future = loop.run_in_executor(executor, self._execute_query_sync, query)
                    result = await asyncio.wait_for(future, timeout=timeout_seconds)
                    return result
                except asyncio.TimeoutError:
                    # Query timed out - close the connection to cancel the query
                    logger.warning(f"Query timed out after {timeout_seconds} seconds: {query}")
                    # Close and reset the connection to cancel the running query
                    await self.close()
                    return False, f"Query execution timed out after {timeout_seconds} seconds"
                except Exception as e:
                    error_msg = f"Error executing query: {str(e)}"
                    logger.error(error_msg)
                    logger.error(traceback.format_exc())
                    return False, error_msg
                
        except Exception as e:
            error_msg = f"Error in execute_query: {str(e)}"
            logger.error(error_msg)
            logger.error(traceback.format_exc())
            return False, error_msg
    
    async def execute_query_pandas(self, query: str, timeout: Optional[int] = None) -> Tuple[bool, Union[pd.DataFrame, str]]:
        """
        Execute a SQL query with a timeout and return the results as a pandas DataFrame.
        
        Args:
            query: SQL query to execute
            timeout: Timeout in seconds for the query (defaults to self.query_timeout)
            
        Returns:
            Tuple containing:
            - Boolean indicating success (True) or failure (False)
            - If success: pandas DataFrame containing the query results
            - If failure: Error message as a string
        """
        success, result = await self.execute_query(query, timeout=timeout)
        if success:
            try:
                return True, pd.DataFrame(result)
            except Exception as e:
                error_msg = f"Failed to convert query results to DataFrame: {str(e)}"
                logger.error(error_msg)
                return False, error_msg
        else:
            return False, result
    
    async def get_single_value(self, query: str, timeout: Optional[int] = None) -> Tuple[bool, Union[Any, str]]:
        """
        Execute a query with a timeout and return a single scalar value.
        
        Args:
            query: SQL query that should return a single value
            timeout: Timeout in seconds for the query (defaults to self.query_timeout)
            
        Returns:
            Tuple containing:
            - Boolean indicating success (True) or failure (False)
            - If success: The scalar value from the query
            - If failure: Error message as a string
        """
        success, result = await self.execute_query(query, timeout=timeout)
        if not success:
            return False, result
        
        try:
            if not result:
                return False, "Query returned no results"
            
            if len(result[0]) != 1:
                return False, f"Query returned {len(result[0])} columns, expected 1"
            
            # Return the first value from the first row
            return True, next(iter(result[0].values()))
        except Exception as e:
            error_msg = f"Failed to process single value result: {str(e)}"
            logger.error(error_msg)
            return False, error_msg
    
    
    async def get_multiple_rows(self, query: str, timeout: Optional[int] = None) -> Tuple[bool, Union[List[Dict[str, Any]], str]]:
        """
        Execute a query with a timeout and return multiple rows.
        This is an alias for execute_query for clarity in code.
        
        Args:
            query: SQL query that may return multiple rows
            timeout: Timeout in seconds for the query (defaults to self.query_timeout)
            
        Returns:
            Tuple containing:
            - Boolean indicating success (True) or failure (False)
            - If success: List of dictionaries, where each dictionary represents a row
            - If failure: Error message as a string
        """
        return await self.execute_query(query, timeout=timeout)

