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
DEFAULT_QUERY_TIMEOUT = 120

class TrinoRunner:
    def __init__(self, query_timeout: int = DEFAULT_QUERY_TIMEOUT):
        self._conn = None
        self.query_timeout = query_timeout
        self._executor = None
        self._connection_lock = asyncio.Lock()
    
    def _get_connection(self) -> Any:
        """Get or create a Trino connection."""
        if self._conn is None:
            logger.info("Creating new Trino connection")
            try:
                self._conn = connect(
                    host=config.trino_host,
                    port=config.trino_port,
                    user=config.trino_user,
                    catalog='iceberg', # TODO - move to config
                    schema='foundation' # TODO - move to config
                )
                logger.info("Successfully created Trino connection")
            except Exception as e:
                logger.error(f"Failed to create Trino connection: {str(e)}")
                raise
        return self._conn
    
    async def close(self):
        """Close the Trino connection if it exists."""
        # Use a lock to ensure we don't close a connection while it's being used
        async with self._connection_lock:
            if self._conn:
                try:
                    logger.info("Closing Trino connection")
                    self._conn.close()
                    logger.info("Successfully closed Trino connection")
                except Exception as e:
                    logger.error(f"Error closing Trino connection: {str(e)}")
                finally:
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
            
            # Reset connection on error to avoid connection state issues
            self._conn = None
            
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
        
        # Check if the query is trying to access information_schema or system tables
        query_lower = query.lower()
        if (
            "information_schema" in query_lower or 
            " sys." in query_lower or 
            "from sys " in query_lower or
            "from system" in query_lower or
            " system." in query_lower
        ):
            error_msg = "Access to information_schema, system tables, and metadata tables is prohibited for security reasons"
            logger.warning(f"Blocked query attempting to access restricted tables: {query}")
            return False, error_msg
        
        # Use default timeout if not provided
        timeout_seconds = timeout if timeout is not None else self.query_timeout
        
        # Create an executor for this query if needed
        if self._executor is None or self._executor._shutdown:
            self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        
        # Acquire the connection lock to ensure exclusive access
        async with self._connection_lock:
            try:
                # Use ThreadPoolExecutor to run the query with a timeout
                loop = asyncio.get_running_loop()
                
                try:
                    # Run the query with a timeout
                    future = loop.run_in_executor(self._executor, self._execute_query_sync, query)
                    result = await asyncio.wait_for(future, timeout=timeout_seconds)
                    return result
                except asyncio.TimeoutError:
                    # Query timed out - log the event
                    logger.warning(f"Query timed out after {timeout_seconds} seconds: {query}")
                    
                    # Force close and reset the connection to cancel the running query
                    try:
                        if self._conn:
                            # Force close the connection at the Python level
                            logger.info("Forcibly closing connection on timeout")
                            self._conn.close()
                    except Exception as e:
                        logger.error(f"Error closing connection on timeout: {str(e)}")
                    finally:
                        # Always reset the connection reference
                        self._conn = None
                    
                    # Shutdown the executor to kill the thread
                    try:
                        logger.info("Shutting down executor on timeout")
                        self._executor.shutdown(wait=False)
                        self._executor = None
                    except Exception as e:
                        logger.error(f"Error shutting down executor on timeout: {str(e)}")
                    
                    return False, f"Query execution timed out after {timeout_seconds} seconds"
                except Exception as e:
                    error_msg = f"Error executing query: {str(e)}"
                    logger.error(error_msg)
                    logger.error(traceback.format_exc())
                    
                    # Reset connection on any error
                    try:
                        if self._conn:
                            self._conn.close()
                    except:
                        pass
                    finally:
                        self._conn = None
                    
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
    
    def __del__(self):
        """
        Destructor to ensure connection is closed when object is garbage collected.
        """
        # Create a task to close the connection if it exists
        if self._conn:
            try:
                # Try to get the current running loop
                try:
                    loop = asyncio.get_running_loop()
                    if loop.is_running():
                        loop.create_task(self.close())
                        logger.info("Created task to close Trino connection during cleanup")
                    else:
                        logger.warning("Cannot close Trino connection during cleanup - event loop not running")
                except RuntimeError:
                    # No running event loop
                    logger.warning("Cannot close Trino connection during cleanup - no running event loop")
            except Exception as e:
                logger.error(f"Error creating close task during cleanup: {str(e)}")

